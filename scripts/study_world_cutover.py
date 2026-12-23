"""O02 version handoff and original-solver coast. Reads O01 fixtures without modifying them."""
import json
from contextlib import closing
from hashlib import sha256
from pathlib import Path
import resource
import shutil
import sqlite3
import struct
import subprocess
import sys
from .study_genesis_bridge import readonly
from .study_genesis_gain import yes
from .study_world_observer import checkpins, PINS, rows, worldcheck, jdump, hx

SHA=('c664c1eb03b72a80cdbdb4ce14c7099db089eede6a242fbc86af21bf25aed091','f40a0f1f5065629639fd2a6699f34fd2a584e28cc07c96f8eaeea40d0c9d81ab')
ARMS=('v1_reference','fault','v1_first','empty_sealed','active')
SOLVER=PINS['native/world/gravity.hpp'];RULE=b'Gravity60.v1.coast/60Hz/epoch-2';BIND='I2-O01-existing-native-fixture-v1'
def n(i):return struct.pack('>q',i)
def frame(b):return struct.pack('>I',len(b))+b
def H(*b):return hx(b''.join(frame(x) for x in b)).encode()
def fp(rr):
    z=b'native-world-v1-prefix.rows.1'
    for r in rr:z+=b''.join(n(i) for i in r[:3])+b''.join(frame(x) for x in r[3:])
    return hx(z)
def wanted(p,older,inc):
    with closing(readonly(p)) as db:
        names=[r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE name LIKE 'o2_%' ORDER BY name")]
        if inc:
            yes(names==sorted(['o2_handoff','o2_tail','o2_fence_add','o2_fence_change','o2_fence_remove','o2_one_tail']),'not exactly one authorized cutover')
            meta=db.execute('SELECT * FROM o2_handoff').fetchall();tail=db.execute('SELECT * FROM o2_tail ORDER BY id').fetchall()
        else:yes(not names,'partial handoff retained');meta=[];tail=[]
    allold=rows(p);yes(allold[:6]==older,'mutated an original legacy row')
    return allold,meta,tail
def verify_tail(m,mt,tt,older,law):
    parts=[RULE]+[m[k].encode() for k in ('instance','file_sha','root','tip','prefix','asset','solver')]+[n(6),n(5),n(2)]
    tag=H(*parts);seal=(2,2,6,5)+tuple(m[k].encode() for k in ('instance','file_sha','root','tip','prefix','asset','solver'))+(RULE,tag)
    yes(mt==[seal],'unbound source/instance/solver/rule/authority');prev=older[5]
    for i,row in enumerate(tt,7):
        ident,parent,branch,state,key,payload,stamp=row
        yes((ident,parent,branch)==(i,i-1,5) and state==law[i-7] and key==('v2-coast-'+str(66+6*(i-7))).encode(),'not native coast under same time/branch')
        yes(payload==f'I2O02/v2/coast/{parent}/{66+6*(i-7)}'.encode() and
            H(tag,n(i),n(parent),n(5),prev[6],state,key,payload)==stamp,'independent v2 envelope and digest')
        prev=row
def receipt(path,program,arm,q,ids,log):
    p=subprocess.run([str(program/'world'),arm,str(path)],input=jdump(q).encode(),capture_output=True,timeout=6)
    yes(p.returncode==0,f'{arm}: {p.returncode} {p.stderr.decode()}');r=json.loads(p.stdout);pid=r['writer_pid']
    yes(pid>0 and pid not in ids,'nonfresh authority process');ids.add(pid)
    log.write(jdump([path.name,arm,r])+'\n');return {k:v for k,v in r.items() if k!='writer_pid'}
def original_views(older,base):
    a=[]
    for idx in (3,5):
        for t in (0,30,42,48,54,60):
            if t<30:q=base[0]
            elif t==60:q=base[idx]
            else:q=base[idx-1]
            tick,z,v,g=q;dt=(t-tick)/60;xx=z+dt*(v+.5*g*dt);vv=v+g*dt
            a.append((t,xx,vv,g))
    return a
def one(qdir,out,b,i,config,chosen_sha,ids,log,srcname=None):
    path=qdir/(srcname or f'world-{i}.sqlite');yes(path.is_file() and not path.is_symlink() and not any(Path(str(path)+s).exists() for s in ('-journal','-wal','-shm')),'source must be closed, intact, regular')
    raw=path.read_bytes();yes(hx(raw)==chosen_sha,'wrong previously frozen input DB')
    old=rows(path);z,v,g,side,bind=config;base=worldcheck(old,z,v,g,side,bind);ev=original_views(old,base)
    common=dict(z=z,v=v,g=g,binding=bind,file_sha=chosen_sha,root=old[0][6].decode(),tip=old[5][6].decode(),prefix=fp(old),asset=old[0][5].decode(),solver=SOLVER)
    outputs={};reference=None
    for arm in ARMS:
        cp=out/f'{i}-{arm}.sqlite';yes(not cp.exists(),'occupied research copy');shutil.copyfile(path,cp);yes(cp.read_bytes()==raw,'not exact physical copy')
        q={**common,'instance':f'I2O02-reg-{i}-{arm}'};result=receipt(cp,b,arm,q,ids,log);rr=[result]
        if arm=='active':
            pre,meta,tail=wanted(cp,old,True);yes(len(pre)==6 and len(tail)==1,'not actually closed between processes');verify_tail(q,meta,tail,old,reference)
            rr.append(receipt(cp,b,'resume',q,ids,log))
        migrated=arm in ('empty_sealed','active');orig,meta,tail=wanted(cp,old,migrated)
        lastlen={'v1_reference':8,'fault':7,'v1_first':7,'empty_sealed':6,'active':6}[arm]
        yes(len(orig)==lastlen,'old effective writer or source was not isolated')
        if arm=='v1_reference':
            reference=[r[3] for r in orig[6:]]
            for j,state in enumerate(reference):
                t,xx,vv,gg=struct.unpack('>iddd',state);tt,zz,vr,gr=base[5];dt=(t-tt)/60.
                yes(t==66+6*j and max(abs(xx-(zz+dt*vr+.5*gr*dt*dt)),abs(vv-vr-gr*dt),abs(gg-gr))<1e-12,'analytical SI coast disagreement')
        if len(orig)>6:yes(all(r[3]==reference[k] for k,r in enumerate(orig[6:])),'original physical baseline mismatch')
        if migrated:verify_tail(q,meta,tail,old,reference)
        yes(len(tail)==(2 if arm=='active' else 0),'unexpected current tail or repeated effect')
        for report in rr:
            oldread=report['old_native_replay'];yes(len(oldread['root_and_both_old_branches'])==6,'old replay skipped')
            for audit,r in zip(oldread['root_and_both_old_branches'],old):
                yes((audit['id'],audit['parent'],audit['branch'],bytes.fromhex(audit['state']),audit['digest'].encode())==(r[0],r[1],r[2],r[3],r[6]),'legacy path changed')
            views=oldread['old_solver_12_views'];yes(len(views)==12 and all(max(abs(a-b) for a,b in zip(v0,struct.unpack('>iddd',bytes.fromhex(s0))))<=1e-12 for v0,s0 in zip(ev,views)),'old solver/past branch projection changed')
            for rc in report['legacy_fences']:yes(rc=={'ordinary_insert':1,'observed_o2_fence_trigger':1,'legacy_api_error':'database step failed'},'not an actual old writer SQLite insert reaching the fence')
            if 'witness' in report:yes(report['witness']=={'tentative_schema_objects':6,'concurrent_schema_objects':0,'concurrent_legacy_rows':6,'concurrent_prefix_exact':True},'uncommitted simultaneous visibility not demonstrated')
        rejected=sum(len(r['legacy_fences']) for r in rr);yes(rejected=={'v1_reference':0,'fault':0,'v1_first':0,'empty_sealed':3,'active':4}[arm],'missing real old refused request')
        if arm=='active':yes(rr[1]['current_head']==8 and rr[1]['old_archive_head']==6 and rr[0]['current_duplicate_replayed'] and rr[0]['current_negative_controls']==4,'open-file live or legacy repair failed')
        outputs[arm]=dict(final_DB_sha=hx(cp.read_bytes()),old_rows=len(orig),v2_rows=len(tail),old_replayed_per_process=6,
            old_views_per_process=12,opened_writer_processes=len(rr),native_sql_insert_fences=rejected,atomic_witness=rr[0].get('witness'),
            v2_states=[dict(id=r[0],parent=r[1],branch=r[2],t_z_v_g=list(struct.unpack('>iddd',r[3])),digest=r[6].decode()) for r in tail],
            v1_native_reference=[list(struct.unpack('>iddd',r[3])) for r in orig[6:]],schema_visible=migrated)
    yes(path.read_bytes()==raw and rows(path)==old,'original file modified')
    return dict(source_file_sha=chosen_sha,old_world_root=common['root'],physical_prefix_digest=common['prefix'],old_head_digest=common['tip'],arms=outputs)
def run(b,src,out,design=None):
    f,h=resource.getrlimit(resource.RLIMIT_FSIZE);yes(0<f<=h<=1048576,'hard per-file cap');checkpins();out.mkdir(exist_ok=False,mode=0o700)
    if design is None:design=[((1.2,.3,-.6,1,BIND),SHA[0],None),((-1.2,-.3,.6,-1,BIND),SHA[1],None)]
    r=[];ids=set()
    with (out/'native-custody.jsonl').open('x') as log:
        for i,(cfg,expected,name) in enumerate(design):r.append(one(src,out,b,i,cfg,expected,ids,log,name))
    yes(len(ids)==6*len(r) and all(x.stat().st_size<=1048576 for x in out.iterdir()),'PID or file budget')
    return dict(schema='I2O02.v1',pinned_sources=PINS,worlds=r,total_closed_copies=5*len(r),actual_writer_PIDs=len(ids),
        actual_new_v2_coasts=2*len(r),actual_legacy_sql_fence_rejections=7*len(r),source_files_remain_exact=True,
        scope='Research copies; archived v1 reads vs joined v2 active head. One identical coast solver, no body impulse, no access control against arbitrary SQL.')
if __name__=='__main__':
    if len(sys.argv)!=4:raise SystemExit('BIN CLOSED_O01_SOURCE_DIR NEW_OUTPUT')
    print(jdump(run(Path(sys.argv[1]),Path(sys.argv[2]),Path(sys.argv[3]))))
