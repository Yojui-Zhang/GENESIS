"""Engineering custody of a preexisting authorized A2 batch. Never invokes a world/policy or computes a solution."""
import argparse
from collections import Counter
import hashlib
import json
import os
import sqlite3
import struct
from pathlib import Path

PIN='e5b23374fadb167f252c926aa462a06110a74a2170f83fd79c279239d44996e9'
def ck(ok,msg):
    if not ok:raise ValueError('custody: '+msg)
def h(x):return hashlib.sha256(x).hexdigest()
def sha(p):return h(p.read_bytes())
def j(p):return json.loads(p.read_bytes())
def rows(p):return [json.loads(b) for b in p.read_bytes().splitlines()]
def i(n):return struct.pack('>i',n)
def opti(n):return b'' if n is None else i(n)
def opt(x):return (x or '').encode()
def framed(*a):return h(b''.join(struct.pack('>I',len(z))+z for z in a))
def idx(p,root,paths):
    data=b''.join((sha(f)+'  '+f.relative_to(root).as_posix()+'\n').encode('ascii') for f in sorted(paths,key=lambda f:f.relative_to(root).as_posix()))
    with p.open('xb') as z:z.write(data)
    return h(data)
def dbopen(p):
    ck(not p.is_symlink() and not any(Path(str(p)+x).exists() for x in ('-wal','-shm','-journal')),'DB sidecar or link')
    return sqlite3.connect(p.resolve().as_uri()+'?mode=ro&immutable=1',uri=True)
def verify(work,cases):
    root=work.resolve();out=root/'shared';cust=root/'custody';master=j(cases);ck(sha(cases)==PIN,'public input')
    orig=[out/(z+'.jsonl') for z in ('physical','probes','current','memory','terminals','admin')]+[out/'run.json']
    relay=[out/z for z in ('relay-stream.bin','relay-frames.jsonl','relay-process.jsonl')];bar=out/'pregoal-index.json';early=cust/'pregoal-phase.json';phase=j(early)
    ck(sha(bar)==phase['pregoal_index_sha256'] and phase['fixture_sha256']==PIN,'external authority');lat=j(bar);t=lat['barrier_monotonic_ns'];raw=relay[0].read_bytes();fr=rows(relay[1]);pr=rows(relay[2])
    ck(len(fr)==376 and len(pr)==176 and len(raw)==33088,'actual transport counts');ck(h(raw[:21120])==lat['stream_prefix_sha256'] and
       h(b''.join(relay[1].read_bytes().splitlines(keepends=True)[:240]))==lat['frame_prefix_sha256'] and
       h(b''.join(relay[2].read_bytes().splitlines(keepends=True)[:40]))==lat['process_prefix_sha256'],'early recorder prefixes')
    processes={p['process_ordinal']:p for p in pr};ck(len(processes)==176 and len({(p['pid'],p['proc_start']) for p in pr})==176,'OS identities')
    for ix,x in enumerate(fr):
        p=processes[x['process_ordinal']];b=raw[88*ix:88*ix+88];n=x['ordinal'];ck(n==ix+1 and (x['pid'],x['proc_start'])==(p['pid'],p['proc_start']) and p['exit_code']==0,'original lifetimes')
        ck((x['input_bytes'],x['output_bytes'],x['input_sha256'],x['output_sha256'])==(66,22,h(b[:66]),h(b[66:])) and struct.unpack('>i',b[4:8])[0]==x['op']==struct.unpack('>i',b[66:70])[0],'real bytes')
        ck(p['start_monotonic_ns']<=x['input_monotonic_ns']<=x['output_monotonic_ns']<=p['exit_monotonic_ns'],'timestamp')
        ck((n<=240 and p['role']=='ONLINE' and p['exit_monotonic_ns']<t) or (n>240 and p['role']=='DECISION' and p['start_monotonic_ns']>t),'phase ordering')
    phy={(r['parent_id'],r['revision']):r for r in rows(orig[0])};mem={(r['parent_id'],r['memory_id']):r for r in rows(orig[3])};terms=rows(orig[4]);tmap={(r['parent_id'],r['branch_id']):r for r in terms}
    sources={x['parent_id']:x for x in phase['databases']};ck(len(sources)==20 and len(phy)==454 and len(mem)==176 and len(terms)==136,'original multiplicity')
    sid={(s['parent_id'],s['owner']):s for s in lat['seals']};ck(len(sid)==40,'sealed persons');actuals={}
    for case in master['parents']:
        pid=case['id'];path=out/'db'/(pid+'.sqlite');orig.append(path);earlyitem=sources[pid];epath=root/earlyitem['copy']['path'];ck(sha(epath)==earlyitem['copy']['sha256']==earlyitem['original_db_sha256'],'immutable acquisition witness')
        before=sha(path);db=dbopen(path);edb=dbopen(epath);db.row_factory=sqlite3.Row
        try:
            ck(db.execute('PRAGMA integrity_check').fetchone()[0]=='ok','final sqlite integrity')
            meta=dict(db.execute('SELECT k,v FROM meta'));em=dict(edb.execute('SELECT k,v FROM meta'))
            ck(all(meta[k]==v for k,v in em.items()) and set(meta)==set(em)|{'parent_json'} and json.loads(meta['parent_json'])==case,'acquisition metadata overwritten')
            for table in earlyitem['rows']:
                first=edb.execute('SELECT * FROM '+table+' ORDER BY rowid').fetchall()
                final=[tuple(r) for r in db.execute('SELECT * FROM '+table+' ORDER BY rowid LIMIT ?',(len(first),))]
                ck(first==final and len(first)==earlyitem['rows'][table],'early row or binding changed '+table)
            events={}; banks={}
            for e in db.execute('SELECT * FROM steps ORDER BY revision'):
                rev=e['revision'];r=phy[pid,rev];a=e['parent_revision'];sx=e['state_json'];ef=e['effect_json'] or b''
                ck(json.loads(sx)==r['state'] and (json.loads(ef) if ef else None)==r['effect'],'original hydraulic snapshot projection')
                w=framed(b'R15.A2.world.1',meta['geometry_json'],i(e['tick']),sx)
                ev=framed(b'R15.A2.event.1',opt(events.get(a)),pid.encode(),opt(e['branch_id']),i(rev),i(a),opt(e['request_id']),sx,ef,w.encode())
                ck(w==e['world_sha256']==r['world_sha256'] and ev==e['event_sha256']==r['event_sha256'],'world/event ancestry')
                events[rev]=ev
            for mr in db.execute('SELECT * FROM memories ORDER BY rowid'):
                m=json.loads(mr['row_json']);ck(mem[pid,mr['memory_id']]==m,'bank projection');prv=m['previous_memory_id'];beforep,after=mr['before_payload'],mr['after_payload'];ck(len(beforep)==len(after)==2 and beforep.hex()==m['before_hex'] and after.hex()==m['after_hex'],'raw payload')
                b=framed(b'R15.A2.bank.1',opt(banks[prv]) if prv else b'',pid.encode(),i(m['owner']),opt(m['branch_id']),i(m['generation']),m['memory_id'].encode(),m['kind'].encode(),opt(m['source_request_id']),opti(m['source_revision']),opti(m['acquired_tick']),opti(m['available_tick']),beforep,after)
                ck(b==m['bank_sha256'],'bank ancestry');banks[m['memory_id']]=b;actuals[pid,m['memory_id']]=after
                if m['frame_ordinal'] is not None:
                    pos=m['frame_ordinal']*88;ck(raw[pos-2:pos]==after,'actual actor checkpoint')
                if m['kind']=='SEAL':
                    seal=out/'seals'/pid/(str(m['owner'])+'.bin');orig.append(seal);se=sid[pid,m['owner']]
                    ck(seal.read_bytes()==after and se['sha256']==sha(seal) and se['source_memory_id']==m['memory_id'],'frozen original identity')
            for field,name in [('probes','probes'),('currents','current'),('intents','terminals')]:
                sky=[r for r in rows(out/(name+'.jsonl')) if r['parent_id']==pid]
                inp=[json.loads(a[0]) for a in db.execute('SELECT row_json FROM '+field+' ORDER BY rowid')]
                ck(sky==inp,'table/raw record divergence '+field)
            for branch,bb in db.execute('SELECT branch_id,row_json FROM intents'):
                record=json.loads(bb);r=record['decide_frame_ordinal'];frame=raw[(r-1)*88:r*88];b=actuals[pid,record['source_memory_id']]
                ck(frame[64:66]==frame[86:88]==b and h(b)==record['source_payload_sha256'],'restart not from original/derived own state')
                pp=db.execute('SELECT row_json FROM intent_proposals WHERE branch_id=?',(branch,)).fetchone(); proposal=json.loads(pp[0]);ck(proposal['intent_seq']==record['intent_seq'] and proposal['closed'] is False and not proposal['step_revisions'],'original intent')
            for p in set(b['pair_id'] for b in case['branches']):
                sub=[tmap[pid,b['id']] for b in case['branches'] if b['pair_id']==p];ck(max(z['intent_seq'] for z in sub)<min(z['first_step_seq'] for z in sub),'peer acted before twin sealed intent')
        finally:db.close();edb.close()
        ck(sha(path)==before and sha(epath)==earlyitem['copy']['sha256'],'custody reader mutated DB')
    ck(j(out/'run.json')['status']=='COMPLETE' and len(set(orig))==67 and set(orig+relay+[bar])==set(p for p in out.rglob('*') if p.is_file()),'unexpected or missing originals')
    for desc in list(phase['attachments'].values())+[phase['projection']]:
        p=root/desc['path'];ck(sha(p)==desc['sha256'] and p.stat().st_size==desc['bytes'],'missing phase proof')
    for p in orig+relay+[bar]:p.chmod(0o400)
    z={'status':'CUSTODY_ONLY_OK','scientific_files':67,'ipc_files':3,'barriers':1,'early_database_witnesses':20,'actual_exchanges':376,'actual_processes':176,
       'scoring_performed':False,'canonical_index_sha256':idx(cust/'canonical-67.sha256',out,orig),'ipc_index_sha256':idx(cust/'ipc-3.sha256',out,relay),
       'phase_barrier_index_sha256':idx(cust/'barrier-1.sha256',out,[bar]),'early_phase_index_sha256':sha(early)}
    with (cust/'custody.json').open('x') as f:json.dump(z,f,sort_keys=True);f.write('\n')
    return z
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--work',required=True,type=Path);a.add_argument('--cases',required=True,type=Path);v=a.parse_args()
    print(json.dumps(verify(v.work,v.cases),sort_keys=True))
