"""C01 paired synthetic environment; a sleeping native policy never receives position."""
from collections import Counter, defaultdict
from contextlib import ExitStack
from dataclasses import dataclass
import json
from pathlib import Path
from random import Random
import subprocess
import sys
from scripts.study_source_attribution import stats
from scripts.study_withdrawal import reader

ROOTS=range(73001,73065)
ARMS=('timer8','timer6','event','alarm','hybrid','always','never')
ACTIVE=ARMS[:5]
MODES=('ordinary','flood')
FAMILIES=('fast','slow','shadow','commit1','commit2')
MONITOR={'event','alarm','hybrid'}


@dataclass(frozen=True)
class Trace:
    due:tuple
    physical:tuple
    low:tuple
    high:tuple
    windows:tuple


def trace(seed,mode):
    if mode not in MODES: raise ValueError('environment')
    g=Random(30500000+seed)
    family=['fast','slow','shadow','quiet'];g.shuffle(family)
    levels=[8]*96; gain=[1]*96; windows={}
    for block,f in enumerate(family):
        origin=24*block; start=origin+g.randrange(2,11)
        prog={'fast':[28]*2,'shadow':[28]*3,
              'slow':[8+2*min(i+1,9) for i in range(10)],'quiet':[]}[f]
        levels[start:start+len(prog)]=prog
        if f=='shadow': gain[origin:origin+24]=[0]*24
        passed=[t for t in range(origin,origin+24) if levels[t]>=24]
        if f!='quiet':
            if not passed or passed!=list(range(passed[0],passed[-1]+1)):
                raise ValueError('threshold interval')
            windows[f]=(passed[0],passed[-1])
    if [windows[k][1]-windows[k][0]+1 for k in FAMILIES[:3]]!=[2,3,3]:
        raise ValueError('stimulus lengths (slow threshold 24,26,26)')
    due=(g.randrange(8,43),g.randrange(51,89))
    for k,d in enumerate(due,1):windows[f'commit{k}']=(d,d+1)
    h=Random(30510000+seed)
    lamp=[8 if h.random()<.05 else 0 for _ in levels]
    noise=[h.randrange(-1,2) for _ in levels]; lowdrop=[h.random()<.08 for _ in levels]
    highdrop=[h.random()<.08 for _ in levels]
    prev=8; adc=[]; high=[]
    for t,p in enumerate(levels):
        lux=gain[t]*p+lamp[t]+(16 if mode=='flood' and t<32 and t%2==0 else 0)
        signed=max(-15,min(15,lux-prev+noise[t])); prev=lux
        adc.append(255 if lowdrop[t] else signed+16)
        high.append(255 if highdrop[t] else p)
    return Trace(due,tuple(levels),tuple(adc),tuple(high),tuple(windows[f] for f in FAMILIES))


def run(proc,arm,tr):
    def send(bs):proc.stdin.write(bytes(bs));proc.stdin.flush()
    def one():
        v=proc.stdout.read(1)
        if len(v)!=1: raise ValueError('short native reply')
        return v[0]
    send(tr.due); snapshots=[]
    for t in range(96):
        send((0,tr.low[t]) if arm in MONITOR else (0,))
        wake=one()
        if wake not in (0,1):raise ValueError('wake decision')
        flags=0
        if wake:
            send((tr.high[t],));flags=one()
            if flags>15:raise ValueError('action')
        snapshots.append((wake,flags))
    return tuple(snapshots)


def audit(arm,tr,log):
    """Reconstruct the public policy from prior paid observations and legal clock only."""
    woken=[];served=set(); counters=Counter(clock=96,monitor=96*(arm in MONITOR))
    detection=[]; promises={}; false_out=0
    for t,(wake,flags) in enumerate(log):
        pending=[d for d in tr.due if d not in served]
        reserve=sum(t<d for d in pending)
        signal=arm in MONITOR and tr.low[t]!=255 and tr.low[t]-16>=6
        if arm=='never': expected=False
        elif arm=='always':expected=True
        elif arm=='event':expected=signal and len(woken)<16
        else:
            normal={'timer8':t%8==0,'timer6':t%6==0,
                    'alarm':signal and (not woken or t-woken[-1]>=3),
                    'hybrid':t%16==0 or signal}[arm]
            expected=len(woken)<16 and ((t in pending) or (normal and len(woken)+reserve<16))
        if bool(wake)!=expected:raise ValueError('clock reference')
        if not wake:
            if flags:raise ValueError('action during sleep')
            continue
        woken.append(t);counters['wake']+=1;counters['high']+=1
        missing=tr.high[t]==255
        wanted=8 if missing else int(tr.high[t]>=24)
        for j,d in enumerate(tr.due):
            if d<=t<=d+1 and d not in served:
                wanted|=2<<j;served.add(d);promises[j]=t
        if wanted!=flags:raise ValueError('illegal action or duplicate commitment')
        if flags&1:
            detection.append(t)
            false_out+=tr.physical[t]<24
        counters['high_unknown']+=missing
        counters['false_wake']+=tr.physical[t]<24 and not any(lo<=t<=hi for lo,hi in tr.windows[3:])
        counters['out_actions']+=(flags&7).bit_count()
    if arm in ACTIVE and len(woken)>16:raise ValueError('budget')
    hits=[];delays=[];penalty=[];repeat=0
    for i,(lo,hi) in enumerate(tr.windows):
        at=([d for d in detection if lo<=d<=hi] if i<3 else
            ([promises[i-3]] if i-3 in promises else []))
        if at and not lo<=at[0]<=hi:raise ValueError('window')
        hits.append(int(bool(at)))
        delays.append(at[0]-lo if at else None)
        penalty.append(at[0]-lo if at else hi-lo+2)
        if i<3:repeat+=max(0,len(at)-1)
    counters['repeated_event_actions']=repeat
    counters['unsupported_positive_actions']=false_out
    counters['no_physical_event_ticks']=sum(x<24 for x in tr.physical)
    if false_out: raise ValueError('false physical action')
    counters['total_cost']=counters['clock']+counters['monitor']+12*counters['wake']+4*counters['high']+counters['out_actions']
    return hits,delays,penalty,counters


def study(binary):
    size=int(subprocess.check_output([str(binary),'--size']))
    if size>16:raise ValueError('memory')
    totals=defaultdict(Counter);outcomes=Counter();du=defaultdict(list)
    roots=[]; matched=0
    with ExitStack() as s:
        processes={a:s.enter_context(reader(binary,a)) for a in ARMS}
        for seed in ROOTS:
            base=trace(seed,'ordinary')
            for m in MODES:
                tr=trace(seed,m)
                if (tr.due,tr.physical,tr.high,tr.windows)!=(base.due,base.physical,base.high,base.windows):
                    raise ValueError('different external trajectories')
                utility={}; row=[seed,m]
                for a in ARMS:
                    log=run(processes[a],a,tr);hits,lat,pen,c=audit(a,tr,log)
                    totals[m,a].update(c); matched+=1
                    utility[a]=sum(hits)-(c['total_cost']-96)/96
                    row.extend((sum(hits),c['total_cost']))
                    for f,h,d,p in zip(FAMILIES,hits,lat,pen,strict=True):
                        outcomes[m,a,f,'hit']+=h;outcomes[m,a,f,'miss']+=1-h
                        outcomes[m,a,f,'latency_sum_of_hits']+=d or 0
                        outcomes[m,a,f,'penalized_latency_sum']+=p
                for a in ACTIVE:
                    if a!='hybrid':du[m,a].append(utility['hybrid']-utility[a])
                roots.append(row)
    effects={m:{a:stats(du[m,a]) for a in ACTIVE if a!='hybrid'} for m in MODES}
    coverage={m:{f:outcomes[m,'hybrid',f,'hit']/len(ROOTS) for f in FAMILIES} for m in MODES}
    gate=(all(v['mean']>=.1 and v['mean']>2*v['SE_root'] for a in effects.values() for v in a.values())
          and all(min(c[f] for f in FAMILIES[:3])>=.5 and min(c[f] for f in FAMILIES[3:])>=.95
                  for c in coverage.values()))
    keys=('hit','miss','latency_sum_of_hits','penalized_latency_sum')
    return {'root_range':[ROOTS.start,ROOTS.stop-1],'paired_root_count':len(ROOTS),
            'private_bytes':size,'clock_audit_equal_arm_episodes':matched,'engineering_gate':True,
            'hybrid_adoption_gate':gate,'hybrid_coverage':coverage,'hybrid_utility_minus':effects,
            'per_mode':{m:{a:{'sum_operations':dict(totals[m,a]),'per_family':{
                f:{k:outcomes[m,a,f,k] for k in keys} for f in FAMILIES}}
                for a in ARMS} for m in MODES},
            'per_root_columns':['root','mode',*[v for a in ARMS for v in (a+':hits',a+':cost')]],
            'per_root_hits_and_cost':roots}


if __name__=='__main__':
    print(json.dumps(study(Path(sys.argv[1]).resolve(strict=True)),sort_keys=True,separators=(',',':'),allow_nan=False))
