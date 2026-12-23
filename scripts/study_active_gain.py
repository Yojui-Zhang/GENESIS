"""L04 independent A0 SI, continuous support, acquisition and pre-sealed held-out effects audit."""
import os,sys,json,math,struct,subprocess,resource
from collections import defaultdict
from contextlib import closing
from hashlib import sha256
from pathlib import Path
from .study_genesis_bridge import readonly
from .study_genesis_gain import yes

ROOT=Path(__file__).resolve().parents[1]
PINS={'native/world/r15_a0_native_io.hpp':'9b23e4f1cd4e62e7639a8e1ed522d888a8f0d469b0b2a2c33b636085c2778754','native/world/i2_a0_journal.hpp':'e9cd3de8b31a171d008389188565883cac535d665e81b3a74b7a29b34c854aad'}
GROUPS=(('g1',2998.98,(1.,1.05),False),('g2',2998.02,(.55,.60),False),('g3',2997.20,(.40,.42),False),('ambiguous',2998.,(7.,8.),False),('far',3500.,(1.,1.05),False),('masked',2998.98,(1.,1.05),True))
def hx(x):return sha256(x).hexdigest()
def H(*a):return hx(b''.join(struct.pack('>I',len(x))+x for x in a)).encode()
def i(x):return struct.pack('>i',x)
def s16(x,k):return struct.unpack_from('>h',x,k)[0]
def jdump(x):return json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False)
def near(x,y,tol=1e-10):yes(math.isfinite(x) and abs(x-y)<=tol,'independent numeric mismatch')
def quant(x):return -1 if x>3000 else math.floor(x+.5)
def decode(raw):return struct.unpack('>iiii',raw)
def configuration(d,m,s,masked):
    return dict(actor_id='Learner',asset_id='A0',body_id='Slider',sensor_id='Ruler',x_m=0.,v_m_s=0.,mass_kg=m,beacon_x_m=s*d/1000.,occluded_ticks=[4] if masked else [])
def read_all(path,c):
    with closing(readonly(path)) as db:
        yes(db.execute('pragma integrity_check').fetchall()==[('ok',)] and db.execute('pragma page_count').fetchone()[0]<=64 and db.execute('pragma page_size').fetchone()[0]<=4096,'closed SQLite or size bound')
        meta=db.execute("SELECT v FROM meta WHERE k='initial'").fetchone()[0]
        events=db.execute('SELECT * FROM events ORDER BY revision').fetchall()
        tr=db.execute('SELECT * FROM l04_training ORDER BY tick').fetchall();pr=db.execute('SELECT * FROM l04_predictions ORDER BY method').fetchall()
    yes(json.loads(meta)==c and path.stat().st_size<=262144,'authoritative root or page size')
    old=b'';previous=None;force_work=[]
    for t,row in enumerate(events):
        rev,par,tick,key,payload,state,force,spent,wi,wo,world,chain,priv=row
        yes((rev,par,tick)==(t+1,t,t),'wrong immutable clock parent')
        x,v,m=struct.unpack('>ddd',state);near(m,c['mass_kg'],1e-12);p=json.loads(payload)
        if t==0:
            yes(key==b'_GenesisRoot' and p['initial']==c and p['op']=='init' and force==spent==0 and wi==wo==b'','root operation');near(x,0.);near(v,0.)
            wantpriv=H(b'A0.private.empty.1')
        else:
            px,pv,_=struct.unpack('>ddd',previous[5]);near(x,px+.5*pv+.125*(force/1000.)/m,1e-12);near(v,pv+.5*(force/1000.)/m,1e-12)
            yes(p['op']=='step' and p['parent']==t and p['request_id'].encode()==key and spent==previous[7]+abs(force),'wrong command or effort')
            for k in ('actor_id','asset_id','body_id','sensor_id'):yes(p[k]==c[k],'wrong body/role')
            if p['mode']=='policy':
                yes(t in (2,4) and p['principal']=='actor' and struct.unpack('>i',bytes.fromhex(wo.decode()))[0]==force,'not true actor policy action')
            elif p['mode']=='control':yes(p['principal']=='test' and p['force_mN']==force and wi==wo==b'','wrong fixed held-out action')
            else:yes(p['mode']=='coast' and p['principal']=='clock' and force==0 and wi==wo==b'','wrong coast')
            wantpriv=H(b'A0.private.1',previous[12],wi,wo) if wi else previous[12]
            work=force/1000.*(x-px);fx=.5*m*(v*v-pv*pv);near(work,fx,1e-12)
            force_work.append(dict(tick=t-1,force_mN=force,impulse_Ns=force*.0005,signed_work_J=work))
        yes(priv==wantpriv and world==H(b'A0.world.1',meta,i(tick),state,i(spent),priv) and chain==H(b'A0.event.1',old,i(rev),i(par),key,payload,i(force),wi,wo,world),'native immutable digest/physical envelope')
        old=chain;previous=row
    return events,tr,pr,force_work
def sample(events,c,t):
    x=struct.unpack('>ddd',events[t][5])[0];r=abs(c['beacon_x_m']-x)
    mm=-1 if t in c['occluded_ticks'] or r>3. else math.floor(1000*r+.5)
    return struct.pack('>iiii',t,t+1,mm,0)
def support(q,u,censor=False):
    obs=[(0.,0.,32000.)];d=(0.,1.,(40.+u)/8.)
    for z,c in zip(q,d):
        if z>=0:obs.append((c,max(0.,z-.5),min(3000.,z+.5)))
        elif censor:obs.append((c,3000.,math.inf))
    limits=[]
    for lo,hi in [(-4.,-.125),(.125,4.)]:
        valid=True
        for x,l,_ in obs:
            for y,_,r in obs:
                k=x-y;t=r-l
                if math.isinf(t):continue
                if k>0:hi=min(hi,t/k)
                elif k<0:lo=max(lo,t/k)
                elif t<0:valid=False
        limits.append((lo,hi) if valid and lo<=hi else None)
    return limits
def cap_bounds(raw):
    yes(len(raw)==34 and raw[33]==1 and raw[32]<=3,'frozen gain version/membership')
    bounds=struct.unpack('>dddd',raw[:32]);return [tuple(bounds[2*k:2*k+2]) if raw[32]&(1<<k) else None for k in range(2)]
def same_bounds(a,b):
    for x,y in zip(a,b):
        yes((x is None)==(y is None),'independent support membership')
        if x is not None:
            for u,v in zip(x,y):near(u,v,1e-9)
def contains(z,h):return any(a is not None and a[0]-1e-9<=h<=a[1]+1e-9 for a in z)
def policy(q0,q2,arm):return -400 if arm=='N' or (arm=='A' and q0>=0 and q2>=0 and q2>q0) else 400
def train_check(path,c,arm,r):
    events,rows,preds,work=read_all(path,c);yes(len(events)==6 and len(rows)==3 and preds==[] and len(r['proposals'])==3,'wrong actual training horizon')
    qs=[];old=None;valid=0;changed=0;previous=None;u=0
    for index,(p,row) in enumerate(zip(r['proposals'],rows)):
        tt,chain,raw,cmd,cap,fr,tag=row;tick=2*index+1;legal=sample(events,c,tick-1);mm=decode(legal)[2];qs.append(mm)
        yes(tt==tick and chain==events[tick][11] and raw==legal and p['raw']==legal.hex() and p['parent']==chain.decode() and p['receipt']==tag.decode(),'private record did not arise from legal current parent')
        if index==1:u=policy(qs[0],qs[1],arm)
        expected_force=8 if index==0 else u if index==1 else 0
        if index<2:
            yes(cmd==i(expected_force) and fr==b'' and events[tick+1][6]==expected_force and events[tick+1][8]==raw.hex().encode() and events[tick+1][9]==cmd.hex().encode(),'sealed actor proposal not used by real world')
            intent=json.loads(events[tick+1][4])['i2_intent'];yes(intent==dict(parent_chain=chain.decode(),source_wire=raw.hex(),proposal=cmd.hex(),snapshot_sha=hx(cap)),'parent/i2 intent mismatch')
            actor_reply=cmd+cap
        else:
            yes(cmd==b'' and fr==cap[:34] and fr.hex()==r['frozen'],'frozen parameter mismatch');actor_reply=fr+cap
        yes(len(cap)==48 and p['actor_wire_reply']==actor_reply.hex() and p['force_mN']==expected_force and tag==H(b'L04.train.1',i(tick),chain,raw,cmd,cap,fr),'snapshot not actual bounded actor response')
        expected=support(qs,u);same_bounds(cap_bounds(cap[:34]),expected)
        yes(cap[34]==index+1 and cap[37]==ord(arm) and cap[46:]==b'\0\0','wrong private phase/method')
        for k in range(3):yes(s16(cap,38+2*k)==(qs[k] if k<len(qs) else -1),'wrong bounded private memory')
        yes(s16(cap,44)==u,'wrong private accepted force')
        if index>0 and mm>=0:valid+=1;changed+=int(cap[:34]!=old[:34])
        if index>0 and mm<0:yes(cap[:34]==old[:34],'unknown became a new gain constraint')
        yes(cap[35]==valid and cap[36]==changed,'update/state counts incorrect')
        old=cap;previous=tag
    yes([e[6] for e in events[1:]]==[0,8,0,u,0] and abs(sum(abs(x['impulse_Ns']) for x in work)-.204)<1e-12,'actual equal training excitation/time')
    h=(1 if c['beacon_x_m']>0 else -1)/c['mass_kg'];b=cap_bounds(old[:34]);yes(contains(b,h),'true gain excluded in training')
    return dict(method=arm,early_mm=qs[:2],last_mm=qs[-1],private_pre_hex=[p['raw'] for p in r['proposals'][:2]],private_all_hex=[p['raw'] for p in r['proposals']],
        selected_mN=u,final_gain=old[:34].hex(),gain_intervals=b,gain_width=max(x[1] for x in b if x)-min(x[0] for x in b if x),legal_update_count=valid,changed_count=changed,
        actual_steps=len(work),actual_abs_impulse_Ns=sum(abs(x['impulse_Ns']) for x in work),positive_work_J=sum(max(0,x['signed_work_J']) for x in work),
        negative_work_J=sum(min(0,x['signed_work_J']) for x in work),origin=previous.decode(),actor_wire_bytes=234,physical_hash=hx(path.read_bytes()))
def expected_prediction(g,ra,rb):
    b=cap_bounds(g);flag=g[32];a=decode(ra)[2];z=decode(rb)[2];yes(a==z==1600,'new legal initial observation')
    if not flag:return 0,[(0.,0.,0.)]*3
    lo=min(p[0] for p in b if p);hi=max(p[1] for p in b if p);mid=(lo+hi)/2;point=flag in (1,2)
    return flag,[(max(0.,a-1-200*hi),min(3000.,a+1-200*lo),math.floor(a-200*mid+.5) if point else 0.),
                 (max(0.,z-1+200*lo),min(3000.,z+1+200*hi),math.floor(z+200*mid+.5) if point else 0.),
                 (-400*hi,-400*lo,-400*mid if point else 0.)]
def check_test(paths,configs,r,trained):
    a,b=paths;ca,cb=configs;e1,t1,p1,w1=read_all(a,ca);e2,t2,p2,w2=read_all(b,cb)
    yes(len(e1)==len(e2)==4 and t1==t2==[] and len(p1)==len(p2)==3 and [e[6] for e in e1[1:]]==[0,1600,0] and [e[6] for e in e2[1:]]==[0,-1600,0] and r['external_barrier']==[3,3,2,2],'missing true both-parent six forecast barrier')
    ra,rb=sample(e1,ca,0),sample(e2,cb,0);frames=ra+rb;source=H(b'L04.test-pair.1',e1[1][11],e2[1][11],ra,rb);yes(r['pair_source'].encode()==source,'wrong two-physical-parent source')
    mms=[decode(sample(ev,c,2))[2] for ev,c in zip((e1,e2),configs)];yes(mms==[decode(bytes.fromhex(r[k]['receipt']['wire_hex']))[2] for k in ('plus_result','minus_result')],'heldout result not actual new legal read')
    changes=[]
    for ev,c in ((e1,ca),(e2,cb)):
        x0=struct.unpack('>ddd',ev[0][5])[0];x2=struct.unpack('>ddd',ev[2][5])[0];changes.append(1000*(abs(c['beacon_x_m']-x2)-abs(c['beacon_x_m']-x0)))
    true=changes[0]-changes[1];h=(1 if ca['beacon_x_m']>0 else -1)/ca['mass_kg'];near(true,-400*h,1e-9)
    out={}
    for j,method in enumerate('APN'):
        q=r['actors'][j];prior=trained[method];g=bytes.fromhex(prior['final_gain']);reply=bytes.fromhex(q['output'])
        yes(q['method']==method and q['origin']==prior['origin'] and bytes.fromhex(q['input'])==g+frames and len(reply)==73,'wrong post-restart frozen input')
        expected,triples=expected_prediction(g,ra,rb);yes(reply[0]==expected,'prediction support/unknown')
        got=[struct.unpack_from('>ddd',reply,1+k*24) for k in range(3)]
        for x,y in zip(got,triples):
            for u,v in zip(x,y):near(u,v,1e-8)
        for ev,p,motor in ((e1,p1,1600),(e2,p2,-1600)):
            row=next(x for x in p if x[0]==method.encode());tag=H(b'L04.prediction.1',method.encode(),ev[1][11],i(motor),source,prior['origin'].encode(),g,frames,reply)
            yes(row==(method.encode(),ev[1][11],motor,source,frames,prior['origin'].encode(),g,reply,tag),'forecast not in both pre-effect ledgers')
        yes(expected!=0 and all(l-1e-8<=v<=h1+1e-8 for (l,h1,_),v in zip(got,mms+[true])),'actual heldout value outside predicted support')
        point=expected in (1,2);err=abs(got[2][2]-true) if point else None
        out[method]=dict(covered=True,actual_legal_mm=mms,actual_signed_effect_mm=true,prediction_intervals=[list(v[:2]) for v in got],
            signed_effect_width_mm=got[2][1]-got[2][0],point_prediction_mm=got[2][2] if point else None,point_error_mm=err,
            point_error_with_penalty_mm=err if point else 1600.,point_unknown=not point,legal_point_abs_error_mm=[abs(got[k][2]-mms[k]) for k in (0,1)] if point else None,
            frozen_input_bytes=len(g+frames),output_bytes=len(reply),two_paths_sha=[hx(a.read_bytes()),hx(b.read_bytes())])
    return out,dict(absolute_impulse_Ns=sum(abs(v['impulse_Ns']) for v in w1+w2),positive_work_J=sum(max(0,v['signed_work_J']) for v in w1+w2))
def possible(y):
    if y>3000+1e-8:return [-1]
    if abs(y-3000)<=1e-8:return [-1,3000]
    q=math.floor(y+.5);return [q-1,q] if abs(y-(q-.5))<=1e-8 else [q]
def oracle():
    per=[];all_counts=[0]*7
    for label,d,ms,_ in GROUPS[:3]:
        widths=[];with_censor=[];split=[]
        for u in range(-2000,2001):
            w=wc=n=0
            for s in (1,-1):
                v=[possible(d-s*(40+u)/(8*m)) for m in ms];n+=int(any(a!=b for a in v[0] for b in v[1]))
                for m,t in zip(ms,v):
                    q0=quant(d);q2=quant(d-s/m)
                    widths_for=[support([q0,q2,k],u) for k in t];censored=[support([q0,q2,k],u,True) for k in t]
                    def width(z):return max(x[1] for x in z if x)-min(x[0] for x in z if x)
                    w+=min(width(x) for x in widths_for if any(v is not None for v in x));wc+=min(width(x) for x in censored if any(v is not None for v in x))
            widths.append(w/4);with_censor.append(wc/4);split.append(n)
        per.append(dict(group=label,min_avg_width=min(widths),u=widths.index(min(widths))-2000,known_unmasked_censor_min_width=min(with_censor),censor_u=with_censor.index(min(with_censor))-2000,max_binary_split=max(split),_split=split))
    for j in range(4001):all_counts[sum(a['_split'][j] for a in per)]+=1
    for a in per:del a['_split']
    return dict(groups=per,global_one_fixed_grid_counts=all_counts,maximum_global_binary_split=max(j for j,n in enumerate(all_counts) if n),
        maximum_q0_only_binary_split=sum(a['max_binary_split'] for a in per),scope='pure formula, conservative half-boundary alternatives; optimistic hidden-root oracle chooses width minima, not point-MAE baseline')
def run(binary,out):
    yes(len(os.sched_getaffinity(0))==1 and resource.getrlimit(resource.RLIMIT_AS)==(536870912,536870912) and resource.getrlimit(resource.RLIMIT_FSIZE)==(1048576,1048576),'locked resource budget')
    yes(all(hx((ROOT/p).read_bytes())==v for p,v in PINS.items()),'changed old A0 world source');out.mkdir(mode=0o700,exist_ok=False)
    ids=set();cases=[];manifest={};seq=0
    def call(stage,target,q):
        nonlocal seq
        p=subprocess.run([str(binary/'world'),stage,str(target),str(binary/'actor')],input=jdump(q).encode(),capture_output=True,timeout=12)
        record=jdump([q,p.returncode,p.stdout.decode(),p.stderr.decode()])+'\n';dest=out/f'ipc-{seq:03d}.json';seq+=1
        if len(record.encode())>131072:
            with (out/'overflow-private.txt').open('x') as f:f.write(record)
            raise ValueError('custody record exceeds preallocated file bound')
        dest.write_text(record);yes(p.returncode==0,'native world failed: '+p.stderr.decode());r=json.loads(p.stdout)
        fresh=[r['writer_pid']]+([r['actor_pid']] if stage=='train' else [x['pid'] for x in r['actors']])
        yes(len(set(fresh))==len(fresh) and not(ids&set(fresh)) and min(fresh)>0,'nonfresh actor/writer');ids.update(fresh);return r
    for label,d,ms,masked in GROUPS:
        for s in (1,-1):
            for m in ms:
                name=f'root-{len(cases):02d}';c=configuration(d,m,s,masked);trained={}
                for arm in 'APN':
                    p=out/(name+'-'+arm+'.sqlite');r=call('train',p,dict(config=c,method=arm));t=train_check(p,c,arm,r);trained[arm]=t;manifest[p.name]=t['physical_hash']
                tc=configuration(1600.,m,s,False);stem=out/(name+'-test');paths=[Path(str(stem)+f'-{side}.sqlite') for side in ('plus','minus')]
                caps=[dict(method=a,gain=trained[a]['final_gain'],origin=trained[a]['origin']) for a in 'APN']
                result=call('test',stem,dict(plus_config=tc,minus_config=tc,caps=caps));test,cost=check_test(paths,[tc,tc],result,trained)
                for p in paths:manifest[p.name]=hx(p.read_bytes())
                cases.append(dict(group=label,root=name,true_mass_kg=m,true_side=s,true_train_d_mm=d,trained=trained,test=test,shared_test_physics_cost=cost))
    yes(len(cases)==24 and len(manifest)==120 and len(ids)==240 and seq==96,'original full denominator or process count')
    # Partially observed world pairs cannot be distinguished by actor state; verify every complete same-wire equivalence class.
    same={};pre={};forwards={}
    for c in cases:
        for a,t in c['trained'].items():
            k=(a,*t['private_pre_hex']);u=t['selected_mN'];yes(pre.setdefault(k,u)==u,'same full prehistory chooses different training force')
            k=(a,u,*t['private_all_hex']);gain=t['final_gain'];yes(same.setdefault(k,gain)==gain,'same lawful complete training history changed gain')
            if c['group']=='far':yes(t['legal_update_count']==0 and t['gain_width']==8.,'far unknown learned a hidden cause')
            if c['group']=='masked':yes(t['legal_update_count']==1 and t['last_mm']==-1,'masked sample became update')
    main=[c for c in cases if c['group'] in ('g1','g2','g3')];by={}
    analytic=oracle()
    for g in analytic['groups']:
        rows=[c for c in main if c['group']==g['group']]
        arms={}
        for a in 'APN':
            width=sum(c['trained'][a]['gain_width'] for c in rows)/4
            error=sum(c['test'][a]['point_error_with_penalty_mm'] for c in rows)/4
            pairs=sum(len({c['trained'][a]['last_mm'] for c in rows if c['true_side']==s})==2 for s in (1,-1))
            arms[a]=dict(mean_width=width,mean_effect_MAE_mm=error,binary_pair_separation=pairs,answered=sum(not c['test'][a]['point_unknown'] for c in rows))
        yes(arms['A']['answered']==4 and arms['A']['binary_pair_separation']==2 and arms['P']['binary_pair_separation']==arms['N']['binary_pair_separation']==1,'primary nominal binary information gate')
        yes(arms['A']['mean_width']<min(g['min_avg_width'],g['known_unmasked_censor_min_width']) and arms['A']['mean_effect_MAE_mm']<=min(arms['P']['mean_effect_MAE_mm'],arms['N']['mean_effect_MAE_mm']),'strong fixed width or paid baseline gate')
        yes(all(c['trained']['A']['gain_width']<=2/45+1e-9 for c in rows),'adaptive continuous support width gate')
        by[g['group']]=arms
    primary={a:sum(c['test'][a]['point_error_with_penalty_mm'] for c in main)/12 for a in 'APN'}
    yes(primary['A']+10<=min(primary['P'],primary['N']),'preregistered point MAE benefit against equal effort fixed')
    yes(analytic['maximum_global_binary_split']==3 and analytic['maximum_q0_only_binary_split']==5,'paper full-grid comparison drift')
    all_groups={}
    for label,_,_,_ in GROUPS:
        rows=[c for c in cases if c['group']==label];all_groups[label]={a:dict(unknown=sum(c['test'][a]['point_unknown'] for c in rows),
            mean_effect_MAE_with_unknown_penalty=sum(c['test'][a]['point_error_with_penalty_mm'] for c in rows)/4,
            mean_gain_width=sum(c['trained'][a]['gain_width'] for c in rows)/4,valid_updates=sum(c['trained'][a]['legal_update_count'] for c in rows)) for a in 'APN'}
    return dict(schema='I1-L04.1',status='ACCEPT_ACTIVE_DATA_ACQUISITION_LIMITED_A0_ONLY',frozen_sources=PINS,cases=cases,main_group_metrics=by,all_group_metrics=all_groups,primary_point_MAE_mm=primary,
        paper_oracle=analytic,closed_database_hashes=manifest,accounting=dict(training_worlds=72,heldout_worlds=48,steps_training=360,steps_heldout=144,paired_forecasts=72,true_branch_forecasts=144,
         actual_native_pids=240,actor_processes_training=72,actor_processes_prediction=72,actor_training_bytes=72*234,actor_frozen_prediction_bytes=72*139,
         method_argv_bytes_training=72,training_local_delivery_opportunities=216,training_numeric_update_opportunities=144,test_physical_legal_observations=96,
         conservative_scratch_mib=49),scope='One known A0 fixed model family with natural bounded sensing and known zero initial motion; data-selection advantage versus equal-cost fixed sign, strong same-information solver matches, no novel learning/control or milestone.')
if __name__=='__main__':print(jdump(run(*(Path(v).resolve() for v in sys.argv[1:]))))
