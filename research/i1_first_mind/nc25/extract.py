"""NC25 one formal label-free extraction; immutable raw bytes and receipts."""
import json
import sys
from pathlib import Path
from representation import Representation, DIM, MAX_FORMAL, MODEL_SHA, phrase_bytes, sha

IDS = ([f'D{i:02d}' for i in range(1,13)] + [f'H{i:02d}' for i in range(1,31)] +
       [f'P{i:02d}-{suffix}' for i in range(1,7) for suffix in ('T','Q')])
FIELDS = ('id','phrase','input_sha','model_sha','token_count','tokens','dim',
          'z0_offset','z0_sha','z1_offset','z1_sha')


def emit(kind, **fields):
    print(json.dumps(dict(kind=kind,**fields),ensure_ascii=False,sort_keys=True,allow_nan=False),flush=True)


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def inputs(path):
    """Only the actual id/phrase projection, with no label channel."""
    rows=[];seen=set()
    with open(path,encoding='utf-8',errors='strict',newline='') as f:
        require(f.readline()=='id\tphrase\n','NC25 phrases header must be exactly id/phrase')
        for line in f:
            require(line.endswith('\n') and '\r' not in line and '\x00' not in line,'NC25 invalid phrase line framing')
            cols=line[:-1].split('\t')
            require(len(cols)==2 and len(rows)<MAX_FORMAL,'NC25 phrase row count/columns invalid')
            id,text=cols
            require(id==IDS[len(rows)],'NC25 fixed ordinal ID mismatch: '+id)
            digest=sha(phrase_bytes(text))
            require(digest not in seen,'NC25 duplicate source expression: '+id)
            seen.add(digest);rows.append((id,text))
    require(len(rows)==len(IDS)==MAX_FORMAL,'NC25 incomplete source phrase count')
    return rows


def main(argv):
    require(len(argv)==4,'usage: extract.py phrases.tsv representations.tsv vectors_f32le.bin')
    rows=inputs(argv[1]);r=None;complete=0;current=None
    try:
        # No previous output append, overwrite or fallback on a partial failure.
        with open(argv[2],'x',encoding='utf-8',errors='strict',newline='') as tab, open(argv[3],'xb') as vec:
            tab.write('\t'.join(FIELDS)+'\n');tab.flush()
            r=Representation()
            emit('metadata',metadata=r.metadata(),actual_forwards=r.forward_count,expected_rows=len(rows),
                 label_input=False,source_id_is_routing_only=True)
            for id,text in rows:
                current=id
                d,z0,z1=r.extract(text)
                require(d['model_sha']==MODEL_SHA and d['input_sha']==sha(phrase_bytes(text)) and
                        d['dim']==DIM and len(z0)==len(z1)==4*DIM and d['z0_sha']==sha(z0) and d['z1_sha']==sha(z1),
                        'NC25 actual result/pins invalid: '+id)
                off0=vec.tell();off1=off0+4*DIM
                require(off0==complete*8*DIM,'NC25 noncanonical vector offset')
                require(vec.write(z0)==len(z0) and vec.write(z1)==len(z1),'NC25 incomplete raw vector write')
                vec.flush()  # exact raw bytes committed to stream before index row
                index=dict(id=id,phrase=text,input_sha=d['input_sha'],model_sha=d['model_sha'],
                           token_count=d['token_count'],tokens=','.join(str(t) for t in d['tokens']),
                           dim=d['dim'],z0_offset=off0,z0_sha=d['z0_sha'],z1_offset=off1,z1_sha=d['z1_sha'])
                tab.write('\t'.join(str(index[k]) for k in FIELDS)+'\n');tab.flush()
                complete+=1
                emit('representation',id=id,phrase=text,z0_offset=off0,z1_offset=off1,
                     repeated_extraction=False,**d)
            require(r.forward_count==complete==len(rows),'NC25 actual unique extraction count mismatch')
            emit('summary',status='COMPLETE',actual_forwards=r.forward_count,complete_rows=complete,
                 unique_inputs=complete,vector_bytes=vec.tell(),dim=DIM,
                 owner_context_inference=False,label_input=False,repeat_extraction=0,
                 authorized_reuse='each Pxx-T term represented once; external native A/B consumers read same row without re-extraction')
    except Exception as exc:
        emit('failure',status='FORMAL_INCOMPLETE',id=current,complete_rows=complete,
             actual_forwards=r.forward_count if r is not None else 0,error_type=type(exc).__name__,reason=str(exc))
        raise SystemExit(1)


if __name__ == '__main__':
    try:
        main(sys.argv)
    except Exception as exc:
        emit('failure',status='FORMAL_INPUT_REJECTED',error_type=type(exc).__name__,reason=str(exc),actual_forwards=0,complete_rows=0)
        raise SystemExit(1)
