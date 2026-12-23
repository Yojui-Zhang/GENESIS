"""O09 true single-file fork, guarded append, delayed private reads, independent replay."""
import math,os,resource,json,struct,sys
from contextlib import closing
from pathlib import Path
from .world_fork_cli import invoke
from .study_mounted_linear_body import MAT,GEO,MAT_HASH,GEOM_HASH,ROLE,SHAPE,BODY,ROOT,canon,f,snap,raw,check_close,nearest_mm
from .study_g2_short_sensor import verify_assets,G2PINS,ASSETS
from .study_world_observer import hx,jdump,checkpins,PINS
from .study_world_cutover import H,n
from .study_genesis_bridge import readonly
from .study_genesis_gain import yes

RULE=b'I2O09.single-native-branch.v1';WORLD=b'O09-one-world';BODY=BODY
PEERS={1:b'research-root',3:b'private-A',4:b'private-B'}
def snapshot(path):
    with closing(readonly(path)) as db:
        yes(db.execute('pragma integrity_check').fetchall()==[('ok',)],'database integrity')
        return {t:db.execute('SELECT * FROM '+t+' ORDER BY 1').fetchall() for t in ('history','o9_contract','o9_events')}
def exact_ticket(ep,root,digest,br,g,h,t):
    owner=PEERS[br];session=b'registered-port-v1/'+owner
    full=canon(ep,WORLD,owner,BODY,session,root,digest,n(br),n(g),n(h),n(t));tag=H(full)
    return full,tag,dict(world=WORLD.decode(),owner=owner.decode(),body=BODY.decode(),session=session.decode(),root=root.decode(),parent_digest=digest.decode(),
                         tag=tag.decode(),branch=br,generation=g,head=h,tick=t)
def expected_tip(branch,gen,known):
    return max([i for i,r in known.items() if i<=gen and r['branch']==branch],default=0)
def audit(path,mass):
    base=snapshot(path);root=snap(0,2.,0.,0.)
    bind=H(RULE,WORLD,ROLE,SHAPE,MAT_HASH.encode(),BODY,b'96/1m/world-z/Gravity60.v1')
    asset=hx(b'wf1-gravity60-v1/'+bind+root).encode()
    rs=hx(asset+b'1/0/1'+root+hx(b'root').encode()+hx(asset).encode()).encode()
    yes(base['history']==[(1,0,1,root,b'root',asset,rs)],'changed original history root')
    config=canon(RULE,WORLD,asset,rs,ROLE,SHAPE,MAT_HASH.encode(),f(mass),BODY,n(96),b'fixed-pose/wf1-gravity60-v1/plane-z1m')
    ep=H(config);yes(base['o9_contract']==[(1,config,ep)],'incorrect current authority provenance')
    expected=[(1,1,b'C',0,1,b'checkpoint'),(2,3,b'F',0,0,b'fork-A'),(2,4,b'F',0,0,b'fork-B'),
              (3,3,b'J',200,200,b'act-A'),(4,4,b'J',-200,-200,b'act-B'),(5,3,b'C',0,76,b'clock-A76'),
              (6,4,b'C',0,76,b'clock-B76'),(7,3,b'C',0,77,b'clock-A77'),(8,4,b'C',0,77,b'clock-B77')]
    known={1:dict(id=1,branch=1,state=root,digest=rs,tick=0,z=2.,v=0.)};proper=[]
    yes(len(base['o9_events'])==len(expected),'not exactly the preregistered ancestry')
    for i,(e,ex) in enumerate(zip(base['o9_events'],expected),2):
        pa,br,k,j,arg,key=ex;ident,parent,branch,kind,milli,state,request,payload,digest,receipt=e
        yes((ident,parent,branch,kind,milli,request)==(i,pa,br,k,j,key),'wrong typed action/ancestry or globally reused revision')
        p=known[pa];yes(expected_tip(p['branch'],i-1,known)==pa,'wrong real prior branch head')
        tick,z,v,g=struct.unpack('>iddd',state);t0,z0,v0=p['tick'],p['z'],p['v']
        if k==b'C':t=arg;x=z0+(t-t0)/60.*v0;vel=v0
        elif k==b'J':t=t0;x=z0;vel=v0+(j/1000.)/mass
        else:t=t0;x=z0;vel=v0;yes(state==p['state'],'fork changed physical state')
        yes(tick==t,'event timestamp');check_close(z,x);check_close(v,vel);check_close(g,0.)
        full,tag,_=exact_ticket(ep,rs,p['digest'],p['branch'],i-1,pa,t0)
        pay=canon(full,tag,k,n(arg),key)
        yes(payload==pay and digest==H(ep,n(i),n(pa),n(br),p['digest'],k,n(j),state,key,pay),'bad parent or row payload chain')
        dp=mass*(v-v0);work=.5*mass*(v*v-v0*v0);check_close(dp,j/1000.);check_close(work,v0*(j/1000.)+(j/1000.)**2/(2*mass))
        expected_receipt=H(ep,digest,pay,f(j/1000.),f(dp),f(work))
        yes(receipt==expected_receipt,'unbound effects/receipt')
        known[i]=dict(id=i,branch=br,state=state,digest=digest,tick=tick,z=z,v=v)
        proper.append(dict(id=i,parent=pa,branch=br,kind=k.decode(),tick=tick,z_m=z,v_m_s=v,g_m_s2=g,j_mNs=j,delta_p_Ns=dp,signed_work_J=work,digest=digest.decode(),receipt=receipt.decode()))
    yes(known[2]['state']==known[3]['state']==known[4]['state'],'structural fork not from actual same parent')
    return ep,rs,known,proper
def run(binary,assets,out):
    yes(len(os.sched_getaffinity(0))==1 and resource.getrlimit(resource.RLIMIT_AS)==(536870912,536870912) and resource.getrlimit(resource.RLIMIT_FSIZE)==(1048576,1048576),'compute and output limits')
    verify_assets(assets);checkpins()
    pins={**G2PINS,'native/world/mounted_linear_body.hpp':'b57c10994af2c1315d74fad5bfd2a267d535b4c7de74172e405de5f07d67ef4e','native/world/g2_body_properties.hpp':'3882382a67ab26524bc15ca6d3707c70907f88a3483794b081d8ffca5a63a413','native/world/world_coast_cutover.hpp':'76327faa13deda9c4cd732faa367bec1d109861c235754bf7c57ab70a8db3fa3'}
    def verify():yes(all(hx((ROOT/k).read_bytes())==v for k,v in pins.items()) and hx(MAT.read_bytes())==MAT_HASH and hx(GEO.read_bytes())==GEOM_HASH,'changed native physics/asset')
    verify();out.mkdir(mode=0o700,exist_ok=False);path=out/'only-world.sqlite';ids=set();record=[];snapshots=[];num=0
    with (out/'custody.jsonl').open('x') as log:
        def call(cmd,b=1,t=None,key='',value=0,success=True,new=False,who=None):
            nonlocal num
            q=dict(command=cmd,branch=b,principal=who or PEERS[b].decode(),key=key,value=value)
            if t is not None:q['ticket']=t
            prior=snapshot(path) if path.exists() else None;before=hx(path.read_bytes()) if prior else None
            p=invoke(binary,assets,path,q);log.write(jdump([q,p.returncode,p.stdout.decode(),p.stderr.decode()])+'\n');log.flush();yes(p.returncode==0,'native endpoint failed: '+p.stderr.decode())
            x=json.loads(p.stdout)
            for key in ('writer_pid','actor_pid'):
                if key in x:yes(x[key]>0 and x[key] not in ids,'nonfresh source/actor PID');ids.add(x[key]);num+=int(key=='actor_pid')
            after=snapshot(path);checksum=hx(path.read_bytes())
            if not new:yes(prior==after and before==checksum,'rejected or pure read/replay changed the physical database')
            elif prior:
                yes(prior['history']==after['history'] and prior['o9_contract']==after['o9_contract'] and prior['o9_events']==after['o9_events'][:-1] and len(after['o9_events'])==len(prior['o9_events'])+1,'existing parent or sibling rewritten on append')
            yes(x['success']==success,'unexpected command success/failure: '+cmd+' '+str(x))
            gen=1+len(after['o9_events']);heads=[max([r[0] for r in after['o9_events'] if r[2]==branch],default=(1 if branch==1 else 0)) for branch in (1,3,4)]
            yes(x['generation']==gen and x['heads']==heads,'incorrect live global/branch cursor')
            clean={k:v for k,v in x.items() if k not in ('writer_pid','actor_pid')};record.append(dict(request=q,response=clean,db_sha_before=before,db_sha_after=checksum,actual_actor='actor_pid'in x))
            snapshots.append((gen,heads,checksum));return x
        def grant(b):return call('ticket',b)['ticket']
        def accepted(x,i):yes(x['revision']==i and len(x['receipt'])==64,'wrong event acknowledgement')
        def observe(b,t,status,mm=None):
            r=call('observe',b,t,success=status==1);want=raw(mm).hex() if status==1 else '04ffff'
            yes(r['packet']==r['ack']==want and r['actual_projections']==int(status==1) and ('actor_pid' in r),'wrong actual private delayed packet')
            return r
        start=call('init',new=True);mass=start['mass_kg'];check_close(mass,400*.5*48*.0608695652173913**2*math.sin(2*math.pi/48)*.33)
        legacy=call('legacy',success=False);yes(legacy.get('legacy_insert_attempts')==legacy.get('legacy_trigger_hits')==1,'wrong old authority fence')
        t=grant(1);accepted(call('checkpoint',1,t,'checkpoint',1,new=True),2)
        t=grant(1);accepted(call('fork',1,t,'fork-A',new=True),3)
        t=grant(1);accepted(call('fork',1,t,'fork-B',new=True),4)
        a=grant(3);b=grant(4)
        call('act',4,a,'cross-branch-before',200,success=False)
        call('act',3,a,'cross-owner',200,success=False,who='private-B')
        bad=dict(a,parent_digest='wrong-parent');call('act',3,bad,'foreign-parent',200,success=False)
        bad=dict(a,root='wrong-root');call('act',3,bad,'wrong-root',200,success=False)
        bad=dict(a,session='wrong-session');call('act',3,bad,'wrong-session',200,success=False)
        bad=dict(a,body='wrong-body');call('act',3,bad,'wrong-body',200,success=False)
        call('act',3,a,'zero-typed-J',0,success=False)
        failed=call('fault-act',3,a,'act-A',200,success=False)
        yes(failed['rejected']=='injected branch action before commit' and failed['atomic_visibility']==[5,5,4,4,3,4,1,0] and failed['private_in']==failed['private_out']=='02','uncommitted A-effect/receipt escaped')
        ax=call('act',3,a,'act-A',200,new=True);accepted(ax,5);yes(ax['private_in']==ax['private_out']=='02','wrong external A cue')
        same=call('act',3,a,'act-A',200);yes(same['receipt']==ax['receipt'] and 'actor_pid' not in same,'exact replay acted again')
        call('act',3,a,'act-A',-200,success=False);call('act',4,a,'act-A',200,success=False)
        call('act',4,b,'act-B',-200,success=False)
        b5=grant(4);yes(b5['head']==b['head']==4 and b5['generation']==5,'stale B did not regrant same branch tip')
        bx=call('act',4,b5,'act-B',-200,new=True);accepted(bx,6);yes(bx['private_in']==bx['private_out']=='01','wrong external B cue')
        a6=grant(3);accepted(call('coast',3,a6,'clock-A76',76,new=True),7)
        a7=grant(3);observe(3,a7,4)
        b7=grant(4);accepted(call('coast',4,b7,'clock-B76',76,new=True),8)
        b8=grant(4);observe(4,b8,4)
        a8=grant(3);accepted(call('coast',3,a8,'clock-A77',77,new=True),9)
        a9=grant(3);r1=observe(3,a9,1,998);observe(4,a9,4)
        b9=grant(4);accepted(call('coast',4,b9,'clock-B77',77,new=True),10)
        observe(3,a9,4)
        a10=grant(3);yes(a10['head']==a9['head']==9 and a10['generation']==10 and a10['parent_digest']==a9['parent_digest'],'new global epoch did not preserve older branch local tip')
        r2=observe(3,a10,1,998);b10=grant(4);r3=observe(4,b10,1,672)
        close_sha=hx(path.read_bytes());end=call('inspect')
        # Each call launched a separate process and closed the DB; the final reopen is one more actual authority process.
        r4=observe(3,a10,1,998);r5=observe(4,b10,1,672);yes(close_sha==hx(path.read_bytes()),'reopen mutated already closed branching world')
    ep,rs,known,events=audit(path,mass)
    for op in record:
        q=op['request'];r=op['response']
        if 'ticket' in r:
            t=r['ticket'];p=known[t['head']];_,_,proof=exact_ticket(ep,rs,p['digest'],p['branch'],t['generation'],t['head'],p['tick'])
            yes(t==proof,'independent ticket binding mismatch')
        if q['command']=='observe' and r['success']:
            t=q['ticket'];head=t['head'];source=7 if t['branch']==3 else 8;mm=nearest_mm((known[source]['z']-.165)-1);wire=raw(mm)
            yes(r['source'].encode()==H(ep,t['tag'].encode(),known[source]['digest'],known[head]['digest'],n(76),n(77),wire),'wrong exact branch/clock/source envelope')
    phi=math.inf
    for e in events:phi=min(phi,e['z_m']+start['min_local_z']-start['sleeve_zmax'])
    yes(phi>1.3 and end['heads']==[2,9,10] and end['generation']==10 and len(end['rows'])==10,'invalid final authority or free-space bound')
    for e,q in zip(events,end['rows'][1:]):yes(q[0]==e['id'] and q[-2]==e['digest'] and q[-1]==e['receipt'],'reopened physical chain does not match independent database')
    delta=known[7]['z']-known[8]['z'];check_close(delta,2*.2*1.25/mass)
    verify_assets(assets);verify()
    return dict(schema='I2O09.1',status='ACCEPT_TRUE_SINGLE_DATABASE_BRANCH_HISTORY_ENGINEERING_ONLY',frozen_sources={**PINS,**pins},assets=ASSETS,
        geometry_receipt=GEOM_HASH,material_definition=MAT_HASH,closed_database_sha=close_sha,root=rs.decode(),commands=record,events=events,
        common_parent=2,children=[3,4],final_global_generation=10,final_branch_heads=[2,9,10],true_branch_range_separation_mm=delta*1000,
        minimum_axial_gap_m=phi,accounting=dict(databases=1,commands=len(record),native_pids=len(ids),actor_calls=num,retained_branch_events=9,nonzero_true_impulses=2,
          external_cue_attempts=3,actor_bytes=6+6*sum(r['request']['command']=='observe' for r in record),scratch_bound_mib=7),
        scope='Single research authority with immutable sibling histories, typed external cue actions, branch-bound delayed local read-only receivers; no learnt policy, multi-agent world, general Studio integration, or milestone upgrade.')
if __name__=='__main__':print(jdump(run(*(Path(x).resolve() for x in sys.argv[1:]))))
