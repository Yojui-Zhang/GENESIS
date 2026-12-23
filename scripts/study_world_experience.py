"""O04: a new owned action, a resident actor's legal experience and a real, optional cold check."""
from contextlib import closing
from pathlib import Path
import json
import resource
import shutil
import struct
import subprocess
import sys
from .study_genesis_bridge import readonly
from .study_genesis_gain import yes
from .study_world_cutover import H, n, BIND
from .study_world_observer import hx, jdump, checkpins
from .study_world_impulse import original, oldtables, current, pack, unpack, at, wire, physical_close
from .study_world_impulse import SOURCES, SRC_TIPS, ROOT, BODIES, BODY, BODY_SHA, SC, OWNER, FRAME, UNIT, ACT, ADAPTERS

SC4=b'I2O04.Gravity60.BoundedPersonal.v4';POL=b'native-two-byte-ruler/905/885/v1';SENSOR=b'unsigned-z-mm1-lag1';KEY=b'clock-with-owned-state'
UNKNOWN=bytes.fromhex('02ffff')
def native(b,mode,path,q):
    p=subprocess.run([str(b/'world'),mode,str(path),str(BODIES),str(b/'actor')],input=jdump(q).encode(),capture_output=True,timeout=8)
    yes(p.returncode==0,f'{mode} {path.name}: {p.returncode}: {p.stderr.decode()}')
    return json.loads(p.stdout)
def provenance(path):
    with closing(readonly(path)) as db:
        return tuple(db.execute(f'SELECT * FROM {t} ORDER BY 1').fetchall() for t in ('o4_gate','o4_B','o4_receipt'))
def config(old,raw,con,instance,grams,mode,controls):
    z,v,g,side,bind=con
    return dict(source_file=hx(raw),source_tip=old[2][-1][6].decode(),instance=instance,body=BODY[grams],mass_g=grams,z=z,v=v,g=g,binding=bind,mode=mode,controls=controls)
def audit(path,old,q,a,d,fault):
    v1,tm,v2=old;v2_7,v2_8=v2;mt=tm[0];ec,tt,flux=current(path);o4,bc,rr=provenance(path);grams=q['mass_g'];m=grams/1000
    body=q['body'].encode();mode=q['mode'].encode();registration=pack(SC,q['instance'].encode(),q['source_file'].encode(),mt[6],mt[7],v2_8[6],mt[8],mt[9],mt[10],BODY_SHA.encode(),body,OWNER,FRAME,n(grams),UNIT,ACT)
    epoch=H(registration);yes(ec==[(3,registration,epoch)] and len(tt)==(2 if fault else 3) and len(flux)==1,'old active fixture not a genuinely new owned trajectory')
    r71=wire(at(unpack(v2_7[3]),71)[1]);src71=H(epoch,v2_7[6],v2_8[6],n(71),r71);origin=unpack(v2_8[3]);prev=origin;tag=v2_8[6]
    states=[]
    for k,row in enumerate(tt):
        i,parent,br,kind,j,blob,key,pay,stamp=row;s=unpack(blob);yes((i,parent,br)==(9+k,8+k,5),'physical lineage')
        if i==9:
            yes((kind,j,key)==(b'impulse',200,b'authored-intent') and pay==pack(SC,b'act',key,OWNER,body,UNIT,n(3),n(5),n(8),v2_8[6],n(72),src71,n(200)),'actor requested a different impulse')
            expected=(72,origin[1],origin[2]+.2/m,origin[3]);f=flux[0]
            physical_close([struct.unpack('>d',x)[0] for x in f[5:8]],(.2,.2,origin[2]*.2+.2**2/(2*m)))
            yes(f[:5]==(9,key,body,OWNER,grams) and f[8]==H(epoch,stamp,body,OWNER,n(grams),*f[5:8]),'unbound new impulse or duplicate effect')
        else:
            t=78 if i==10 else 79;expected=at(prev,t)
            yes(kind==b'coast' and j==0 and key==(b'clock-to-78' if i==10 else KEY) and pay==pack(SC,b'clock',n(parent),n(t)),'not a true v3-compatible coast')
        physical_close(s,expected);yes(stamp==H(epoch,n(i),n(parent),n(5),tag,kind,n(j),blob,key,pay),'independent old solver envelope')
        tag=stamp;prev=s;states.append(s)
    material=pack(SC4,epoch,tt[0][8],tt[1][8],OWNER,body,BODY_SHA.encode(),FRAME,POL,SENSOR,mode,n(2),n(10))
    ent=H(material);yes(o4==[(4,10,material,ent)],'wrong joined authority')
    truth77=wire(at(states[0],77)[1]);obs=UNKNOWN if mode==b'blind' else truth77;cap=obs[1:] if mode!=b'discard' else bytes.fromhex('ffff')
    src77=H(ent,tt[0][8],tt[1][8],n(77),n(78),SENSOR,obs)
    firstin=(b'N' if mode==b'discard' else b'A')+r71+obs;firstout=b'J\x00\xc8'+cap
    yes(a['actor_in']==firstin.hex() and a['actor_out']==firstout.hex() and a['delivered77']==obs.hex() and a['r71_source'].encode()==src71 and a['delivered77_source'].encode()==src77,'resident one-PID action and consequent exposure')
    yes(a['legacy_v3_insert_and_fence']==[1,1],'prior unmodified v3 did not reach real SQL barrier')
    true78=wire(states[1][1]);yes(a['physical_head']==(10 if fault else 11) and d['physical_head']==a['physical_head'],'clock head changed on passive resume')
    basic=dict(physical_r77_mm=int.from_bytes(truth77[1:],'big'),physical_r78_mm=int.from_bytes(true78[1:],'big'),source=q['source_file'],
        body=q['body'],mode=q['mode'],initial_private_wire=firstin.hex(),true_private_output=firstout.hex(),old_v3_SQL_fenced=1,
        new_J=1,new_committed_coasts=len(tt)-1,DB_sha=hx(path.read_bytes()),fault=fault)
    if fault:
        yes(not bc and not rr and a['inside']==[11,1,1] and a['outside']==[10,0,0] and d['no_private_recovery'] and d['actor_pid']==0,'injected uncommitted history leaked into later identity')
        return dict(**basic,committed_capsule=None,choice=None,delivered_r78_mm=None,inside=a['inside'],concurrent_RO=a['outside'])
    bt=H(ent,n(11),OWNER,body,POL,src77,cap);payload=pack(SC4,KEY,OWNER,body,POL,ent,n(5),src77,cap,n(79));co=H(SC4,ent,n(11),tt[2][8],bt,payload)
    yes(bc==[(11,OWNER,body,POL,src77,cap,bt)] and rr==[(11,KEY,payload,ent,tt[2][8],bt,co)] and a['joint_head'].encode()==d['joint_head'].encode()==co
        and a['v3_projection'].encode()==tt[2][8] and a['v3_projection']!=a['joint_head'],'not anchored to one composite physics + private experience revision')
    val=int.from_bytes(cap,'big');rule=b'U' if val==65535 else b'R' if val<905 else b'S'
    yes(d['choice'].encode()==rule and d['projections']==int(rule==b'R'),'wrong direct same-information decision or surprising sensor purchase')
    recv=b'D'+cap+UNKNOWN;send=rule;actual=None
    if rule==b'R':
        actual=int.from_bytes(true78[1:],'big');expected=(b'Y' if actual<=885 else b'N')+true78[1:];recv+=true78;send+=expected
        yes(d['answer']==expected.hex() and d['late_source'].encode()==H(epoch,tt[1][8],n(78),true78),'not a real gated newly delivered ruler at 79')
    else:yes('answer' not in d and 'late_source' not in d,'skip or unknown fabricated an observation')
    yes(d['actor_in']==recv.hex() and d['actor_out']==send.hex(),'cold actor had unregistered data or failed to receive')
    if q['controls']:yes(a['bad_seals']==3 and d['denied_wrong_tickets']==5,'missing binding negatives')
    return dict(**basic,committed_capsule=cap.hex(),composite_W=co.decode(),physical_projection=tt[2][8].decode(),source_r77=src77.decode(),
        equal_info_decision=rule.decode(),choice=d['choice'],delivered_r78_mm=actual,late_private_in=d['actor_in'],late_private_out=d['actor_out'])
def one(bin,src,out,old,raw,con,i,m,mode,fault,ids,sessions,log,controls):
    name=f'{i}-{m}-{mode}'+('-fault' if fault else '');p=out/(name+'.sqlite');yes(not p.exists(),'occupied destination');shutil.copyfile(src,p)
    q=config(old,raw,con,'O04-'+name,m,mode,controls);a=native(bin,'fault' if fault else 'start',p,q)
    yes(oldtables(p)==old,'earlier generation moved')
    snapshot=p.read_bytes();d=native(bin,'absent' if fault else 'resume',p,q)
    yes(p.read_bytes()==snapshot and oldtables(p)==old and src.read_bytes()==raw,'passive cold choice or rejected resume changed committed data')
    for label,res in (('resident',a),('cold',d)):
        log.write(jdump([name,label,res])+'\n');log.flush()
        nids={res['writer_pid']}|({res['actor_pid']} if res['actor_pid'] else set())
        yes(len(nids)==1+bool(res['actor_pid']) and not nids&ids and res['session'] not in sessions and len(res['session'])==32,'PID/session reuse')
        ids.update(nids);sessions.add(res['session'])
    return audit(p,old,q,a,d,fault),q,p
def run(bin,src,out):
    yes(resource.getrlimit(resource.RLIMIT_FSIZE)==(1048576,1048576),'hard file cap');checkpins()
    yes(hx(BODIES.read_bytes())==BODY_SHA and all(hx((ROOT/f).read_bytes())==h for f,h in ADAPTERS.items()),'changed older interface')
    out.mkdir(mode=0o700,exist_ok=False);a=[];ids=set();sessions=set()
    with (out/'native-custody.jsonl').open('x') as log:
        for i,side in enumerate((1,-1)):
            p=src/f'{i}-active.sqlite';con=(1.2*side,.3*side,-.6*side,side,BIND);old,raw=original(p,SOURCES[i],con);yes(old[2][-1][6].decode()==SRC_TIPS[i],'wrong initial parent')
            for m in (1000,2000):
                for mode in ('live','blind','discard'):
                    result,_,_=one(bin,p,out,old,raw,con,i,m,mode,False,ids,sessions,log,i==0 and m==1000 and mode=='live')
                    yes(result['physical_r77_mm']==((923,915) if not i else (890,898))[int(m==2000)] and
                        result['physical_r78_mm']==((911,901) if not i else (871,881))[int(m==2000)],'predeclared native real-world temporal ruler')
                    a.append(result)
            if i==0:a.append(one(bin,p,out,old,raw,con,i,1000,'live',True,ids,sessions,log,False)[0])
    yes(len(a)==13 and len(ids)==51 and len(sessions)==26 and len(list(out.iterdir()))==14,'registered custody size')
    decisions=[x['choice'] for x in a];yes([decisions.count(x) for x in ('R','S','U',None)]==[2,2,8,1],'wrong complete denominators')
    return dict(schema='I2O04.v1',accepted_joint_W=12,aborted_joint_W=1,actual_private_choices={'RECHECK':2,'SKIP':2,'UNKNOWN':8},
        new_r78_deliveries=2,actual_J=13,actual_coasts=25,successful_writer_and_actor_PIDs=51,real_sessions=26,observed_old_v3_SQL_fences=13,
        private_bytes_cross_restart=2,all_private_wire_bytes=252,source_O02=SOURCES,body_definition_sha=BODY_SHA,
        scope='Two finite source mirrors and two designer masses. New resident action/measurement and one later hand-written selective check, not optimality or learning.',records=a)
def demo(args):
    if args[0]=='start' and len(args) in (4,5):
        b,src,d=map(Path,args[1:4]);m=int(args[4]) if len(args)==5 else 1000;yes(m in BODY,'registered grams: 1000 or 2000')
        sha=hx(src.read_bytes());yes(sha in SOURCES,'requires one registered immutable O02 active source');i=SOURCES.index(sha);s=(1,-1)[i]
        con=(1.2*s,.3*s,-.6*s,s,BIND);old,raw=original(src,sha,con);d.mkdir(mode=0o700,exist_ok=False);p=d/'world.sqlite';shutil.copyfile(src,p)
        q=config(old,raw,con,'O04-owned-start-'+str(i)+'-'+str(m),m,'live',False);(d/'public-binding.json').write_text(jdump(q)+'\n')
        r=native(b,'start',p,q);return {'phase':'start-done','physical_head':r['physical_head'],'joint_world_head':r['joint_head'],'actor_exited':True}
    if args[0]=='resume' and len(args)==3:
        b,d=map(Path,args[1:]);q=json.loads((d/'public-binding.json').read_text());r=native(b,'resume',d/'world.sqlite',q)
        return {'phase':'resume','physical_head':r['physical_head'],'joint_world_head':r['joint_head'],'choice':r['choice'],'actual_ruler_deliveries':r['projections'],
                'received_mm':int(r['answer'][2:],16) if 'answer' in r else None}
    raise SystemExit('start BIN REGISTERED_O02_DB NEW_DIR [1000|2000], or resume BIN EXISTING_DIR')
if __name__=='__main__':
    args=sys.argv[1:]
    if args and args[0] in ('start','resume'):print(jdump(demo(args)))
    elif len(args)==4 and args[0]=='study':print(jdump(run(*(Path(x) for x in args[1:]))))
    else:raise SystemExit('study BIN O02_SOURCE_DIR NEW_CUSTODY, or start/resume')
