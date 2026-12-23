"""L02. A world has one physical writer and separate causally paced research predictors."""
from collections import defaultdict
from contextlib import closing
from hashlib import sha256
from math import exp, log
from pathlib import Path
import json
import random
import resource
import struct
import subprocess
import sys
import zlib
from .study_online_forecast import physics, near, doubles, ir, SEEDS
from .study_genesis_gain import newconf, yes
from .study_genesis_bridge import readonly

NAMES=('protected_share','protected_recent','half','frozen_A','single1','singlefast','two_speed','nlms','law','reset','cold')
SINGLES=('single1','singlefast','nlms','law','reset','cold')
DOUBLE=('protected_recent','half','two_speed')
SOURCE_SHA='866f9a575bcf415dfa354e503464547f6b46f3e895e720e10f9830f8216cb25e'
def source():
    data=(Path(__file__).resolve().parents[1]/'docs/I1_L01_RESULTS.json').read_bytes()
    yes(sha256(data).hexdigest()==SOURCE_SHA,'wrong L01 source, do not select another')
    return {r['seed']:{k:r['arms'][k]['final_w'] for k in ('nl','rls','law')} for r in json.loads(data)['episodes'] if r['case']=='train'}
def specs(w):
    return [dict(name=n,kind=i,learn=i!=3,w=[1.,0.,0.,0.] if i==10 else w['nl' if i==7 else 'law' if i==8 else 'rls']) for i,n in enumerate(NAMES)]
def order(seed):
    rr=random.Random(seed+70123);o=[]
    for j in range(5):
        a=rr.choice((-80,-60,-40,40,60,80));o.extend([a,-2*a,a])
    return o
def schedules():
    yield 'A',None,None,None
    for b in (2,4):
        for f in (-.5,-1.):
            yield 'AB',b,None,f
            for r in (9,11):yield 'ABA',b,r,f
def contact(m,typ,b,r,coef):
    return [round((coef if typ!='A' and k>=b and (typ=='AB' or k<r) else .5)*u) for k,u in enumerate([0]+m)]
def matrix(cap,pos):
    z=doubles(cap,pos,10);p=[[0.]*4 for _ in range(4)];h=0
    for j in range(4):
        for k in range(j,4):p[j][k]=p[k][j]=z[h];h+=1
    return p
def fresh():return [[4.*(i==j) for j in range(4)] for i in range(4)]
def update(w,P,x,err,lam,dim,nl):
    if nl: gain=[.55*v/(.05+sum(q*q for q in x)) for v in x]
    else:
        px=[sum(P[i][j]*x[j] for j in range(dim)) for i in range(dim)]
        den=lam+sum(a*b for a,b in zip(x[:dim],px));gain=[v/den for v in px]
        for i in range(dim):
            for j in range(dim):P[i][j]=(P[i][j]-gain[i]*px[j])/lam
    for i in range(dim):w[i]+=gain[i]*err/160
def verify(old,new,me,learn,k,mm,f):
    av,bv=doubles(old,0,4),doubles(old,32,4);ap,bp=matrix(old,64),matrix(old,144)
    x=doubles(old,224,4);priorA,priorB,_,p,l1,l2=doubles(old,256,6)
    last,u1,u2=ir(old,304),ir(old,306),ir(old,308);dv=mm-last if mm>=0 and last>=0 else 0
    aa,bb=av.copy(),bv.copy();cnt=list(old[314:321])
    if not k:p=1. if me==3 else 0. if me>=4 and me!=6 else .5
    if mm>=0 and old[312]&1:
        cnt[4]+=1;ea,eb=mm-priorA,mm-priorB;l2,l1=l1,eb*eb-ea*ea
        if me==0:
            evidence=max(-6,min(6,l1/512));logit=max(-12,min(12,log(p/(1-p))+evidence))
            p=.08+.84/(1+exp(-logit))
        elif me in (1,6):p=1. if l1+l2>=0 else 0.
        if old[312]&2 and learn and me!=3:
            if me==9:
                cnt[5]=cnt[5]+1 if abs(eb)>24 else 0
                if cnt[5]>=2:
                    bv=[1.,0.,0.,0.];bp=fresh();cnt[5]=0;cnt[6]+=1
                    eb=mm-last-160*sum(v*y for v,y in zip(bv,x))
            if me==6:update(av,ap,x,ea,1,4,False);cnt[0]+=1
            update(bv,bp,x,eb,1 if me in (4,8) else .75,2 if me==8 else 4,me==7);cnt[1]+=1
    feat=[dv/160,u2/160,u1/160,f/160] if me!=8 else [(3*u1+f)/1280,(u2+3*u1)/1280,0,0]
    valid=mm>=0 and k<15; y=[]
    for w in (av,bv):y.append(mm+(dv if me==8 else 0)+160*sum(a*b for a,b in zip(w,feat)) if valid else 0.)
    yy=p*y[0]+(1-p)*y[1] if valid else 0.
    checks=[(av,doubles(new,0,4)),(bv,doubles(new,32,4)),(feat,doubles(new,224,4)),
            (y+[yy,p,l1,l2],doubles(new,256,6))]
    checks+=list(zip(ap,matrix(new,64)))+list(zip(bp,matrix(new,144)))
    yes(all(near(a,b) for A,B in checks for a,b in zip(A,B)) and new[313]==k+1 and
        new[312]==int(valid)+2*(valid and last>=0) and (ir(new,304),ir(new,306),ir(new,308))==(mm,f,u1),'independent two-bank predictions/update')
    # Exact binary changes are also checked independently, not just a version number.
    cnt[2]=old[316]+(old[:32]!=new[:32]);cnt[3]=old[317]+(old[32:64]!=new[32:64])
    yes(list(new[314:321])==cnt,'private update/label/reset counter')
    if not (mm>=0 and old[312]&2 and learn and me!=3):yes(new[:224]==old[:224],'weight/curvature changed without legal target')
    if me<=5 or me>=7:yes(new[:32]==old[:32] and new[64:144]==old[64:144],'protected/nonactive first bank drift')
def record(folder,bin,seed,design,w,ids,note,arc,mask=()):
    typ,b,r,coef=design;m=order(seed);c=newconf(1.2,1,0,());c['beacon_x_m']=1.6;bg=contact(m,typ,b,r,coef);ss=specs(w)
    req=dict(config=c,motor=m,contact=bg,masked=list(mask),arms=ss);db=folder/'current.sqlite'
    child=subprocess.run([str(bin/'world'),str(db),str(bin/'actor')],input=json.dumps(req).encode(),timeout=8,capture_output=True)
    yes(child.returncode==0,f'{design}: {child.returncode}, {child.stderr.decode()}')
    response=json.loads(child.stdout);pp=[response['writer']]+response['pids'];yes(len(pp)==len(set(pp))==12 and not(set(pp)&ids),'PID reuse');ids.update(pp)
    with closing(readonly(db)) as d:
        ev=list(d.execute('SELECT * FROM events ORDER BY revision'));rs=list(d.execute('SELECT * FROM e04_seals ORDER BY arm,rev'))
    labs,truth,si,priv,cr=physics(c,ev,m,bg);raw=[-1 if i in mask else j for i,j in enumerate(labs)]
    yes(len(rs)==17*11 and len(ev)==32 and response['barriers']==15 and response['raw_mm']==raw and not cr,'physical timeline/support')
    report={};frames={};nnum=0
    for i,a in enumerate(ss):
        records=rs[i*17:i*17+17];old=records[0][8];tag=records[0][10]
        yes(len(old)==352 and doubles(old,0,4)==doubles(old,32,4)==a['w'] and matrix(old,64)==matrix(old,144)==fresh()
            and ir(old,304)==-1 and list(old[312:321])==[0]*9,'initial private leakage')
        frames[a['name']]=[];pred=[];probs=[];ea=[];eb=[];cost=[];pred0=[];pred1=[]
        for k,row in enumerate(records[1:]):
            rev,slot,scope,phys,prev,wire,act,inp,new,wt,st=row
            yes(len(new)==352 and (rev,slot,phys,prev,act)==(2*k+2,i,ev[2*k+1][11],tag,m[k] if k<15 else 0) and
                struct.unpack('>iiii',wire)==(2*k,2*k+1,raw[k],0),'wrong source')
            payload=bytes((i,int(a['learn'])))+struct.pack('>h',act)+old+wire
            yes(sha256(payload).hexdigest().encode()==inp and sha256(new[:64]).hexdigest().encode()==wt,'wrong input/stamp')
            verify(old,new,i,a['learn'],k,raw[k],act);y0,y1,y,p=doubles(new,256,4);valid=bool(new[312]&1)
            tr=response['traces'][a['name']][k]
            yes((near(tr[0],y) if valid else tr[0] is None) and tr[1:]==[new[314]+new[315],new[316]+new[317],new[318],new[312]],'reply vs seal')
            if k<15:
                nnum+=valid;pred.append(round(y,7) if valid else None);probs.append(round(p,7));pred0.append(round(y0,7) if valid else None);pred1.append(round(y1,7) if valid else None)
                target=labs[k+1];cost.append(abs(y-target) if valid and target>=0 else 80.)
                ea.append(abs(y0-target) if valid and target>=0 else 80.);eb.append(abs(y1-target) if valid and target>=0 else 80.)
            frames[a['name']].append((inp,sha256(new).digest()));old=new;tag=st
        if i in (0,1,2,3):yes(doubles(old,0,4)==w['rls'],'trained old weights overwritten')
        report[a['name']]=dict(pred=pred,p_A=probs,old_or_slow=pred0,plastic=pred1,MAE=round(sum(cost)/15,7),
            regret_vs_better_fixed_component_sum_mm=round(sum(cost)-min(sum(ea),sum(eb)),7),
            updates=[old[314],old[315]],actually_changed=[old[316],old[317]],resets=old[320],
            next_legal_pairs=old[318])
    data=db.read_bytes();z=zlib.compress(data);which,offset=arc
    if offset+len(z)>900000:which+=1;offset=0
    yes(which<24 and len(z)<900000,'archive bound');dest=folder/f'worlds-{which:02}.zlibpack'
    with dest.open('ab') as h:yes(h.write(z)==len(z),'archive incomplete')
    with dest.open('rb') as h:h.seek(offset);yes(zlib.decompress(h.read(len(z)))==data,'lossless verify')
    note.write(json.dumps([seed,design,pp,which,offset,len(z),sha256(data).hexdigest()],separators=(',',':'))+'\n')
    arc[:]=[which,offset+len(z)];db.unlink()
    return dict(seed=seed,curriculum=typ,b=b,r=r,B=coef,motor_mN=m,contact_mN=bg,raw_mm=raw,target_mm=labs[1:],arms=report,
        SI_error_m=si,privileged_error_m=priv,numeric_forecasts=nnum),frames
def rank(rows):
    windows=defaultdict(list)
    for e in rows:
        typ,b,r=e['curriculum'],e['b'],e['r']
        def add(name,ks):windows[name].extend((e,k) for k in ks)
        add('all',range(15))
        if typ in ('A','AB'):add('stable' if typ=='A' else 'no_return',range(15))
        if typ=='AB':
            add('AB_B_late',range(b+2,15))
            for rr in (9,11):add('AB_pseudoreturn',range(rr+1,rr+4))
        if typ=='ABA':
            add('B_adapt',range(b+2,r));add('B_first_two',range(b,b+2));add('preempt',[r]);add('return',range(r+1,r+4));add('return_k'+str(r),range(r+1,r+4));add('return_after_three_only',[r+3])
    def summary(points):
        out={}
        for n in NAMES:
            err=[];ps=[];switches=0
            for ep,k in points:
                u=ep['arms'][n];y=u['pred'][k];err.append(abs(y-ep['target_mm'][k]) if y is not None else 80)
                prob=u['p_A'][k];ps.append(prob)
                if k and (prob>.5)!=(u['p_A'][k-1]>.5):switches+=1
            out[n]=dict(n=len(err),mae=round(sum(err)/len(err),7),pA_gt_half=sum(p>.5 for p in ps),
                pA_eq_half=sum(p==.5 for p in ps),pA_mean=round(sum(ps)/len(ps),7),crossed_pA_gt_half=switches)
        return out
    return {w:summary(data) for w,data in windows.items()}
def run(out,bin,parents,chosen=SEEDS,designs=None,formal=True):
    f,h=resource.getrlimit(resource.RLIMIT_FSIZE);yes(0<f<=h<=1048576,'hard per-file cap')
    out.mkdir(mode=0o700,exist_ok=False);rows=[];ids=set();twins=[];arc=[0,0]
    with (out/'private-index.jsonl').open('x') as note:
        for seed in chosen:
            ab={}
            for design in schedules() if designs is None else designs:
                t,b,r,coef=design;ep,frames=record(out,bin,seed,design,parents[seed],ids,note,arc);rows.append(ep)
                if t=='AB':ab[b,coef]=ep,frames
                if t=='ABA':
                    eq,fs=ab[b,coef]
                    yes(ep['raw_mm'][:r+1]==eq['raw_mm'][:r+1] and all(fs[n][:r+1]==frames[n][:r+1] for n in NAMES),'knows unannounced return')
                    y1,y0=ep['target_mm'][r],eq['target_mm'][r];yes(y0!=y1,'unannounced return did not change future outcome')
                    twins.append(dict(seed=seed,b=b,r=r,B=coef,at_return_next_ABA_mm=y1,at_return_next_AB_mm=y0,
                        first_unavoidable_pair_lower_bound_mm=abs(y1-y0)/2))
    score=rank(rows);per={str(s):rank([x for x in rows if x['seed']==s]) for s in chosen}
    gates={}
    if formal:
        def mae(tab,w,n):return tab[w][n]['mae']
        def lift(tab,w):return min(mae(tab,w,n) for n in SINGLES)-mae(tab,w,'protected_share')
        liftR=lift(score,'return');liftB=lift(score,'B_adapt')
        terms=dict(B_lift_vs_frozen_A_mm=mae(score,'B_adapt','frozen_A')-mae(score,'B_adapt','protected_share'),
            B_lift_vs_best_single_mm=liftB,return_lift_vs_best_single_mm=liftR,
            return_lift_by_source={k:lift(v,'return') for k,v in per.items()},
            return_lift_vs_best_simple_dual_mm=min(mae(score,'return',n) for n in DOUBLE)-mae(score,'return','protected_share'),
            stability_lift_vs_best_single={w:lift(score,w) for w in ('stable','no_return','all')})
        outcome=terms['B_lift_vs_frozen_A_mm']>=2 and liftB>=-3 and liftR>=2 and sum(v>0 for v in terms['return_lift_by_source'].values())>=2 and min(terms['stability_lift_vs_best_single'].values())>=-2
        gates={**terms,'joint_gate':outcome,'method_gate':outcome and terms['return_lift_vs_best_simple_dual_mm']>=2}
        yes(len(rows)==39 and len(twins)==24 and [score[n]['protected_share']['n'] for n in ('all','stable','no_return','B_adapt','preempt','return')]==[585,45,180,120,24,72],'registered full denominator')
    return dict(schema='I1_L02_UNLABELLED_RECALL_V1',source_checkpoint_file_sha=SOURCE_SHA,episodes=rows,summary=score,by_training_source=per,
        gates=gates,unannounced_return_twins=twins,unique_PIDs=len(ids),physical_worlds=len(rows),private_capsule_B=352,
        input_B=372,output_B=352,conservative_live_fixture_upper_MiB=29)
if __name__=='__main__':
    b,o=map(lambda p:Path(p).resolve(),sys.argv[1:]);report=run(o,b,source());s=json.dumps(report,separators=(',',':'),sort_keys=True,allow_nan=False)
    yes(len(s.encode())<=1048576,'report cap');print(s)
