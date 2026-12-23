"""I2-O08 independent source/provenance, timeline, custody and bounded decision audit."""
import json, math, os, resource, struct, subprocess, sys
from pathlib import Path
from contextlib import closing
from .study_mounted_linear_body import (MAT,GEO,MAT_HASH,GEOM_HASH,ROLE,SHAPE,BODY,OWNER,ROOT,canon,f,snap,raw,check_close,choice,nearest_mm)
from .study_g2_short_sensor import verify_assets,ASSETS,G2PINS
from .study_world_observer import hx,jdump,checkpins,PINS
from .study_world_cutover import H,n
from .study_genesis_bridge import readonly
from .study_genesis_gain import yes

RULE=b'I2-O08-neutral-body-v1';TEACHER=b'registered-teacher'
MASS=400*.5*48*(.0608695652173913**2)*math.sin(2*math.pi/48)*.33
TIMES=(0,0,37,37,38,38,113,113,114,125,126)
KINDS=b'TDCDCSCSCCC'
MOUNT=-.165
def local(z):return (z+MOUNT)-1.
def intwire(j):return {0:'00',-200:'01',200:'02'}[j]
def three(v):return raw(nearest_mm(v))
def inspect(path,inst,goal,d,arm,teach,wake=None):
    with closing(readonly(path)) as con:
        yes(con.execute('PRAGMA integrity_check').fetchall()==[('ok',)],'database integrity')
        db={t:con.execute('SELECT * FROM '+t+' ORDER BY 1').fetchall() for t in ('history','o8_contract','o8_events','o8_memory')}
    bind=H(RULE,ROLE,SHAPE,MAT_HASH.encode(),BODY,OWNER,b'neutral-geometry-no-goal/no-disturbance')
    s0=snap(0,2.,0.,0.);asset=hx(b'wf1-gravity60-v1/'+bind+s0).encode()
    root=hx(asset+b'1/0/1'+s0+hx(b'root').encode()+hx(asset).encode()).encode()
    yes(db['history']==[(1,0,1,s0,b'root',asset,root)],'unbound or changed neutral root')
    mass=teach['mass_kg'];check_close(mass,MASS);check_close(teach['mount'],MOUNT)
    conf=canon(RULE,inst.encode(),asset,root,ROLE,SHAPE,MAT_HASH.encode(),f(mass),OWNER,BODY,n(96),b'fixed-pose/Gravity60.v1/virtual-plane-z1m');epoch=H(conf)
    yes(db['o8_contract']==[(1,conf,epoch)],'wrong immutable new-world body or opaque instance')
    cap=struct.pack('>H',goal);hh=cap.hex()
    yes(all(teach[k]==hh for k in ('teacher_input','teacher_output','resident_input','resident_output')),'teaching not truly delivered')
    if wake is None:
        yes(db['o8_events']==db['o8_memory']==[] and teach['fault_witness']==[2,1,1,0],'orphaned capsule/fault visibility');return dict(root=root.decode(),event_count=0,memory_count=0,witness=teach['fault_witness'])
    yes(wake['mass_kg']==mass and wake['root']==root.decode(),'new PID changed physical source')
    teacher_source=H(epoch,root,TEACHER,OWNER,BODY,b'lesson',n(0));teach_payload=canon(TEACHER,OWNER,BODY,teacher_source,cap)
    q=(d/1000.)/mass;early=2.+(37/60.)*q;distance=local(early)
    observed=nearest_mm(distance);shown=observed if arm!='U' else None
    wire=(cap if arm!='B' else b'\xff\xff')+(raw(observed) if arm!='U' else b'\x02\xff\xff')
    chosen=choice(shown,goal) if arm!='B' else 0
    yes(wake['private_first']==wire.hex() and wake['private_pick']==intwire(chosen) and wake['private_brake_cue']=='52' and wake['private_brake']==intwire(-chosen),'new policy did not act on sealed information or brake')
    own=(chosen/1000.)/mass;terminal=early+1.25*own
    truth=local(terminal);measured=nearest_mm(truth)
    ans=struct.pack('>h',measured-goal).hex() if arm!='B' else '7fff'
    for k in ('private_result1','private_result2'):yes(wake[k]==raw(measured).hex(),'incorrect actual private terminal measurement')
    for k in ('private_error1','private_error2'):yes(wake[k]==ans,'incorrect policy receipt of terminal')
    states=[(0,2.,0.,0),(0,2.,q,d),(37,early,q,0),(37,early,0.,-d),(38,early,0.,0),(38,early,own,chosen),(113,terminal,own,0),(113,terminal,0.,-chosen),(114,terminal,0.,0),(125,terminal,0.,0),(126,terminal,0.,0)]
    yes(len(db['o8_events'])==len(states),'nonunique or incomplete timeline')
    stamps={1:root};raw_states={1:s0};audit=[];event_rows=[];all_ticks=[];previous=(0,2.,0.);flux={'environment':[],'own':[]}
    for pos,(r,state,k) in enumerate(zip(db['o8_events'],states,KINDS),2):
        kind=bytes([k]);t,z,v,j=state;ident,parent,branch,typ,author,imp,bs,key,pay,stamp=r
        auth={b'T':TEACHER,b'D':b'environment-test',b'C':b'clock',b'S':OWNER}[kind]
        yes((ident,parent,branch,typ,author,imp,key)==(pos,pos-1,1,kind,auth,j,f'event-{pos}'.encode()),'wrong event provenance/principal/J')
        tt,zz,vv,gg=struct.unpack('>iddd',bs);yes(tt==t,'wrong physical clock');check_close(zz,z);check_close(vv,v);check_close(gg,0.)
        extra=b''
        if kind==b'T':extra=teach_payload
        elif kind==b'D':extra=b'external-d'
        elif pos==7:
            true_range=raw(observed);source=H(epoch,stamps[5],stamps[6],n(37),n(38),OWNER,BODY,n(96),true_range)
            extra=canon(source,OWNER,BODY,wire)
        elif pos==9:extra=H(stamps[7],b'self-brake')
        yes(pay==canon(epoch,n(pos),kind,n(j),extra) and stamp==H(epoch,n(pos),n(parent),n(branch),stamps[parent],kind,author,n(j),bs,key,pay),'event-digest, observation custody or registered payload mismatch')
        stamps[pos]=stamp;raw_states[pos]=bs;event_rows.append(dict(id=pos,tick=tt,z_m=zz,v_m_s=vv,kind=typ.decode(),j_mNs=j,digest=stamp.decode()))
        pt,pz,pv=previous
        if kind==b'C':
            for u in range(pt+1,t+1):
                x=pz+(u-pt)/60.*pv;all_ticks.append((u,x,pv))
        elif kind in (b'D',b'S'):
            k0='environment' if kind==b'D' else 'own'
            dp=mass*(vv-pv);work=.5*mass*(vv**2-pv**2);check_close(dp,j/1000.);check_close(work,pv*(j/1000.)+(j/1000.)**2/(2*mass))
            flux[k0].append(dict(revision=pos,tick=t,j_Ns=j/1000.,dp_Ns=dp,signed_work_J=work,is_skip=j==0))
        previous=(tt,zz,vv)
        audit.append(snap(tt,zz,vv,gg).hex())
    for src,now,t,u,k in ((9,10,113,114,"post_brake_source"),(11,12,125,126,"hold_end_source")):
        yes(wake[k].encode()==H(epoch,stamps[src],stamps[now],n(t),n(u),OWNER,BODY,n(96),raw(measured)),"incorrect exact post-brake/hold-end source")
    bseal=H(epoch,stamps[2],OWNER,BODY,root,teacher_source,cap)
    yes(db['o8_memory']==[(1,OWNER,BODY,root,teacher_source,cap,stamps[2],bseal)],'broken ownership, teaching or instance binding')
    # Explicit post-brake revision at t113, then each following physical tick; no interpolation through instant impulse.
    kept=[(113,event_rows[7]['z_m'],event_rows[7]['v_m_s'])]+[a for a in all_ticks if 114<=a[0]<=125]
    yes(len(kept)==13,'incorrect short-window denominator')
    err=abs(1000.*truth-goal);worst=max(abs(1000.*local(x)-goal) for _,x,_ in kept);maxv=max(abs(v) for _,_,v in kept)
    margin=min([z+teach['min_local_z']-teach['sleeve_max_z'] for _,z,_ in all_ticks]+[r['z_m']+teach['min_local_z']-teach['sleeve_max_z'] for r in event_rows]);yes(margin>1.3,'free-space path invalid')
    losses=[abs(1000.*local(early+1.25*(a/1000.)/mass)-goal) for a in (-200,0,200)]
    for name,ls in flux.items():
        yes(len(ls)==2 and abs(sum(i['dp_Ns'] for i in ls))<1e-10 and abs(sum(i['signed_work_J'] for i in ls))<1e-10,'signed effect does not balance')
    return dict(root=root.decode(),target_mm=goal,external_first_mNs=d,method=arm,teaching_cap=hh,private_wake_input=wire.hex(),selected_mNs=chosen,
        new_true_distance_mm=distance*1000,delivered_final_mm=measured,final_range_mm=truth*1000,short_window_worst_error_mm=worst,window_samples=13,max_abs_velocity_m_s=maxv,
        all_13_in_target_band_with_vzero=worst<=4 and maxv<1e-12,actual_final_error_mm=err,analytic_three_grid_losses_mm=losses,regret_mm=max(0.,err-min(losses)),
        gap_m=margin,world_events=event_rows,pre_decision_raw_state_bytes=audit[:5],step_samples=[[i,z,v] for i,z,v in all_ticks],impulse_flux=flux,
        terminal_return1=ans,terminal_return2=ans,teaching_receipt=bseal.decode())
def run(bin,base,out):
    yes(len(os.sched_getaffinity(0))==1 and resource.getrlimit(resource.RLIMIT_AS)==(536870912,536870912) and resource.getrlimit(resource.RLIMIT_FSIZE)==(1048576,1048576),'fixed compute budget')
    verify_assets(base);checkpins()
    pins={**G2PINS,'native/world/g2_body_properties.hpp':'3882382a67ab26524bc15ca6d3707c70907f88a3483794b081d8ffca5a63a413','native/world/mounted_linear_body.hpp':'b57c10994af2c1315d74fad5bfd2a267d535b4c7de74172e405de5f07d67ef4e','native/world/world_coast_cutover.hpp':'76327faa13deda9c4cd732faa367bec1d109861c235754bf7c57ab70a8db3fa3'}
    def verify():yes(all(hx((ROOT/p).read_bytes())==v for p,v in pins.items()) and hx(MAT.read_bytes())==MAT_HASH and hx(GEO.read_bytes())==GEOM_HASH,'frozen explicit new-body sources')
    verify();out.mkdir(mode=0o700,exist_ok=False);cases=[];ids=set();hashes={};checks={}
    with (out/'custody.jsonl').open('x') as log:
        def call(path,q):
            p=subprocess.run([str(bin/'world'),str(path),str(base),str(MAT),str(GEO),str(bin/'actor')],input=jdump(q).encode(),capture_output=True,timeout=12)
            log.write(jdump([path.name,q,p.returncode,p.stdout.decode(),p.stderr.decode()])+'\n');log.flush()
            yes(p.returncode==0,'native world failed: '+p.stderr.decode());r=json.loads(p.stdout)
            for k in ('writer_pid','teacher_pid','resident_pid','actor_pid'):
                if k in r:yes(r[k]>0 and r[k] not in ids,'nonfresh process across lifecycle');ids.add(r[k])
            return r
        for goal in (755,915):
            for d in (-200,200):
                for arm in 'FBU':
                    idx=f'world-{len(cases):02d}';p=out/(idx+'.sqlite');ctl=not cases
                    t=call(p,dict(stage='teach',instance=idx,goal=goal,controls=ctl))
                    r=call(p,dict(stage='resume',instance=idx,disturbance=d,arm=arm,controls=ctl))
                    row=inspect(p,idx,goal,d,arm,t,r);sha=hx(p.read_bytes());v=call(p,dict(stage='reopen',instance=idx));yes(v['rows']==r['rows'] and v['cap']==t['resident_output'] and hx(p.read_bytes())==sha,'true fresh process replay or private memory drift')
                    hashes[idx]=sha;cases.append(row)
                    if ctl:
                        checks=dict(old_insert_and_trigger=t['legacy'],wrong_teacher=t['wrong_teacher'],exact_teach_replay=t['exact_teach_replay'],wrong_memory_or_source=r['bad_bindings'],exact_decision_replay=r['valid_replay'])
        idx='world-12';p=out/(idx+'.sqlite');t=call(p,dict(stage='fault',instance=idx,goal=755));fault=inspect(p,idx,755,0,'F',t);sha=hx(p.read_bytes());q=call(p,dict(stage='fault-reopen',instance=idx));yes(q['cap']=='ffff' and q['rows']==t['rows'] and not q['policy_launched'] and hx(p.read_bytes())==sha,'recovered uncommitted B or policy');hashes[idx]=sha
    yes(len(ids)==76 and len({r['root'] for r in cases})==1,'non-neutral initial root or insufficient PID witness')
    sel=lambda g,d,a:next(r for r in cases if (r['target_mm'],r['external_first_mNs'],r['method'])==(g,d,a))
    methods={}
    for g in (755,915):
        for d in (-200,200):
            yes(sel(g,d,'F')['regret_mm']<1e-7,'full information direct rule not optimal')
            yes(sel(g,-200,'U')['private_wake_input']==sel(g,200,'U')['private_wake_input'] and sel(g,-200,'U')['selected_mNs']==sel(g,200,'U')['selected_mNs'],'masked ruler revealed D')
            yes(sel(755,d,'B')['private_wake_input']==sel(915,d,'B')['private_wake_input'] and sel(755,d,'B')['selected_mNs']==sel(915,d,'B')['selected_mNs'],'masked B revealed T')
            yes(all(sel(g,d,a)['pre_decision_raw_state_bytes']==sel(755,d,'F')['pre_decision_raw_state_bytes'] for a in 'FBU'),'teaching changed external physical prefix')
    for arm in 'FBU':
        rr=[r for r in cases if r['method']==arm];hit=sum(r['all_13_in_target_band_with_vzero'] for r in rr);yes(hit==(4 if arm=='F' else 2),'failed registered joint dependency')
        sums={}
        for who in ('environment','own'):
            flux=[f for r in rr for f in r['impulse_flux'][who]]
            sums[who]=dict(abs_impulse_Ns=sum(abs(f['j_Ns']) for f in flux),positive_work_J=sum(max(0.,f['signed_work_J']) for f in flux),
                negative_work_J=sum(min(0.,f['signed_work_J']) for f in flux),nonzero_effects=sum(not f['is_skip'] for f in flux))
        methods[arm]=dict(success=hit,eligible=4,regret_mm=sum(r['regret_mm'] for r in rr),flux=sums)
    verify();verify_assets(base)
    return dict(schema='I2O08.1',status='ACCEPT_BOUNDED_TAUGHT_GOAL_AND_FRESH_SENSOR_DEPENDENCE',geometry_source=GEOM_HASH,material_definition=MAT_HASH,frozen_sources={**PINS,**pins},frozen_assets=ASSETS,
        neutral_root=cases[0]['root'],cases=cases,summary=methods,fault=fault,controls=checks,closed_database_hashes=hashes,
        accounting=dict(normal_worlds=12,fault_worlds=1,unique_native_processes=76,normal_cold_actor_wire_bytes=12*18,teacher_and_resident_wires_bytes=13*8,
          world_clock_events=12*6,external_nonzero_impulses=12*2,own_nonzero_impulses=4,scratch_conservative_mib=19),
        scope='Fixed authored body, externally taught objective (not self-invented), new legal delayed local sensing, scripted external disturbances, one policy choice followed by its own scheduled opposing impulse, 13 discrete samples through 0.2s zero-drift hold. No learned control, long-term adaptability, O05, G4/GSC or milestone upgrade.')
if __name__=='__main__':print(jdump(run(*(Path(v).resolve() for v in sys.argv[1:]))))
