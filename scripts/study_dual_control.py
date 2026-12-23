"""Independent L05 physical/custody audit and full original registered integer-menu robust reference."""
import os,sys,json,math,struct,subprocess,resource
from pathlib import Path
from contextlib import closing
from collections import defaultdict
from .study_active_gain import (ROOT,PINS,hx,H,i,jdump,near,read_all as read_l04,cap_bounds,sample)
from .study_genesis_bridge import readonly
from .study_genesis_gain import yes

REPORT=ROOT/'docs/I1_L04_RESULTS.json'
REPORT_SHA='96df4a61bd75d94cbde3d6408c4fec8d809cda1a0690695c41a45822e4e581b5'
SOURCE=ROOT/'runs/private-world-receipts/l04/main-custody'
GROUPS=(('g1','root-01','root-03',.48,1553),('g2','root-05','root-07',.44,1517),('g3','root-09','root-11',.48,1488))
def load_sources():
    yes(hx(REPORT.read_bytes())==REPORT_SHA,'actual L04 formal report changed');pub=json.loads(REPORT.read_bytes());sources={}
    for _,pos,neg,_,_ in GROUPS:
        for name in (pos,neg):
            c=next(r for r in pub['cases'] if r['root']==name);t=c['trained']['A'];p=SOURCE/(name+'-A.sqlite');dbsha=hx(p.read_bytes());yes(dbsha==t['physical_hash'],'wrong prior original SQLite')
            with closing(readonly(p)) as d:config=json.loads(d.execute("SELECT v FROM meta WHERE k='initial'").fetchone()[0])
            e,tr,pr,_=read_l04(p,config);row=tr[-1];tick,parent,raw,cmd,cap,frozen,digest=row
            yes(tick==5 and parent==e[-1][11] and raw==sample(e,config,4) and cmd==b'' and len(cap)==48 and frozen==cap[:34] and frozen.hex()==t['final_gain'] and digest.decode()==t['origin'] and digest==H(b'L04.train.1',i(5),parent,raw,cmd,cap,frozen),'not actual signed frozen gain source')
            bounds=cap_bounds(frozen);side=c['true_side'];m=config['mass_kg'];yes(m==c['true_mass_kg'] and (side==1)==(config['beacon_x_m']>0) and frozen[32]==(2 if side==1 else 1),'different previously trained body')
            lo,hi=bounds[1] if side==1 else (-bounds[0][1],-bounds[0][0]);yes(lo-1e-9<=1/m<=hi+1e-9,'true sealed source outside supports')
            sources[name]=dict(name=name,sha=dbsha,origin=digest.decode(),signed=frozen.hex(),lo=lo,hi=hi,m=m,side=side)
    return sources
def transformed(src,method):
    if method=='S':return bytes.fromhex(src['signed'])
    return struct.pack('>ddddBB',-src['hi'],-src['lo'],src['lo'],src['hi'],3,1)
def signed_ints(state,offset,n):return struct.unpack_from('>'+'h'*n,state,offset)
def roundaway(x):return math.floor(x+.5) if x>=0 else math.ceil(x-.5)
def sign(x):return (x>0)-(x<0)
def read_physics(path,c):
    with closing(readonly(path)) as db:
        yes(db.execute('pragma integrity_check').fetchall()==[('ok',)] and db.execute('pragma page_count').fetchone()[0]<=64 and db.execute('pragma page_size').fetchone()[0]<=4096,'physical database bound')
        meta=db.execute("SELECT v FROM meta WHERE k='initial'").fetchone()[0];events=db.execute('SELECT * FROM events ORDER BY revision').fetchall()
        origin=db.execute('SELECT * FROM l05_origin').fetchall();priv=db.execute('SELECT * FROM l05_private ORDER BY tick').fetchall()
    yes(json.loads(meta)==c and len(events)==8 and len(origin)==1 and len(priv)==4 and path.stat().st_size<=262144,'world lifecycle or source config')
    previous=None;chain_prev=b'';works=[]
    for t,row in enumerate(events):
        rev,pa,tick,key,payload,st,force,spent,wi,wo,world,chain,pv=row
        yes((rev,pa,tick)==(t+1,t,t),'wrong world append order');x,v,m=struct.unpack('>ddd',st);near(m,c['mass_kg'],1e-12);p=json.loads(payload)
        if t==0:
            yes(key==b'_GenesisRoot' and p['initial']==c and force==spent==0 and wi==wo==b'','wrong original root');near(x,0.);near(v,0.);want=H(b'A0.private.empty.1')
        else:
            px,vel,_=struct.unpack('>ddd',previous[5]);near(x,px+.5*vel+.125*(force/1000.)/m,1e-12);near(v,vel+.5*(force/1000.)/m,1e-12)
            yes(p['op']=='step' and p['parent']==t and p['request_id'].encode()==key and spent==previous[7]+abs(force),'wrong committed operation')
            for k in ('actor_id','asset_id','body_id','sensor_id'):yes(p[k]==c[k],'wrong world/body actor')
            if force:
                yes(t in (2,4,6) and p['mode']=='policy' and p['principal']=='actor' and struct.unpack('>i',bytes.fromhex(wo.decode()))[0]==force,'not true previously proposed effect')
            else:yes(p['mode']=='coast' and p['principal']=='clock' and wi==wo==b'','zero private decision did not remain clock coast')
            want=H(b'A0.private.1',previous[12],wi,wo) if wi else previous[12]
            w=(force/1000.)*(x-px);near(w,.5*m*(v*v-vel*vel),1e-12);works.append(dict(tick=t-1,force_mN=force,signed_work_J=w,abs_impulse_Ns=abs(force)/2000.))
        yes(pv==want and world==H(b'A0.world.1',meta,i(tick),st,i(spent),pv) and chain==H(b'A0.event.1',chain_prev,i(rev),i(pa),key,payload,i(force),wi,wo,world),'changed original A0 causal digest')
        previous=row;chain_prev=chain
    return events,origin[0],priv,works
def reference(g,goal,mode,qs,u):
    mask=g[32];bounds=cap_bounds(g);lo,hi=bounds[1] if bounds[1] else (-bounds[0][1],-bounds[0][0])
    q0=qs[0];delta=q0-goal;mid=(lo+hi)/2;known=1 if mask==2 else 2 if mask==1 else 0;need=int(abs(delta)+.5>4 and not known)
    kind=0;out=[]
    if mode=='E':p=9;kind=3
    elif abs(delta)+.5<=4:p=0
    elif mode in 'OS':p=math.ceil((delta-3.5)/lo)*(-1 if mode=='S' and known==2 else 1);kind=2
    elif mode=='N':p=0
    else:p=9 if mode=='F' else math.floor(8/lo)+1;kind=1
    out.append(p)
    def orient(old,coef,q):
        if coef==0 or q<0 or q==q0:return old
        observed=1 if -sign(coef)*sign(q-q0)>0 else 2
        return observed if old==0 else old if old==observed else 3
    if len(qs)>=2:
        known=orient(known,p,qs[1])
        if mode=='E':b=-2*p
        elif abs(delta)+.5<=4 or mode in 'OS':b=0
        elif known in (1,2):b=roundaway(2*((1 if known==1 else -1)*delta/mid-p))
        else:b=math.ceil(2*((delta-3.5)/lo-p))
        out.append(b)
    if len(qs)>=3:known=orient(known,5*p+out[1],qs[2]);out.append(-p-out[1])
    if len(qs)>=4:known=orient(known,9*p+5*out[1]+out[2],qs[3])
    return out,known,need,kind
def inspect(path,src,req,r):
    method=req['method'];g=transformed(src,method);goal=req['goal'];side=req['side'];d=req['distance_mm'];c=r['config']
    yes(c['mass_kg']==src['m'] and c['beacon_x_m']==side*d/1000. and c['x_m']==c['v_m_s']==0 and c['occluded_ticks']==([2] if method=='M' else []),'wrong authorized physical root')
    events,origin,priv,works=read_physics(path,c);old=bytes.fromhex(src['signed']);reg=H(b'L05.inherit.1',src['name'].encode(),src['sha'].encode(),src['origin'].encode(),old,g,method.encode())
    yes(origin==(1,src['name'].encode(),src['sha'].encode(),src['origin'].encode(),old,g,method.encode(),reg) and r['transferred']==g.hex() and r['source_binding']==reg.decode(),'wrong actual inherited data transfer')
    qs=[];forces=[];statuses=[];wires=[]
    for k,(row,native) in enumerate(zip(priv,r['private'])):
        tick,chain,raw,inp,cmd,state,reply,receipt=row;now=2*k+1;want=sample(events,c,now-1);mm=struct.unpack('>iiii',want)[2];qs.append(mm);wires.append(want.hex())
        payload=(g+struct.pack('>h',goal)+want) if k==0 else want
        yes(tick==now and raw==want and chain==events[now][11] and inp==payload and native['actor_input']==inp.hex() and native['actor_reply']==reply.hex() and native['receipt']==receipt.decode() and receipt==H(b'L05.private.1',reg,i(now),chain,raw,inp,cmd,state,reply),'unsealed or wrong source of actual actor state')
        out,orientation,need,kind=reference(g,goal,method,qs,forces)
        yes(len(state)==64 and state[:34]==g and signed_ints(state,34,1)==(goal,) and tuple(qs+[-1]*(4-len(qs)))==signed_ints(state,36,4),'state changed unauthorized gain/goal/measurements')
        yes(state[50:55]==bytes((k+1,ord(method),orientation,need,kind)) and state[55:]==b'\0'*9,'wrong information/guess state or hidden bytes')
        yes(tuple(out+[0]*(3-len(out)))==signed_ints(state,44,3),'previous own forces not preserved')
        if k<3:
            f=out[-1];yes(cmd==i(f) and reply==cmd+state and events[now+1][6]==f,'actual body did not execute its own proposed force')
            if f:
                p=json.loads(events[now+1][4]);intent=dict(parent_chain=chain.decode(),wire=raw.hex(),command=cmd.hex(),snapshot_sha=hx(state))
                yes(p['i2_intent']==intent and events[now+1][8]==raw.hex().encode() and events[now+1][9]==cmd.hex().encode(),'preaccepted typed action source mismatch')
            forces.append(f)
        else:
            ans=mm-goal if mm>=0 else 32767;yes(cmd==struct.pack('>h',ans) and reply==cmd+state,'not actual received terminal goal error')
        statuses.append(orientation)
    yes(len(qs)==4 and sum(forces)==0 and [e[6] for e in events[1:]]==[0,forces[0],0,forces[1],0,forces[2],0] and all(abs(z)<=128 for z in forces),'wrong exact velocity-brake timing or authorized force')
    x,v,m=struct.unpack('>ddd',events[6][5]);x7,v7,_=struct.unpack('>ddd',events[7][5]);near(x7,x,1e-12);near(v7,v,1e-12)
    terminal=abs(c['beacon_x_m']-x)*1000.;err=abs(terminal-goal);imp=sum(z['abs_impulse_Ns'] for z in works);yes(imp<=.125+1e-12 and abs(v)<1e-12,'actual budget or terminal speed');true_side=1 if side==1 else 2
    yes(all(r in (0,true_side) for r in statuses),'actor confused observable direction with a true known side')
    maxdeparture=0.
    for e in events:
        xx,vv,_=struct.unpack('>ddd',e[5]);yes(abs(c['beacon_x_m'])>abs(xx),'unexpected signal crossing');maxdeparture=max(maxdeparture,abs(c['beacon_x_m']-xx)*1000.-abs(c['beacon_x_m'])*1000.)
    return dict(method=method,source=src['name'],source_sha=src['sha'],source_origin=src['origin'],cap=g.hex(),true_m=m,true_side=side,true_distance0_mm=d,goal_mm=goal,legal_mm=qs,wires=wires,
        actor_initial_hex=priv[0][3].hex(),actual_forces_mN=forces,direction_status=statuses,initial_information_need=priv[0][5][53],first_action_kind=priv[0][5][54],
        physical_prefix_t2=[z[5].hex() for z in events[:3]],terminal_true_mm=terminal,terminal_v_m_s=v,terminal_error_mm=err,terminal_hit=err<=4 and abs(v)<1e-12,
        max_distance_increase_mm=maxdeparture,abs_impulse_Ns=imp,positive_work_J=sum(max(0,z['signed_work_J']) for z in works),negative_work_J=sum(min(0,z['signed_work_J']) for z in works),sha=hx(path.read_bytes()))
def vertices(lo,hi,p,q,side):
    l,u=(lo,hi) if side==1 else (-hi,-lo)
    lines=[(1.,0.,1599.5),(1.,0.,1600.5),(0.,1.,l),(0.,1.,u),(1.,-p/8.,q-.5),(1.,-p/8.,q+.5)];out=[]
    for j,(a,b,c) in enumerate(lines):
        for f,g,h in lines[j+1:]:
            det=a*g-f*b
            if abs(det)<1e-14:continue
            d=(c*g-h*b)/det;v=(a*h-f*c)/det
            if 1599.5-1e-9<=d<=1600.5+1e-9 and l-1e-10<=v<=u+1e-10 and q-.5-1e-9<=d-v*p/8.<=q+.5+1e-9:out.append((d,v))
    return out
def optimal_second(lo,hi,p,q,goal):
    vs=vertices(lo,hi,p,q,1)+vertices(lo,hi,p,q,-1)
    if not vs:return 'empty',None
    lb=-math.inf;ub=math.inf
    for d,h in vs:
        a,b=(d-goal-4)/h,(d-goal+4)/h
        lb=max(lb,min(a,b));ub=min(ub,max(a,b))
    low=max(-128,-128-p,math.ceil(2*(lb-p)-1e-9));high=min(128,128-p,math.floor(2*(ub-p)+1e-9))
    if low>high:return 'infeasible',None
    cand=[low,high,max(low,min(high,0)),max(low,min(high,-p))]
    def score(u):return (abs(p)+abs(u)+abs(p+u),max(abs(d-h*(p+u/2)-goal) for d,h in vs),u)
    u=min(cand,key=score);cost,err,_=score(u)
    yes(err<=4+1e-8,'invalid oracle vertex solution');return 'feasible',(u,cost/2000.)
def oracle(src,goal,e):
    lo,hi=src['lo'],src['hi'];best=math.inf;first=[];geometric=0;budget=0;fixed={};low_probe=[]
    for p in range(-128,129):
        worst=0.;valid=True;has=False
        for q in range(math.floor(1599.5-abs(p)*hi/8+.5)-1,math.ceil(1600.5+abs(p)*hi/8+.5)+2):
            status,result=optimal_second(lo,hi,p,q,goal)
            if status=='empty':continue
            has=True
            if status!='feasible':valid=False;break
            worst=max(worst,result[1])
        if has and valid:
            geometric+=1
            if worst<=.125+1e-12:
                budget+=1
                if worst<best-1e-12:best=worst;first=[p]
                elif abs(worst-best)<=1e-12:first.append(p)
    for s in (1,-1):
        for d in (1600-e,1600+e):
            q=math.floor(d-s*9/(8*src['m'])+.5);status,u=optimal_second(lo,hi,9,q,goal);yes(status=='feasible','F9 robust oracle unexpectedly infeasible')
            fixed[f'{s}/{d}']=u[1]
            # A separate weaker nominal pilot counterexample, not a performed world or an optimum.
            q5=math.floor(d-s*5/(8*src['m'])+.5);guess=1 if q5<=1600 else -1;v2=roundaway(2*(guess*(1600-goal)/((lo+hi)/2)-5));v3=-5-v2
            err=abs(d-s*(5+v2/2)/src['m']-goal)
            low_probe.append(dict(hypothetical_side=s,initial_distance_mm=d,q2=q5,selected_mN=[5,v2,v3],abs_impulse_Ns=(5+abs(v2)+abs(v3))/2000.,terminal_error_mm=err,hit=err<=4))
    return dict(optimal_first_grid_mN=first,worst_abs_impulse_Ns=best,geometric_feasible_first_count=geometric,budget_feasible_first_count=budget,fixed9_oracle_total_on_paper_roots=sum(fixed.values()),fixed5_paper_only=low_probe)
def run(bin,out):
    yes(len(os.sched_getaffinity(0))==1 and resource.getrlimit(resource.RLIMIT_AS)==(536870912,536870912) and resource.getrlimit(resource.RLIMIT_FSIZE)==(1048576,1048576),'locked computation/storage budget')
    yes(all(hx((ROOT/p).read_bytes())==sha for p,sha in PINS.items()),'modified prior A0 physics source');srcs=load_sources();out.mkdir(mode=0o700,exist_ok=False);ids=set();cases=[];dbhash={};seq=0
    def call(stage,path,q):
        nonlocal seq
        p=subprocess.run([str(bin/'world'),stage,str(path),str(bin/'actor'),str(SOURCE),str(REPORT)],input=jdump(q).encode(),capture_output=True,timeout=12)
        a=jdump([q,p.returncode,p.stdout.decode(),p.stderr.decode()])+'\n';dest=out/f'ipc-{seq:03d}.json';seq+=1
        if len(a.encode())>131072:
            (out/'overflow-private.txt').write_text(a);raise ValueError('custody too large')
        dest.write_text(a);yes(p.returncode==0,'native endpoint failed: '+p.stderr.decode());r=json.loads(p.stdout)
        fresh=[r['writer_pid']]+([r['actor_pid']] if stage=='run' else []);yes(not(ids&set(fresh)) and len(set(fresh))==len(fresh) and min(fresh)>0,'wrong actual process identity');ids.update(fresh);return r
    wrong=out/'must-not-create.sqlite';r=call('reject',wrong,dict(source='root-01',offered_sha='0'*64));yes(r['rejected_before_root'] and not wrong.exists(),'wrong source created DB')
    for group,positive,negative,e,g in GROUPS:
        for s in (1,-1):
            for phase in (-1,1):
                d=1600+phase*e
                for category,methods,goal in (('primary','AFMNO',g),('already','AE',1600),('known','S',g)):
                    for method in methods:
                        who=negative if category=='known' and s<0 else positive;src=srcs[who];name=f'{group}-{s:+d}-{phase:+d}-{category}-{method}';path=out/(name+'.sqlite')
                        q=dict(source=who,offered_sha=src['sha'],method=method,side=s,goal=goal,distance_mm=d)
                        z=inspect(path,src,q,call('run',path,q));z.update(group=group,category=category,phase=phase,name=name);cases.append(z);dbhash[path.name]=z['sha']
    yes(len(cases)==96 and seq==97 and len(ids)==193 and len(dbhash)==96,'matrix/PID count mismatch')
    def find(g,s,p,cat,a):return next(c for c in cases if(c['group'],c['true_side'],c['phase'],c['category'],c['method'])==(g,s,p,cat,a))
    same={}
    for c in cases:
        for k in range(3):
            key=(c['method'],c['actor_initial_hex'],tuple(c['wires'][:k+1]),tuple(c['actual_forces_mN'][:k]));value=c['actual_forces_mN'][k]
            yes(same.setdefault(key,value)==value,'complete same early history changed proposal')
    for g,_,_,_,_ in GROUPS:
        for s in (1,-1):
            for p in (-1,1):
                a=find(g,s,p,'primary','A');m=find(g,s,p,'primary','M')
                yes(a['cap']==m['cap'] and a['actual_forces_mN'][0]==m['actual_forces_mN'][0] and a['physical_prefix_t2']==m['physical_prefix_t2'] and m['legal_mm'][1]==-1 and m['direction_status'][1]==0,'masked arm altered first action or prehistory')
                yes(find(g,s,p,'primary','N')['direction_status'][1]==0,'zero first action learned direction')
                z=find(g,s,p,'already','A');e=find(g,s,p,'already','E')
                yes(z['abs_impulse_Ns']==0 and e['abs_impulse_Ns']>0 and abs(z['terminal_true_mm']-e['terminal_true_mm'])<1e-9,'unnecessary exploratory cost did not dominate')
                yes(find(g,s,p,'known','S')['initial_information_need']==0 and find(g,s,p,'known','S')['direction_status'][0]==(1 if s==1 else 2),'known prior was not respected')
    summaries={}
    for cat,methods in (('primary','AFMNO'),('already','AE'),('known','S')):
        summaries[cat]={}
        for a in methods:
            rr=[c for c in cases if c['category']==cat and c['method']==a];hit=sum(c['terminal_hit'] for c in rr);expect=6 if cat=='primary' and a in 'MNO' else 12
            yes(hit==expect,'registered success or equal-history hard gate')
            summaries[cat][a]=dict(hits=hit,denominator=len(rr),initial_information_need_count=sum(c['initial_information_need'] for c in rr),
                first_action_kind_counts={str(k):sum(c['first_action_kind']==k for c in rr) for k in range(4)},total_abs_impulse_Ns=sum(c['abs_impulse_Ns'] for c in rr),positive_work_J=sum(c['positive_work_J'] for c in rr),
                negative_work_J=sum(c['negative_work_J'] for c in rr),worst_error_mm=max(c['terminal_error_mm'] for c in rr),mean_error_mm=sum(c['terminal_error_mm'] for c in rr)/len(rr),
                max_abs_v_m_s=max(abs(c['terminal_v_m_s']) for c in rr),max_abs_impulse_Ns=max(c['abs_impulse_Ns'] for c in rr))
    yes(summaries['known']['S']['total_abs_impulse_Ns']<summaries['primary']['A']['total_abs_impulse_Ns'],'known signed direct cost gate')
    references={g:oracle(srcs[pos],target,e) for g,pos,_,e,target in GROUPS}
    for g,p,cost in (('g1',9,.112),('g2',5,.107),('g3',4,.100)):
        yes(references[g]['optimal_first_grid_mN']==[-p,p] and abs(references[g]['worst_abs_impulse_Ns']-cost)<1e-9,'full original 257-grid robust optimum changed')
    yes(all(hx((ROOT/p).read_bytes())==sha for p,sha in PINS.items()) and load_sources()==srcs,'changed old L04 original evidence or physics')
    low=[r for x in references.values() for r in x['fixed5_paper_only']];yes(sum(r['hit'] for r in low)==11 and abs(sum(r['abs_impulse_Ns'] for r in low)-1.183)<1e-9,'fixed5 paper counterexample drift')
    return dict(schema='I1-L05.1',status='ACCEPT_BOUNDED_GOAL_CONDITIONED_DUAL_CONTROL_ONLY',original_receipt=REPORT_SHA,sources=srcs,frozen_A0_sources=PINS,
       cases=cases,summary=summaries,reference_oracle=references,closed_db_hashes=dbhash,wrong_source_no_world=True,
       first_action_kind_legend={'0':'zero force/coast','1':'information-directed probe','2':'direct goal action or fixed open-loop guess','3':'unnecessary forced probe control'},accounting=dict(normal_worlds=96,actual_writer_pids=97,actual_actor_pids=96,actual_physics_steps=672,local_delivery_opportunities=384,private_wire_bytes=35520,mode_argv_bytes=96,
       conservative_scratch_mib=45),scope='Known fixed A0 physics with genuine prior gain, local direction unknown after declared remount, explicit taught numeric distance and terminal speed. No learnt controller/motive; same-source A/M identifies the information difference, signed S is a different valid prior.')
if __name__=='__main__':print(jdump(run(*(Path(v).resolve() for v in sys.argv[1:]))))
