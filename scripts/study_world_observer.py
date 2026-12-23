"""O01: observational boundary on unmodified native WorldRevision; independent SI, SQL and wire audit."""
from collections import Counter
from contextlib import closing
from hashlib import sha256
from math import floor
from pathlib import Path
import json
import os
import resource
import struct
import subprocess
import sys
from .study_genesis_bridge import readonly
from .study_genesis_gain import yes

PINS={'native/world/history.hpp':'16ac09c1df180d3bc9f9d9c3f8db23170c007dd0edc3668287c730f1050e504d',
      'native/world/gravity.hpp':'fcd0fafeb25298598ba9c21febacebaf9e131e63b7cc9395f09ef400f5d55c81',
      'native/studio/world.cpp':'e3ea5041168885229ddfb67e3f18cd7dee35c4171c1baf9407272796f860335f'}
Q=((1,0,42),(1,0,42),(0,0,48),(1,0,48),(1,0,54),(1,1,54),(1,2,54),(1,3,54),(1,4,54),
   (1,5,54),(1,6,54),(1,7,54),(1,0,30),(1,0,51),(1,0,61),(2,0,54),(1,0,54))
CLOCK=(42,43,49,49)+(55,)*13;VALID={1,3,4,16};SKIP=2
CT=('before_delivery','valid42','skip','valid48','valid54','other_peer','sibling_as_self','foreign_world_mount',
    'bad_parent_digest','generation5','retired_session','wrong_sensor','outside_window','not_scheduled','beyond_parent','unsupported_action','valid54_repeat')
WORLDS=((1.2,.3,-.6,1),(-1.2,-.3,.6,-1),(3.2,.3,-.6,1),(4.1,.3,-.6,1))
def hx(raw):return sha256(raw).hexdigest()
def jdump(o):return json.dumps(o,sort_keys=True,allow_nan=False,separators=(',',':'))
def step(z,v,g,dt):return z+dt*(v+.5*g*dt),v+g*dt
def checkpins():
    root=Path(__file__).resolve().parents[1]
    yes(all(hx((root/f).read_bytes())==h for f,h in PINS.items()),'pinned official world or Studio source changed')
def rows(path):
    with closing(readonly(path)) as db:
        return list(db.execute('SELECT * FROM history ORDER BY id'))
def call(bin,action,path,req,code=0):
    p=subprocess.run([str(bin/'world'),action,str(path),str(bin/'actor')],input=jdump(req).encode(),capture_output=True,timeout=6)
    yes(p.returncode==code,f'{action}: {p.returncode} {p.stderr.decode()}')
    if code:
        yes(not p.stdout,'rejected preflight dispatched an observer');return p.stderr.decode().strip()
    return json.loads(p.stdout)
def worldcheck(records,z,v,g,sign,binding):
    yes(len(records)==6,'authority history length');z30,v30=step(z,v,g,.5);z60,v60=step(z,v,g,1.)
    states=[(0,z,v,g),(60,z60,v60,g),(30,z30,v30,.4*sign),(60,*step(z30,v30,.4*sign,.5),.4*sign),
            (30,z30,v30,-1.2*sign),(60,*step(z30,v30,-1.2*sign,.5),-1.2*sign)];parts=[0,1,1,3,1,5];branches=[1,1,3,3,5,5]
    root_blob=hx(b'wf1-gravity60-v1/'+binding.encode()+struct.pack('>iddd',0,z,v,g)).encode()
    for i,(ident,parent,b,state,key,payload,stamp) in enumerate(records):
        true=states[i];actual=struct.unpack('>iddd',state)
        yes((ident,parent,b)==(i+1,parts[i],branches[i]) and max(abs(a-b) for a,b in zip(true,actual))<=1e-12,
            'authority branch, ordering or SI')
        prior=records[parent-1][-1] if parent else b''
        yes(hx(prior+root_blob+f'{ident}/{parent}/{b}'.encode()+state+hx(key).encode()+hx(payload).encode()).encode()==stamp,
            'independent official history digest')
    yes(records[0][5]==root_blob and records[2][1]==records[4][1]==1,'not actual same ancestor')
    return states
def episode(bin,out,i,c,ledger,ids):
    z,v,g,side=c;db=out/f'world-{i}.sqlite';req=dict(side=side,z=z,v=v,g=g,binding='I2-O01-existing-native-fixture-v1')
    prep=call(bin,'prepare',db,req);snap=rows(db);raw=db.read_bytes();yes(len(raw)<=200000,'native DB expected bounded')
    states=worldcheck(snap,z,v,g,side,req['binding']);new=[prep['writer_pid']];root=snap[0][-1].decode();filehash=hx(raw)
    yes(prep['generation']==6 and prep['root']==root,'root mismatch')
    for j,o in enumerate(prep['old']):
        p=5 if j else 4;yes(o['generation']==5 and o['physical_parent']==p and o['parent_digest']==snap[p-1][-1].decode()
             and o['branch']==(5 if j else 3) and o['world_root']==root,'did not capture generation5 before final commit')
    reps=[];previous='';opaque=[];goodhash=[];req['old']=prep['old']
    ledger.write(jdump([i,'prepare',prep])+'\n')
    for sess in range(2):
        req['previous_epoch']=previous;obs=call(bin,'view',db,req)
        yes(obs['generation']==6 and obs['session']!=previous and len(obs['session'])==32,'no new real session')
        previous=obs['session'];opaque.append(previous);new.append(obs['writer_pid']);rr=[]
        for role,a in enumerate(obs['actors']):
            new.append(a['actor_pid']);cy=a['outer_authorized_cursor'];head=6 if role else 4;branch=5 if role else 3
            yes(cy['generation']==6 and cy['physical_parent']==head and cy['parent_digest']==snap[head-1][-1].decode() and cy['world_root']==root and
                cy['branch']==branch and max(r[0] for r in snap if r[2]==branch)==head and
                cy['actor']==('observer-B' if role else 'observer-A') and cy['body']=='gravity-body-1' and cy['sensor']=='unsigned-z-ruler-0' and
                cy['mount']==hx(b'I2O01.registered.instance/'+os.fsencode(db.resolve())),'real per-branch source / authorized cursor')
            actual=a['private_7B_exchanges'];projs=a['projected'];outer=a['trusted_receipts']
            yes(len(actual)==len(projs)==len(outer)==17 and projs==[int(k in VALID) for k in range(17)],'denied or skipped projection read state')
            for k,(cmd,ticket,at) in enumerate(Q):
                msg=bytes.fromhex(actual[k]);yes(len(msg)==7 and msg[:4]==struct.pack('>BBH',cmd,ticket,at),'unexpected private control information')
                status,mm=struct.unpack('>BH',msg[4:]);true=None
                if k in VALID:
                    pstate=states[2 if role==0 else 4]
                    zz,_=step(pstate[1],pstate[2],pstate[3],(at-30)/60.);true=abs(zz)
                    expected=(1,floor(true*1000+.5)) if true<=2 else (2,65535)
                else:expected=(3,65535) if k==SKIP else (4,65535)
                yes((status,mm)==expected and outer[k]=={**cy,'acquired':at,'delivered_clock':CLOCK[k],'status':status},
                    f'wire or source disagreement at {CT[k]}')
            rr.append(actual)
        if sess==0:yes(rr[0]!=rr[1] if abs(z)<2 else rr[0]==rr[1],'sibling selectivity / dark control')
        yes(rows(db)==snap and db.read_bytes()==raw,'observation or reopening changed authoritative bytes/rows')
        ledger.write(jdump([i,'session',sess,obs])+'\n');reps.append(rr);goodhash.append(hx(db.read_bytes()))
    yes(reps[0]==reps[1] and len(new)==len(set(new))==7 and not ids&set(new),'state leak between sessions / reused PID');ids.update(new)
    return dict(initial=[z,v,g],fork_g=[.4*side,-1.2*side],authority_db_sha=filehash,persistence_sha_after_each=goodhash,
        root=root,official_rows=6,sessions=2,actor_tapes_first_session=reps[0],
        legitimate_rulers_per_actor=[[struct.unpack('>BH',bytes.fromhex(t)[4:])[1] for k,t in enumerate(rr) if k in VALID] for rr in reps[0]],
        physical_heads=[4,6],branches=[3,5],generation=6),raw,req
def run(bin,out,worlds=WORLDS,formal=True):
    f,h=resource.getrlimit(resource.RLIMIT_FSIZE);yes(0<f<=h<=1048576,'per-file limit');checkpins();out.mkdir(mode=0o700,exist_ok=False)
    ids=set();rec=[];controls={}
    with (out/'private-actor-sessions.jsonl').open('x') as ledger:
        for i,c in enumerate(worlds):
            r,raw,req=episode(bin,out,i,c,ledger,ids);rec.append(r)
            if i==0:
                wrong={**req,'binding':'not-the-approved-asset'}
                controls['wrong_asset']=call(bin,'view',out/'world-0.sqlite',wrong,2);yes((out/'world-0.sqlite').read_bytes()==raw,'mismatched root modified')
                missing=out/'missing.sqlite';controls['missing']=call(bin,'view',missing,req,2);yes(not missing.exists(),'missing path created a world')
                blank=out/'registered-empty.sqlite';blank.touch(exist_ok=False);controls['empty']=call(bin,'view',blank,req,2);yes(blank.stat().st_size==0,'empty file populated')
    counts=Counter()
    for r in rec:
        for t in r['actor_tapes_first_session']:
            for s in t:counts[('','OK','UNKNOWN','SKIP','DENY')[bytes.fromhex(s)[4]]]+=2
    if formal:
        yes(len(rec)==4 and rec[0]['actor_tapes_first_session']==rec[1]['actor_tapes_first_session'] and
            rec[2]['actor_tapes_first_session']==rec[3]['actor_tapes_first_session'],'physically distinct private-history twins')
        yes(counts=={'OK':32,'UNKNOWN':32,'SKIP':16,'DENY':192} and len(ids)==28,'resource and denominator')
    yes(all(p.stat().st_size<=1048576 for p in out.iterdir()),'oversized experiment file')
    return dict(schema='I2O01.v1',source_pins=PINS,worlds=rec,requests=sum(counts.values()),outcomes=dict(counts),
                successful_processes=len(ids),rejected_preflight_processes=len(controls),preflight=controls,
                data_projected=sum(counts[n] for n in ('OK','UNKNOWN')),actor_payload_bytes=7*sum(counts.values()),
                source_clock='acquisition 42/48/54, first allowed delivery 43/49/55; 54 repeated; already closed authority',
                query_order=CT,procedure='No per-agent quota was persisted; fees denote calls and delivered bytes only.')
if __name__=='__main__':
    if len(sys.argv)!=3:raise SystemExit('BIN NEW_CUSTODY')
    print(jdump(run(Path(sys.argv[1]),Path(sys.argv[2]))))
