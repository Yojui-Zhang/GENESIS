"""R01 independent world-by-world likelihood/success calculation, not a self-issued label."""
from collections import Counter,defaultdict
from contextlib import ExitStack
from dataclasses import dataclass
import json
from pathlib import Path
from random import Random
from statistics import mean
import subprocess
import sys
from scripts.study_source_attribution import make_root,positions,stats
from scripts.study_withdrawal import reader

ROOTS=range(74001,74129)
KINDS=('stable','rule','sensor')
ARMS=('reflect','direct','stakes','doubt','fixed','missing','repeat','none','optional')
PAID={'reflect','direct','stakes','doubt','fixed','missing'}


@dataclass(frozen=True)
class Tape:
    old:tuple
    paid:tuple
    erased:tuple
    stakes:tuple
    potential:tuple


def tape(r,seed,kind):
    old=tuple(positions(r,'stable',s,w)[7]==9 for s,w in enumerate(r.anchors))
    now=tuple(positions(r,kind,s,w)[7]==9 for s,w in enumerate(r.anchors))
    obs=Random(62100000+seed);cut=Random(62110000+seed);goal=Random(62120000+seed)
    future=Random(62130000+seed)
    samples=tuple(now[i%4] ^ (obs.random()<.2) for i in range(12))
    drop=[s+4*cut.randrange(3) for s in range(4)];cut.shuffle(drop)
    w=[1,1,2,4];goal.shuffle(w)
    nexts=tuple(now[s]^(future.random()<.2) for s in range(4))
    return Tape(old,samples,tuple(drop),tuple(w),nexts)


def posterior(t,ids):
    # Enumerate five finite-world priors times actual likelihoods on the surviving RAW tape.
    weights=[]
    for h in range(-1,4):
        a=4 if h<0 else 1
        for i in ids:
            s=i%4;expected=int(t.old[s])^(s==h)
            a*=4 if expected==t.paid[i] else 1
        weights.append(a)
    return tuple(weights)


def after(h,s,flip):
    return tuple(x*(4 if (j==s+1)==flip else 1) for j,x in enumerate(h))


def action(h):
    z=sum(h)
    return tuple(0 if 3*h[i]<z else 2 if 3*h[i]>2*z else 1 for i in range(1,5))


def value(h,w):
    actions=action(h)
    return sum(x*sum(k*(0 if a==1 else 1 if (a==2)==(j==i+1) else -2)
                     for j,k in enumerate(h)) for i,(x,a) in enumerate(zip(w,actions,strict=True)))


def options(h,w):
    scores=[];changes=[]
    before=action(h)
    for s in range(4):
        plus=after(h,s,False);minus=after(h,s,True)
        scores.append(value(plus,w)+value(minus,w))
        changes.append(sum(sum(x for x,a,b in zip(w,before,action(panel),strict=True) if a!=b)*sum(panel)
                           for panel in (plus,minus)))
    return scores,changes


def policy(h,w,arm,scores,changes):
    z=sum(h)
    if arm in ('none','repeat'):return 255
    v={'direct':scores,'optional':scores,'reflect':changes,'missing':changes,'stakes':w,
       'doubt':[b*(z-b) for b in h[1:]],'fixed':[1,0,0,0]}[arm]
    s=max(range(4),key=lambda j:(v[j],w[j],-j))
    if arm=='optional' and 4*(scores[s]-5*value(h,w))<=5*z:return 255
    return s


def parse(block):
    if len(block)!=14:raise ValueError('short panel')
    h=tuple(int.from_bytes(block[i:i+2],'little') for i in range(0,10,2))
    ans=tuple(block[10:14])
    if not sum(h) or ans!=action(h):raise ValueError('invalid belief or action')
    return h,ans


def run(proc,arm,t,echo=250):
    def send(b):proc.stdin.write(bytes(b));proc.stdin.flush()
    def read(n):
        b=proc.stdout.read(n)
        if len(b)!=n:raise ValueError('short native output')
        return b
    send([18 if v else 6 for v in t.old])
    earlier=[]
    for b in t.paid:
        earlier.append(read(1)[0]);send((int(b),))
    receipts=[]
    for i in t.erased:
        send((i,));receipts.append(read(1)[0])
    send(t.stakes)
    sealed=read(15);h,ans=parse(sealed[:14]);s=sealed[14]
    if s not in (*range(4),255):raise ValueError('invalid request')
    if arm=='repeat': feedback=echo # no new source, can say anything; no confidence update
    elif arm=='missing' or s==255:feedback=255
    else:feedback=18 if t.potential[s] else 6
    send((feedback,))
    h2,ans2=parse(read(14))
    return tuple(earlier),tuple(receipts),s,h,ans,h2,ans2


def compatible(a,b):
    return all(x*sum(b)==y*sum(a) for x,y in zip(a,b,strict=True))


def actual(c,w,changed):
    quality=tuple(0 if x==1 else (1 if (x==2)==(s==changed) else -1) for s,x in enumerate(c))
    u=sum(stake*(v if v>=0 else -2) for v,stake in zip(quality,w,strict=True))
    return quality,u


def study(binary):
    size=int(subprocess.check_output([str(binary),'--size']))
    if size>32:raise ValueError('capacity')
    tally=Counter();streams=Counter();total=defaultdict(float);root_nets=[];netgain=defaultdict(list)
    regret=[]; information=defaultdict(list); ref_equal=alias=nothing=0
    with ExitStack() as st:
        ps={a:st.enter_context(reader(binary,a)) for a in ARMS}
        for seed in ROOTS:
            root=make_root(seed);traces={};paired=defaultdict(list);ex=defaultdict(list)
            for k in KINDS:
                t=tape(root,seed,k);traces[k]=(t,{})
                h=posterior(t,[i for i in range(12) if i not in t.erased])
                sc,ch=options(h,t.stakes);v0=value(h,t.stakes)/sum(h)
                # Reconstruct own past decisions independently, before delivering that outcome.
                prev=[]
                for i in range(12):
                    hist=posterior(t,range(i));s=i%4
                    prev.append(int(t.old[s]) ^ (2*hist[s+1]>sum(hist)))
                for a in ARMS:
                    out=run(ps[a],a,t);traces[k][1][a]=out
                    earlier,receipts,s,hn,ca,h2,cb=out
                    expect=policy(h,t.stakes,a,sc,ch)
                    if (list(earlier)!=prev or receipts!=(1,)*4 or s!=expect or
                        not compatible(hn,h) or ca!=action(h)):
                        raise ValueError('source custody, frozen decisions, or selection diverged')
                    expected_h=after(h,s,t.potential[s]!=t.old[s]) if s!=255 and a!='missing' else h
                    if not compatible(h2,expected_h) or cb!=action(expected_h):
                        raise ValueError('illegal use of outcome')
                    ref_equal+=1
                    if a in ('missing','repeat','none') or (a=='optional' and s==255):
                        if (hn,ca)!=(h2,cb):raise ValueError('same evidence grew by thinking')
                        nothing+=1
                    if k=='sensor':continue
                    changed=-1 if k=='stable' else root.site
                    q0,u0=actual(ca,t.stakes,changed);q1,u1=actual(cb,t.stakes,changed)
                    cost=.25 if a in PAID or (a=='optional' and s!=255) else 0.
                    net=u1-cost; paired[a].append(net)
                    ev=(sc[s]/(5*sum(h))-v0) if s!=255 and a!='missing' else 0.
                    ex[a].append(ev)
                    total[a,'initial_payoff']+=u0;total[a,'net_final']+=net
                    total[a,'brier_pre']+=sum((hn[j+1]/sum(hn)-(j==changed))**2 for j in range(4))/4
                    total[a,'brier_post']+=sum((h2[j+1]/sum(h2)-(j==changed))**2 for j in range(4))/4
                    streams[a,'paid']+=bool(cost);streams[a,'received']+=(s!=255 and a!='missing')
                    streams[a,'choice_agrees_with_direct']+=s==policy(h,t.stakes,'direct',sc,ch)
                    for b,c in zip(q0,q1,strict=True):
                        tally[a,'initial',b]+=1;tally[a,'final',c]+=1;tally[a,b,c]+=1
            if traces['rule']!=traces['sensor']:raise ValueError('unexpected source attribution')
            alias+=1
            root_nets.append([seed,*(mean(paired[a]) for a in ARMS)])
            for a in ARMS:
                information[a].append(mean(ex[a]));netgain[a].append(mean(paired['reflect'])-mean(paired[a]))
            regret.append(mean(ex['direct'])-mean(ex['reflect']))
            if regret[-1]<-1e-9:raise ValueError('exceeded exact expected planner')
    n=2*len(ROOTS)
    gain={a:stats(v) for a,v in netgain.items()}
    opt=mean(information['direct']);kept=mean(information['reflect'])/opt if opt>0 else None
    practical=all(gain[a]['mean']>=.1 and gain[a]['mean']>2*gain[a]['SE_root']
                  for a in ('stakes','doubt','fixed','none'))
    summary={}
    for a in ARMS:
        summary[a]={k:total[a,k]/n for k in ('initial_payoff','net_final','brier_pre','brier_post')}
        summary[a].update({k:streams[a,k] for k in ('paid','received','choice_agrees_with_direct')})
        summary[a]['conditional_gross_information_value']=stats(information[a])
        summary[a]['before_correct_wrong_abstain']=[tally[a,'initial',i] for i in (1,-1,0)]
        summary[a]['final_correct_wrong_abstain']=[tally[a,'final',i] for i in (1,-1,0)]
        summary[a]['transitions_initial_to_final']={str(i):{str(j):tally[a,i,j]
                                           for j in (1,-1,0)} for i in (1,-1,0)}
    return {'root_count':len(ROOTS),'root_range':[ROOTS.start,ROOTS.stop-1],'native_private_bytes':size,
            'blinded_native_reference_equal_arm_episodes':ref_equal,'equal_shift_tapes_and_outputs':alias,
            'unchanged_no_new_source_arm_episodes':nothing,'engineering_gate':True,
            'retained_fraction_of_optimal_gross_information':kept,
            'registered_90_percent_gate':kept is not None and kept>=.9,'root_expected_regret':stats(regret),
            'registered_practical_gate':practical,'realized_reflect_minus':gain,'policies':summary,
            'per_root_net_columns':['root',*ARMS],'per_root_realized_net':root_nets}


if __name__=='__main__':
    print(json.dumps(study(Path(sys.argv[1]).resolve(strict=True)),sort_keys=True,separators=(',',':'),allow_nan=False))
