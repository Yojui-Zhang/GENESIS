"""D5 offline supervisor, reusing D4 short untouched; C++ owns every clock decision."""
import argparse
from collections import Counter, defaultdict
import csv
from hashlib import sha256
import json
import math
from pathlib import Path
import resource
import statistics
import tempfile
import time

from d3_eval import Actor, streams, sample
from d4_eval import coin, private_state, STATUS, timeline

MODES = ('timer', 'event', 'hybrid')
FIELDS = 'seed root case mirror policy ticks wakes service reason chosen replies received hard probability feedback updates idle duplicate blocked final_sha'.split()
READER_SHA = '4f7054525ddb721dc55e859a56ad88600ebb6764f50f8eef0bf50ca2ea6be0ad'


def run_one(binary, clock, cwd, k, stream, policy):
    a = Actor(binary, 'short', cwd)
    c = Actor(clock, policy, cwd)
    targets = stream.opportunities[2:]
    pending, used = {}, {}
    served = [-1] * 16
    reasons = ['N'] * 16
    chosen, replies, received, hard, probability = ['-']*16, ['-']*16, ['-']*16, ['?']*16, [.5]*16
    wakes = []
    feedback = updates = idle = duplicate = blocked = 0
    try:
        # Warmup exactly follows D4, independent of scheduler and scoring.
        warm = 0
        for tick, kind, i, x in timeline(stream):
            if tick >= 0: break
            if kind == 1:
                assert a.request('N') == 'OK 0'
            elif kind == 2:
                assert x.warm
                _, slot, gen, u, v, lease = x.opening('active')
                assert a.request(f'W {slot} {gen} {u} {v} {lease}') == 'OK 0'
                used[slot] = gen
            else:
                assert x.warm
                tag, slot, gen, val = x.receipt('active')
                assert tag == 'receipt' and a.request(f'R {slot} {gen} {val}') == 'OK 1'
                warm += 1
        assert warm == 2
        pulse = set(stream.alarms)
        for tick in range(stream.end+1):
            # ONLY a previously opened slot can get a receipt. The prior due
            # result may update the actor, never a target not yet predicted.
            for i in sorted(tuple(pending)):
                x = targets[i]
                if tick != x.due: continue
                tag, slot, gen, val = x.receipt('active')
                had = pending.pop(i)
                expected = int(val is not None and had)
                line = f'E {slot} {gen}' if tag == 'expire' else f'R {slot} {gen} {val}'
                assert a.request(line) == f'OK {expected}'
                feedback += 1; updates += expected
            decision = c.request(str(int(tick in pulse)))
            assert decision in ('W','N')
            if decision == 'N': continue
            wakes.append(tick)
            assert len(wakes) <= 16
            # Inspect the true opportunity window ONLY AFTER the wake.
            now = [(i,x) for i,x in enumerate(targets) if x.opened<=tick<=x.deadline]
            assert len(now)<=1
            if not now: idle += 1; continue
            i,x = now[0]
            if served[i]>=0: duplicate += 1; continue
            # The actual remaining lease is revealed only here; conservatively
            # use original reader's admissible 1/2. No retroactive answer.
            if tick>=x.due: reason='D'
            elif x.deadline==tick: reason='L'
            elif used.get(x.slot)==x.generation: reason='T'
            else: reason='S'
            if reason!='S':
                if reasons[i]=='N': reasons[i]=reason
                blocked += 1; continue
            assert x.deadline-tick in (1,2) and i not in pending and len(pending)<2
            _, slot, gen, _, _, _ = x.opening('active')
            qtag,qv = a.request(f'Q {slot} {gen} {x.deadline-tick} {coin(k,i)}').split()
            assert qtag=='Q' and qv in ('0','1')
            q=int(qv)
            # Store fee/attempt before acquiring the sole authorised response.
            chosen[i]=qv
            status,s2,g2,q2,bit = x.paid(q)
            assert (s2,g2,q2)==(slot,gen,q)
            replies[i]=STATUS[status]
            received[i]='-' if bit is None else str(bit)
            ptag,h,p=a.request(f'C {slot} {gen} {q} {replies[i]} {-1 if bit is None else bit}').split()
            assert ptag=='P'
            hard[i]='?' if h=='-1' else h
            probability[i]=float(p)
            assert hard[i]==('?' if bit is None else str(bit))
            served[i]=tick; reasons[i]='S'; pending[i]=bit is not None; used[slot]=gen
        assert not pending and feedback==sum(t>=0 for t in served)<=16
        assert len(wakes)==feedback+idle+duplicate+blocked and len(wakes)+feedback<=32
        state=sha256(bytes.fromhex(private_state(a))).hexdigest()
        a.close();c.close()
    except BaseException:
        a.abort();c.abort();raise
    return [*map(str,k),policy,str(stream.end+1),','.join(map(str,wakes)),','.join(map(str,served)),
            ''.join(reasons),''.join(chosen),''.join(replies),''.join(received),''.join(hard),
            ','.join(map(float.hex,probability)),str(feedback),str(updates),str(idle),str(duplicate),str(blocked),state]


def expected_schedule(stream, policy):
    # Offline mathematical check of C++ decision outputs; not an actor.
    pulse = set(stream.alarms)
    if policy=='timer': return list(range(0,stream.end+1,4))[:16]
    if policy=='event': return sorted(pulse)[:16]
    result=[0]
    for tick in range(1,stream.end+1):
        if tick in pulse or tick-result[-1]>=4: result.append(tick)
        if len(result)==16: break
    return result


def expected_service(stream,wakes):
    # Reconstruct timing/legality independently in opportunity order, not the native actor.
    used={x.slot:x.generation for x in stream.opportunities[:2]}
    served=[]; reasons=[]; blocked=duplicate=0
    opportunity_wakes=0
    for x in stream.opportunities[2:]:
        times=[t for t in wakes if x.opened<=t<=x.deadline]
        opportunity_wakes+=len(times)
        result=-1; reason='N'
        for t in times:
            if result>=0: duplicate+=1;continue
            fail='D' if t>=x.due else 'L' if t==x.deadline else 'T' if used.get(x.slot)==x.generation else ''
            if fail:
                if reason=='N': reason=fail
                blocked+=1
            else:
                result=t; reason='S'; used[x.slot]=x.generation
        served.append(result); reasons.append(reason)
    return served,''.join(reasons),len(wakes)-opportunity_wakes,duplicate,blocked


def quantiles(values):
    if not values:return None
    v=sorted(values)
    return [v[math.ceil(q*len(v))-1] for q in (.5,.95)]


def summarize(rows):
    frozen=dict(streams()); by={}; counts=defaultdict(Counter); delay=defaultdict(list); censored=defaultdict(list)
    first={}; perroot=defaultdict(list)
    for row in rows:
        k=(int(row['seed']),int(row['root']),row['case'],int(row['mirror'])); m=row['policy']
        stream=frozen[k]
        assert m in MODES and (k,m) not in by and int(row['ticks'])==stream.end+1
        wake=list(map(int,row['wakes'].split(','))) if row['wakes'] else []
        times=list(map(int,row['service'].split(',')))
        reasons=row['reason']; result=expected_service(stream,wake)
        assert wake==expected_schedule(stream,m)
        assert (times,reasons,int(row['idle']),int(row['duplicate']),int(row['blocked']))==result
        q,reply,bit,hard=(row[x] for x in ('chosen','replies','received','hard'))
        p=[float.fromhex(x) for x in row['probability'].split(',')]
        assert all(len(x)==16 for x in (times,reasons,q,reply,bit,hard,p)) and len(row['final_sha'])==64
        cnt=Counter(ticks=stream.end+1,wakes=len(wake),idle=result[2],duplicate=result[3],blocked=result[4]); losses=[]; bs=[]; delays=[]; capdelays=[]
        for i,(t,r,source,kind,obs,h,prob,x) in enumerate(zip(times,reasons,q,reply,bit,hard,p,stream.opportunities[2:],strict=True)):
            if t<0:
                assert r!='S' and (source,kind,obs,h,prob)==('-','-','-','?',.5)
                cnt['miss']+=1;cnt['miss_'+r]+=1; capdelays.append(x.deadline-x.opened+1)
                if r in ('L','T','D') and r not in first: first[r]=[list(k),m,i,x.opened,x.deadline,x.due,wake]
                if m=='event' and r=='N' and not any(x.opened<=a<min(x.deadline,x.due) for a in stream.alarms) and 'silent' not in first:
                    first['silent']=[list(k),m,i,x.opened,x.deadline,x.due,list(stream.alarms)]
            else:
                assert r=='S' and x.opened<=t<x.deadline and t<x.due and source in '01'
                status,_,_,_,v=x.paid(int(source))
                assert kind==STATUS[status] and obs==('-' if v is None else str(v)) and h==('?' if v is None else str(v))
                cnt['serviced']+=1;cnt['fee']+=1;cnt['paid_'+kind]+=1
                delays.append(t-x.opened);capdelays.append(t-x.opened)
                if not x.missing_receipt and v is not None: cnt['updates']+=1
            assert math.isfinite(prob) and (prob==.5 if h=='?' else (.5<prob<=.625 if h=='1' else .375<=prob<.5))
            ans='unknown' if h=='?' else 'correct' if int(h)==x.local_y else 'wrong'
            cnt[ans]+=1; losses.append(.5 if ans=='unknown' else float(ans=='wrong')); bs.append((prob-x.local_y)**2)
        assert cnt['serviced']==int(row['feedback'])<=16 and cnt['updates']==int(row['updates'])
        assert cnt['serviced']+cnt['miss']==16 and cnt['miss']>=16-cnt['wakes']+cnt['idle']+cnt['duplicate']+cnt['blocked']
        assert cnt['serviced']+cnt['wakes']<=32
        cnt['loss']=sum(losses);cnt['brier']=sum(bs)
        by[k,m]=(sum(losses)/16,cnt['miss']/16)
        for group in ('all',k[2]):
            counts[m,group].update(cnt);delay[m,group].extend(delays);censored[m,group].extend(capdelays)
        perroot[m,k[:2]].append(by[k,m])
    assert len(by)==len(frozen)*len(MODES)
    report={'groups':{},'compare_timer':{},'first_counterexample':first}
    for (m,g),c in counts.items():
        n=c['correct']+c['wrong']+c['unknown']; assert n
        report['groups'][m+':'+g]=dict(c,n=n,loss_rate=c['loss']/n,brier_rate=c['brier']/n,coverage=(n-c['unknown'])/n,
                                       served_delay_p50_p95=quantiles(delay[m,g]),censored_delay_p50_p95=quantiles(censored[m,g]))
    for m in MODES:
        report['groups'][m+':all']['worst_root_loss']=max(statistics.mean(x[0] for x in perroot[m,r]) for r in {(a,b) for a,b,_,_ in frozen})
        report['groups'][m+':all']['worst_root_miss']=max(statistics.mean(x[1] for x in perroot[m,r]) for r in {(a,b) for a,b,_,_ in frozen})
        if m=='timer':continue
        diff={}
        for group in ('all','stable','reverse','drift','no_reply'):
            d=defaultdict(list)
            for k in frozen:
                if group=='all' or group==k[2]:
                    d[k[:2]].append([a-b for a,b in zip(by[k,m],by[k,'timer'],strict=True)])
            for index,field in enumerate(('loss','miss')):
                v={r:statistics.mean(x[index] for x in entries) for r,entries in d.items()}
                diff[group+':'+field]=sample(list(v.values()))
                if group=='all': diff['seed:'+field]=[sample([x for r,x in v.items() if r[0]==s]) for s in sorted({r[0] for r in v})]
        report['compare_timer'][m]=diff
    return report


def collect(binary,clock,output):
    assert not output.exists()
    assert sha256(Path(__file__).with_name('d4_reader.cpp').read_bytes()).hexdigest()==READER_SHA
    with tempfile.TemporaryDirectory(prefix='d5_actor_',dir=output.parent) as cwd:
        data=list(streams()); rows=[]
        for m in MODES:
            r0=resource.getrusage(resource.RUSAGE_SELF);c0=resource.getrusage(resource.RUSAGE_CHILDREN);t0=time.monotonic()
            rows.extend(run_one(binary,clock,cwd,k,stream,m) for k,stream in data)
            r1=resource.getrusage(resource.RUSAGE_SELF);c1=resource.getrusage(resource.RUSAGE_CHILDREN)
            print('resource',m,'user',r1.ru_utime-r0.ru_utime+c1.ru_utime-c0.ru_utime,'sys',r1.ru_stime-r0.ru_stime+c1.ru_stime-c0.ru_stime,
                  'wall',time.monotonic()-t0,'cumulative_main_peak_KiB',r1.ru_maxrss,'cumulative_child_peak_KiB',c1.ru_maxrss,flush=True)
        report=summarize([dict(zip(FIELDS,r,strict=True)) for r in rows])
        with output.open('x',encoding='ascii',newline='') as f:
            w=csv.writer(f,delimiter='\t',lineterminator='\n');w.writerow(FIELDS);w.writerows(rows)
    return report


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--binary',type=Path);parser.add_argument('--clock',type=Path);parser.add_argument('--output',type=Path,required=True)
    a=parser.parse_args()
    if a.binary or a.clock:
        assert a.binary and a.clock
        report=collect(a.binary.resolve(),a.clock.resolve(),a.output.resolve())
    else:
        report=summarize(list(csv.DictReader(a.output.read_text(encoding='ascii').splitlines(),delimiter='\t')))
    print('result bytes',a.output.stat().st_size,'sha256',sha256(a.output.read_bytes()).hexdigest())
    print(json.dumps(report,sort_keys=True,indent=2))

if __name__=='__main__':main()
