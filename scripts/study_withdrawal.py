"""M06 offline authority withdrawals, legal replay, and root-paired measurements."""
from collections import Counter, defaultdict
from contextlib import contextmanager, ExitStack
from dataclasses import dataclass
import json
from pathlib import Path
from random import Random
from statistics import mean
import subprocess
import sys

from scripts.study_source_attribution import make_root, positions, labels, stats

ROOTS=range(72001,72129)
ARMS=('exact','reset','global','frozen','latest')
BARRIERS=(0,1,4,12)
KINDS=('stable','rule','sensor')


@dataclass(frozen=True)
class Tape:
    train:bytes
    paid:tuple
    held:bytes
    order:tuple


def tape(r,seed,kind):
    rng=Random(28000000+seed)
    xs=rng.sample(list(r.train[::2]),12)
    paid=tuple((x, int(positions(r,kind,i%4,x)[7]==9) ^ (rng.random()<.2))
               for i,x in enumerate(xs))
    choice=Random(67000000+seed)
    first=[s+4*choice.randrange(3) for s in range(4)]
    choice.shuffle(first)
    later=[i for i in range(12) if i not in first]; choice.shuffle(later)
    return Tape(r.train,paid,r.held,tuple(first+later))


def fit_old(train):
    """Independent full Python replay of the frozen 7 singles + 21 products."""
    terms=[(i,) for i in range(7)]+[(i,j) for i in range(7) for j in range(i+1,7)]
    def f(t,w):
        v=(1 if w>>t[0]&1 else -1)
        return v if len(t)==1 else v*(1 if w>>t[1]&1 else -1)
    votes=[sum(f(t,w)*(2*y-1) for w,y in zip(train[::2],train[1::2],strict=True))
           for t in terms]
    m=max(map(abs,votes)); winners=[i for i,v in enumerate(votes) if abs(v)==m]
    if len(winners)!=1 or 5*m<2*len(train[::2]) or len(train[::2])<24:
        return (0,)*128
    k=winners[0]
    return tuple(f(terms[k],w)*(1 if votes[k]>0 else -1) for w in range(128))


def replay(t,old,arm):
    """Query only surviving evidence afresh. No compact online ledger or native states."""
    history=[]; withdrawn=set(); reset_sites=set(); prior=[]; barriers={}; notices=[]
    def forecast(s,w):
        valid=[v for i,(site,v) in enumerate(history) if i not in withdrawn
               and (site==s or arm=='global') and not (arm=='reset' and site in reset_sites)]
        if arm=='frozen': return old[w]
        if arm=='latest':
            nz=[v for v in valid if v]; flip=bool(nz and nz[-1]<0)
        else: flip=2*sum(valid)+3<0
        return -old[w] if flip else old[w]
    for i,(w,bit) in enumerate(t.paid):
        prior.append(forecast(i%4,w))
        history.append((i%4,old[w]*(2*bit-1)))
    def save(n):
        barriers[n]=tuple(forecast(i%4,x) for i,x in enumerate(t.held))
    def retract(j):
        if j not in range(len(history)): notices.append(0)
        elif j in withdrawn: notices.append(2)
        else:
            notices.append(1); withdrawn.add(j); reset_sites.add(j%4)
    save(0)
    for n,j in enumerate(t.order,1):
        retract(j)
        if n in BARRIERS: save(n)
        if n==1: retract(j); retract(255)
    return tuple(prior),barriers,tuple(notices)


@contextmanager
def reader(binary,arm):
    with subprocess.Popen([str(binary),arm],stdin=subprocess.PIPE,stdout=subprocess.PIPE) as p:
        try: yield p
        finally:
            p.stdin.close()
            if p.wait(timeout=3): raise RuntimeError('native reader failed')


def run(p,t):
    def send(b): p.stdin.write(b); p.stdin.flush()
    def get(n):
        b=p.stdout.read(n)
        if len(b)!=n: raise ValueError('native short response')
        return b
    prior=[]; barrier={}; notices=[]
    send(t.train)
    for w,y in t.paid:
        send(bytes([w])); prior.append(get(1)[0]-1); send(bytes([y]))
    def save(n):
        send(t.held); barrier[n]=tuple(v-1 for v in get(32))
    def retract(j):
        send(bytes([j])); notices.append(get(1)[0])
    save(0)
    for n,j in enumerate(t.order,1):
        retract(j)
        if n in BARRIERS: save(n)
        if n==1: retract(j); retract(255)
    if any(x not in (-1,0,1) for x in (*prior, *(v for b in barrier.values() for v in b))):
        raise ValueError('native forecast')
    return tuple(prior),barrier,tuple(notices)


def study(binary):
    sizes=list(map(int,subprocess.check_output([str(binary),'--sizes']).split()))
    if sizes!=[29,33]: raise ValueError('memory budget')
    counts=Counter(); spread=Counter(); flips=Counter(); gains=defaultdict(list)
    old_after=Counter(); roots=[]; legal=equal=closed=0
    with ExitStack() as stack:
        ps={a:stack.enter_context(reader(binary,a)) for a in ARMS}
        for seed in ROOTS:
            r=make_root(seed); old=fit_old(r.train); results={}; tapes={}
            original=tuple(old[w] for w in r.held); old_y=labels(r,'stable')
            accur=Counter()
            for k in KINDS:
                t=tape(r,seed,k); tapes[k]=t; y=labels(r,k)
                results[k]={}
                for arm in ARMS:
                    result=run(ps[arm],t); result_ref=replay(t,old,arm)
                    if result!=result_ref: raise ValueError('legal replay differed')
                    legal+=1; results[k][arm]=result
                    _,b,status=result
                    if status!=(1,2,0)+(1,)*11: raise ValueError('notice custody')
                    if b[12]!=original: raise ValueError('retention after full withdrawal')
                    closed+=1
                    if k=='sensor': continue  # full copy of rule, not another sample
                    for n in BARRIERS:
                        for i,(v,gold) in enumerate(zip(b[n],y,strict=True)):
                            s=i%4
                            g='stable' if k=='stable' else ('affected' if s==r.site else 'other')
                            counts[n,arm,g,v*gold]+=1
                            if original[i] and v==-original[i]: flips[n,arm,g]+=1
                            if n==4: accur[arm]+=v==gold
                            if n==12: old_after[arm,k,v*old_y[i]]+=1
                    this=t.order[0]%4
                    for i,(before,after) in enumerate(zip(b[0],b[1],strict=True)):
                        if i%4==this: continue
                        spread[arm,'opportunities']+=1
                        spread[arm,'changed']+=before!=after
                        spread[arm,'previously_correct_now_wrong']+=before==y[i] and after==-y[i]
                        spread[arm,'previously_wrong_now_correct']+=before==-y[i] and after==y[i]
                        if arm=='exact' and before!=after: raise ValueError('cross-site drift')
            if tapes['rule']!=tapes['sensor'] or results['rule']!=results['sensor']:
                raise ValueError('same history produced different action')
            equal+=1
            roots.append([seed,*[accur[a] for a in ARMS]])
            for a in ARMS[1:]: gains[a].append((accur['exact']-accur[a])/64)
    def triple(n,a,g): return [counts[n,a,g,i] for i in (1,-1,0)]
    def acc(a,g):
        row=triple(4,a,g); return row[0]/sum(row)
    effect={a:stats(gains[a]) for a in ARMS[1:]}
    losses={g:acc('frozen',g)-acc('exact',g) for g in ('stable','other')}
    affected=sum(triple(4,'exact','affected')); stable=sum(triple(4,'exact','stable'))
    miss=1-flips[4,'exact','affected']/affected; false=flips[4,'exact','stable']/stable
    gate=all(z['mean']>=.02 and z['mean']-2*z['SE_root']>0 for z in effect.values()) and max(losses.values())<=.05
    return {'root_range':[ROOTS.start,ROOTS.stop-1],'root_count':len(ROOTS),
            'resource_per_arm':{'persistent_bytes_frozen_then_ledger':sizes,'numbered_receipts':12,
              'withdraw_valid':12,'withdraw_duplicate':1,'withdraw_invalid':1,'unlabelled_held_operations':128,
              'wire_input_bytes':358,'wire_output_bytes':154},
            'legal_replay_equal_native_arm_episodes':legal,'B12_exact_old_skill_arm_episodes':closed,
            'equal_rule_sensor_whole_tapes_and_all_arms':equal,'engineering_gate':True,
            'B4_accuracy_minus_deployable_baseline':effect,'B4_loss_vs_frozen':losses,
            'B4_diagnostic_practical_gate':gate,'B4_shift_miss_including_unknown':miss,
            'B4_stable_false_flip':false,'M04_historical_shift_and_stable_safety_bars_met':miss<=.2 and false<=.05,
            'B0_to_B1_other_sites':{a:{g:spread[a,g] for g in ('opportunities','changed',
               'previously_correct_now_wrong','previously_wrong_now_correct')} for a in ARMS},
            'B12_reassessed_in_original_world':{a:{k:[old_after[a,k,v] for v in (1,-1,0)]
                        for k in ('stable','rule')} for a in ARMS},
            'current_world_correct_wrong_unknown':{n:{a:{g:triple(n,a,g) for g in ('stable','affected','other')}
                    for a in ARMS} for n in BARRIERS},
            'B4_root_correct_out_of_64_columns':['root',*ARMS],'B4_root_correct_out_of_64':roots}


if __name__=='__main__':
    print(json.dumps(study(Path(sys.argv[1]).resolve(strict=True)),sort_keys=True,
                     separators=(',',':'),allow_nan=False))
