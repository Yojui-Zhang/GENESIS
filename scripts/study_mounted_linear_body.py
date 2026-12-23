"""Single-axis mounted-sensor closed loop. The verifier never sends actor input or actions."""
import json, math, os, resource, struct, subprocess, sys
from contextlib import closing
from pathlib import Path
from .study_genesis_bridge import readonly
from .study_genesis_gain import yes
from .study_world_observer import hx,jdump,checkpins,PINS
from .study_world_cutover import H,n,frame
from .study_g2_short_sensor import G2PINS,ASSETS,verify_assets

ROOT=Path(__file__).resolve().parents[1]
MAT=ROOT/'docs/I2_O07_MATERIAL.json';GEO=ROOT/'docs/I2_O06_RESULTS.json'
MAT_HASH='7bd73b0d69639c825a5fe2d229e04d7775f5cca141039e25dfe3684091fdaedb'
GEOM_HASH='9f6017b924d324b6c5b64db4856c7366e7a3b54fc3ab7a5b16367498c2c2349d'
RULE=b'GENESIS.I2-O07.linear-mounted-body.v1';OWNER=b'own-pin-observer';BODY=b'O07-derived-29-flat-0-short-uniform-400'
ROLE=b'7d36a3a71799177dd39e1385f8cd70449b91b0a39bed9353d963165f78e0e60a';SHAPE=b'947d999f26225469d9a64cc330addac1ae04f667f03a53b198bb9f6ec7497cf1'
def canon(*xs):return b''.join(frame(x) for x in xs)
def f(v):return struct.pack('>d',v)
def snap(t,z,v,g):return struct.pack('>iddd',t,z,v,g)
def raw(mm):return b'\x01'+struct.pack('>H',mm)
def check_close(x,y):yes(math.isfinite(x) and abs(x-y)<2e-10,'SI divergence')
def choice(v,goal):
    if v is None:return 0
    return min((0,-200,200),key=lambda j:abs(v+(j//200)*163-goal))
def independent_range(z,mount):return abs(z+(-.165 if mount==96 else .165)-1.)
def nearest_mm(m):return math.floor(m*1000+.5)
def table(d,name):return d.execute('SELECT * FROM '+name+' ORDER BY 1').fetchall()
def inspect(source,idx,goal,mode,instance,native,fail=False):
    with closing(readonly(source)) as d:
        rr=table(d,'history');cc=table(d,'o7_contract');ee=table(d,'o7_tail');dd=table(d,'o7_decision')
        yes(d.execute('pragma integrity_check').fetchall()==[('ok',)] and d.execute('pragma journal_mode').fetchone()==('delete',),'SQLite custody')
    inst=instance.encode();method=mode.encode();bind=H(RULE,inst,ROLE,SHAPE,MAT_HASH.encode(),BODY,OWNER,n(idx),b'fixed-pose/z=1m/COM-line/Gravity60.v1')
    init=snap(0,2.,0.,0.);asset=hx(b'wf1-gravity60-v1/'+bind+init).encode()
    rootTag=hx(asset+b'1/0/1'+init+hx(b'root').encode()+hx(asset).encode()).encode()
    yes(rr==[(1,0,1,init,b'root',asset,rootTag)],'legacy root mutated or unbound')
    mass=native['mass_kg'];radius=.0608695652173913;length=.33
    analytical=.5*48*radius**2*math.sin(2*math.pi/48)*length*400
    check_close(mass,analytical);check_close(native['volume_m3']*400,mass)
    mo=-.165 if idx==96 else .165;check_close(native['mount_local_z'],mo)
    config=canon(RULE,bind,rootTag,asset,ROLE,MAT_HASH.encode(),f(mass),OWNER,BODY,n(idx),n(goal),method);epoch=H(config)
    yes(cc==[(1,config,epoch)],'unbound material/owner/sensor/clock world epoch')
    v0=1000+nearest_mm(abs(mo))*(1 if idx==97 else -1) if mode in 'MS' else 1000 if mode=='C' else None
    front=raw(v0) if v0 is not None else bytes.fromhex('02ffff')
    j=choice(v0,goal);yes(native['input']==(struct.pack('>H',goal)+front).hex() and native['choice']==j and
        native['choice_hex']=={0:'00',-200:'01',200:'02'}[j],'policy boundary or initial choice')
    stepv=(j/1000.)/mass
    steps=[(1,2.,0.,0.,b'C',0)]
    if not fail:
        if j:steps.append((1,2.,stepv,0.,b'J',j))
        steps.extend([(76,2.+1.25*stepv,stepv,0.,b'C',0),(77,(2.+1.25*stepv)+(1/60.)*stepv,stepv,0.,b'C',0)])
    yes(len(ee)==len(steps),'wrong count of committed world events')
    prev=rootTag;source_tag=first_pay=None
    for pos,(r,step) in enumerate(zip(ee,steps),2):
        ident,pa,br,kind,imp,physical,key,payload,stamp=r;t,z,dz,g,k,amt=step
        yes((ident,pa,br,kind,imp)==(pos,pos-1,1,k,amt),'not one typed authority')
        tick,zz,vv,gg=struct.unpack('>iddd',physical);yes(tick==t,'clock error')
        for a,b in zip((zz,vv,gg),(z,dz,g)):check_close(a,b)
        if k==b'C':expected=canon(epoch,b'clock',n(pa),n(t));yes(key==f'clock-{t}'.encode(),'wrong clock identity')
        else:expected=first_pay;yes(key==b'self-action','unbound action identity')
        yes(payload==expected and stamp==H(epoch,n(pos),n(pa),n(1),prev,k,n(amt),physical,key,payload),'row or replay changed')
        if pos==2:
            source_tag=H(epoch,rootTag,stamp,n(0),n(1),n(idx),n(goal),front)
            first_pay=canon(epoch,OWNER,BODY,source_tag,stamp,b'self-action',n(1),n(2),n(1),n(j),n(goal),b'mN.s')
        prev=stamp
    if fail:
        yes(j==200 and dd==[] and native['fault']==[3,1,2,0] and native['head']==2,'injected write escaped or did not use real pulse')
        return dict(source_rows=1,tail_rows=1,tentative_native_and_concurrent=native['fault'],committed_impulses=0,committed_decisions=0)
    decision_revision=3 if j else 2;act_digest=ee[decision_revision-2][8]
    fv=canon(f(j/1000.),f(mass*(stepv-0.)),f(.5*mass*(stepv*stepv-0.)))
    yes(dd==[(1,b'self-action',first_pay,decision_revision,front,fv,H(epoch,act_digest,first_pay,front,fv))],'private provenance/action/flux receipt mismatch')
    final=independent_range(2.+1.25*stepv,idx);measured=nearest_mm(final);residual=measured-goal
    yes(native['terminal_source'].encode()==H(epoch,ee[-2][8],ee[-1][8],n(76),n(77),n(idx),b'M',raw(measured)),'wrong terminal cursor/lag/attachment')
    yes(native['early']=='04ffff' and native['result']==raw(measured).hex() and native['reply']==struct.pack('>h',residual).hex() and native['signed_instrument_error_mm']==residual,'wrong, premature, or unread final sensor')
    check_close(native['physical_range_m'],final)
    err=abs(1000.*final-goal);loss=[abs(1000.*independent_range(2.+1.25*(z/1000.)/mass,idx)-goal) for z in (-200,0,200)]
    best=min(loss);regret=err-best;yes(regret>=-1.e-7,'negative regret')
    least=min(step[1]+native['min_local_z_m']-native['sleeve_max_z_m'] for step in steps);check_close(least,native['minimum_free_axial_gap_m']);yes(least>1.3,'body sweep may intersect housing')
    return dict(vertex=idx,goal_mm=goal,method=mode,private_initial_wire=native['input'],selected_mNs=j,actual_range_at_76_mm=1000.*final,
        returned_mm=measured,actor_signed_residual_mm=residual,abs_true_error_mm=err,reachable_at_4mm=best<=4,hit_at_4mm=err<=4,
        analytic_counterfactual_losses_mm_for_minus_zero_plus=loss,regret_mm=max(0.,regret),axial_gap_bound_z_m=least,
        abs_impulse_Ns=abs(j)/1000.,delta_momentum_Ns=mass*stepv,external_work_J=.5*mass*stepv*stepv,
        typed_impulse_rows=int(bool(j)),clock_rows=3,world_writes_after_legacy_root=len(ee),root=rootTag.decode(),final_digest=prev.decode())
def run(bin,base,out):
    yes(len(os.sched_getaffinity(0))==1 and resource.getrlimit(resource.RLIMIT_AS)==(536870912,536870912) and resource.getrlimit(resource.RLIMIT_FSIZE)==(1048576,1048576),'single CPU / address-space / file limits');verify_assets(base);checkpins()
    pins=dict(G2PINS);pins['native/world/g2_body_properties.hpp']='3882382a67ab26524bc15ca6d3707c70907f88a3483794b081d8ffca5a63a413';pins['native/world/world_coast_cutover.hpp']='76327faa13deda9c4cd732faa367bec1d109861c235754bf7c57ab70a8db3fa3'
    yes(all(hx((ROOT/k).read_bytes())==v for k,v in pins.items()) and hx(MAT.read_bytes())==MAT_HASH and hx(GEO.read_bytes())==GEOM_HASH,'fixed implementation or input altered')
    out.mkdir(mode=0o700,exist_ok=False);ids=set();cases={};stats={};database={};controlled={};rawfile=out/'custody.jsonl'
    with rawfile.open('x') as log:
        def call(stage,path,idx,goal,mode,instance,controls=False):
            record=dict(stage=stage,mount=idx,goal=goal,method=mode,instance=instance,controls=controls)
            p=subprocess.run([str(bin/'world'),str(path),str(base),str(MAT),str(GEO),str(bin/'actor')],input=jdump(record).encode(),capture_output=True,timeout=12)
            log.write(jdump([path.name,record,p.returncode,p.stdout.decode(),p.stderr.decode()])+'\n');log.flush()
            yes(p.returncode==0,'native case did not complete: '+p.stderr.decode());x=json.loads(p.stdout)
            for k in ('writer_pid','actor_pid'):
                if k in x:
                    z=x[k];yes(z>0 and z not in ids,'fresh native process');ids.add(z)
            return x
        for idx in (96,97):
            for goal in (1000,835,1165):
                for mode in 'MSCU':
                    label=f'v{idx}-g{goal}-{mode}';dest=out/(label+'.sqlite');first=not cases
                    x=call('run',dest,idx,goal,mode,label,first)
                    y=inspect(dest,idx,goal,mode,label,x);before=hx(dest.read_bytes());r=call('reopen',dest,idx,goal,mode,label)
                    yes(r['rows']==x['rows'] and r['decision']==x['choice'] and r['result']==x['result'] and r['terminal_source']==x['terminal_source'] and hx(dest.read_bytes())==before,'new PID could not reproduce chosen history')
                    if first:
                        controlled=x['controls'];yes(controlled==dict(legacy_insert_attempts=1,legacy_trigger_hits=1,ineligible_intents=5,exact_replays=3,conflicts=2),'missing actual denial controls')
                    else:yes(not x['controls'],'controls changed workload')
                    cases[label]=y;database[label]=before
        label='fault-lower-common-M';dest=out/(label+'.sqlite');x=call('fault',dest,96,1000,'M',label)
        fault=inspect(dest,96,1000,'M',label,x,True);database[label]=hx(dest.read_bytes())
        for extra in ('deny-original','deny-foreign'):
            disabled=out/(extra+'.sqlite');r=call(extra,disabled,96,1000,'M',extra)
            yes(r['denied_pre_root'] and not disabled.exists(),'unauthorized derived body created a database')
    for k in 'MSCU':
        rr=[r for r in cases.values() if r['method']==k]
        stats[k]=dict(cases=len(rr),hits=sum(r['hit_at_4mm'] for r in rr),reachable=sum(r['reachable_at_4mm'] for r in rr),
            impulse_rows=sum(r['typed_impulse_rows'] for r in rr),total_absolute_error_mm=sum(r['abs_true_error_mm'] for r in rr),total_regret_mm=sum(r['regret_mm'] for r in rr),
            abs_impulse_Ns=sum(r['abs_impulse_Ns'] for r in rr),external_work_J=sum(r['external_work_J'] for r in rr))
    for v in (96,97):
        for target in (835,1000,1165):
            m=cases[f'v{v}-g{target}-M'];s=cases[f'v{v}-g{target}-S']
            yes(all(m[t]==s[t] for t in ('private_initial_wire','selected_mNs','returned_mm','abs_true_error_mm','actor_signed_residual_mm')) and m['regret_mm']<1.e-7,'same-information point control disagrees or a suboptimal choice')
            yes(m['hit_at_4mm']==m['reachable_at_4mm'],'missed feasible or fabricated infeasible case')
            for k in 'CU':
                a=cases[f'v96-g{target}-{k}'];b=cases[f'v97-g{target}-{k}']
                yes(a['private_initial_wire']==b['private_initial_wire'] and a['selected_mNs']==b['selected_mNs'],'same actor-visible initial wire distinguished mount')
    yes([cases[f'v{v}-g1000-M']['selected_mNs'] for v in (96,97)]==[200,-200] and
        all(not cases[f'v{v}-g1000-{a}']['hit_at_4mm'] for v in (96,97) for a in 'CU') and len(ids)==76,'critical counterexample or custody failed')
    verify_assets(base);yes(all(hx((ROOT/k).read_bytes())==v for k,v in pins.items()) and hx(MAT.read_bytes())==MAT_HASH,'sources changed')
    return dict(schema='I2-O07.1',status='ACCEPT_FIXED_MOUNTED_SENSING_IN_AUTHORED_LINEAR_WORLD_ONLY',geometry_receipt=GEOM_HASH,material_definition=MAT_HASH,frozen_assets=ASSETS,
        original_pin_mass_kg=None,derived_density_kg_m3=400,algorithm_sources={**PINS,**pins},closed_database_hashes=database,
        cases=list(cases.values()),method_totals=stats,transaction_and_provenance_controls=controlled,failure_retained=fault,negative_pre_root_materials=2,
        accounting=dict(normal_worlds=24,additional_rolled_back_worlds=1,fresh_existing_world_reopens=24,distinct_native_processes=len(ids),complete_actor_wire_bytes=24*11,
          incomplete_fault_actor_wire_bytes=6,scratch_file_bound_mib=30,clock_commits=24*3+1,input_action_is_causal_only_once=True),
        scope='Uniform simulated new body; stable positive-side distance, fixed orientation and one axial impulse. Full mesh and correctly mounted offset tie. Center-only ablates information. No rotation, contact, learnt policy, original material inference, O05 result, or G4/GSC upgrade.')
if __name__=='__main__':
    print(jdump(run(*(Path(a).resolve() for a in sys.argv[1:]))))
