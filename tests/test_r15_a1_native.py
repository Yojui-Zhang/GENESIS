"""Read-only transport and custody engineering, never calculate a mechanism, choose an action or run a case."""
import argparse
import hashlib
import json
import os
import sqlite3
import struct
from pathlib import Path

PIN='c51d9d63258c700791d66e08d676764f79e596714a8a0e2fdc39f8c2998aecb0'
def h(b):return hashlib.sha256(b).hexdigest()
def sha(p):return h(p.read_bytes())
def i(x):return struct.pack('>i',x)
def hp(*parts):return h(b''.join(struct.pack('>I',len(b))+b for b in parts)).encode('ascii')
def jsonor(b):return json.loads(b) if b is not None else None
def check(x,label):
    if not x:raise ValueError('custody: '+label)
def manifest(p,root,paths):
    with p.open('xb') as f:
        for item in sorted(paths,key=lambda a:a.relative_to(root).as_posix()):
            f.write((sha(item)+'  '+item.relative_to(root).as_posix()+'\n').encode('ascii'))
    return sha(p)
def verify(work,cases,export=False):
    d=work/'shared';r=json.loads((d/'run.json').read_bytes());f=json.loads(cases.read_bytes())
    rows=[json.loads(x) for x in (d/'trace.jsonl').read_bytes().splitlines()]
    p=[json.loads(z) for z in (d/'policy-process.jsonl').read_bytes().splitlines()];raw=(d/'policy-transport.bin').read_bytes()
    check(set(r)==set('schema status n_cases n_snapshots n_transitions policy_calls trace_sha256 cases_sha256'.split()),'run keys')
    check(r['schema']=='R15_A1_RUN_V1' and r['status']=='COMPLETE' and r['cases_sha256']==PIN==sha(cases) and r['trace_sha256']==sha(d/'trace.jsonl'),'pins')
    check((len(f['cases']),len(rows),len(p),len(raw))==(168,1008,504,40320),'file denominator')
    check((r['n_cases'],r['n_snapshots'],r['n_transitions'],r['policy_calls'])==(168,1008,840,504),'declared denominator')
    original=[d/'trace.jsonl',d/'run.json'];obs=0
    for ci,case in enumerate(f['cases']):
        name=case['id'];path=d/'db'/(name+'.sqlite');original.append(path)
        check(not path.is_symlink() and not any(Path(str(path)+s).exists() for s in ('-journal','-wal','-shm')),'isolated DB')
        old=sha(path);db=sqlite3.connect(path.absolute().as_uri()+'?mode=ro&immutable=1',uri=True);db.row_factory=sqlite3.Row
        try:
            check(db.execute('PRAGMA quick_check').fetchone()[0]=='ok','integrity')
            meta=dict((z['k'],z['v']) for z in db.execute('SELECT k,v FROM meta'))
            check(set(meta)=={'schema','case_json'} and meta['schema']==b'R15_A1_DB_V1' and json.loads(meta['case_json'])==case,'metadata')
            events=list(db.execute('SELECT * FROM events ORDER BY revision'))
        finally:db.close()
        check(sha(path)==old and len(events)==6,'sealed original')
        plant=case['plant'];act=plant['actuator_slot'];partner=next(s for s in plant['link_slots'] if s!=act)
        bind=b''.join(i(v) for v in [act,plant['goal_peer_slot'],partner,plant['axis_sign']]+plant['rail_origins_um'])
        previous=b'';private=hp(b'R15.A1.private.empty.1')
        for t,edb in enumerate(events):
            e=dict(edb);z=rows[ci*6+t]
            check((e['revision'],e['parent_revision'],e['tick'])==(t+1,t,t) and (z['schema'],z['case_id'],z['revision'],z['parent_revision'],z['tick'])==('R15_A1_TRACE_V1',name,t+1,t,t),'time/parent')
            check(z['request_id']==e['request_id'] and z['state']==jsonor(e['state_json']) and z['effect']==jsonor(e['effect_json']) and z['acq_previous']==jsonor(e['acq_previous_json']),'raw DB matches projection')
            w=e['policy_in'];o=e['policy_out'];a=e['policy_authority'];rc=e['policy_exit']
            if t in (2,4,5):
                stage={2:1,4:2,5:3}[t];now=t-1;plane=raw[obs*80:(obs+1)*80];ident=p[obs]
                check(isinstance(w,bytes) and len(w)==64 and isinstance(o,bytes) and len(o)==16 and rc==0 and w+o==plane,'real relay bytes')
                check(z['policy']=={'stage':stage,'now_tick':now,'input_hex':w.hex(),'output_hex':o.hex(),'exit_code':rc,'authority':a},'typed exchange')
                check(struct.unpack('>16i',w)[1:3]==(stage,now) and struct.unpack('>4i',o)[0]==stage,'offsets')
                check((ident['ordinal'],ident['case_ordinal'],ident['stage'],ident['tick'],ident['input_bytes'],ident['output_bytes'],ident['exit_code'],ident['input_sha256'],ident['output_sha256'])==(obs,ci,stage,now,64,16,0,h(w),h(o)) and type(ident['pid']) is int and ident['pid']>1,'relay process')
                private=hp(b'R15.A1.private.frame.1',private,w,o);obs+=1
            else:check((w,o,a,rc,z['policy'])==(None,None,None,None,None),'unexpected private event')
            world=hp(b'R15.A1.world.1',i(t),bind,e['state_json'])
            chain=hp(b'R15.A1.event.1',previous,i(t+1),i(t),e['request_id'].encode('ascii'),meta['case_json'] if t==0 else b'',e['state_json'],e['effect_json'] or b'',e['acq_previous_json'] or b'',w or b'',o or b'',a.encode('ascii') if a is not None else b'',i(rc) if rc is not None else b'',world,private)
            for key,value in [('world_sha256',world),('event_sha256',chain),('private_sha256',private)]:
                check(e[key]==z[key]==value.decode('ascii'),key)
            previous=chain
    check(obs==504 and len(original)==170,'canonical originals')
    ipc=[d/'policy-transport.bin',d/'policy-process.jsonl'];check(set(original+ipc)==set(z for z in d.rglob('*') if z.is_file()),'unclassified files')
    out={'status':'CUSTODY_ONLY_OK','scope':'native-public-A1','cases':168,'snapshots':1008,'transitions':840,'transport_frames':obs,'transport_bytes':len(raw),'scientific_files':len(original),'ipc_files':len(ipc),'scoring_performed':False}
    if export:
        record=work/'custody';record.mkdir();out['canonical_index_sha256']=manifest(record/'canonical-170.sha256',d,original);out['ipc_index_sha256']=manifest(record/'ipc-2.sha256',d,ipc)
        with (record/'custody.json').open('x') as s:json.dump(out,s,sort_keys=True,indent=2);s.write('\n')
    return out
def test_existing_custody():
    if not os.environ.get('R15_A1_NATIVE_WORK'):
        import pytest
        pytest.skip('requires an existing authorized run; this test cannot start one')
    check(verify(Path(os.environ['R15_A1_NATIVE_WORK']),Path(os.environ['R15_A1_PUBLIC_CASES']))['status']=='CUSTODY_ONLY_OK','return status')
if __name__=='__main__':
    arg=argparse.ArgumentParser();arg.add_argument('--work',type=Path,required=True);arg.add_argument('--cases',type=Path,required=True);q=arg.parse_args()
    print(json.dumps(verify(q.work,q.cases,export=True),sort_keys=True))
