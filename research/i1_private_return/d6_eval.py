"""Synthetic D6-only supervisor. Independent timestamp/own-error audit from receipts."""
import argparse
from collections import Counter, defaultdict
import csv
from hashlib import sha256
import json
import math
from pathlib import Path
import statistics
import tempfile

from d3_eval import Actor, streams, sample
from d4_eval import coin, timeline, STATUS

MODES=('all_short','all_fixed','all_adapt','quota_short','quota_fixed','quota_adapt','quota_even')
FIELDS='seed root case mirror policy planned chosen base_conf estimate replies received hard probability fee valid_updates error_updates state_bytes final_sha'.split()
READER_SHA='4f7054525ddb721dc55e859a56ad88600ebb6764f50f8eef0bf50ca2ea6be0ad'
D4_SHA='61d74a484542f7bfd7c1e9a7850da6787e381c2aa6212cf00a182ac8304f5a1d'


def state(a):
    tag,s,n=a.request('S').split()
    assert tag=='S' and int(n)*2<=256
    return s,int(n)


def reject(a,line):
    old=state(a);assert a.request(line)=='X';assert state(a)==old


def contract(binary,cwd):
    # Only new D6 admission guards. Engineering actor streams below are not scored.
    count=0
    for mode,ask in [('all_adapt',True),('quota_adapt',False)]:
        a=Actor(binary,mode,cwd)
        try:
            reject(a,'C 0 0 0 V 1');count+=1
            for slot in (0,1):
                assert a.request(f'W {slot} 0 0 0 1')=='OK 0 0'
                assert a.request(f'R {slot} 0 0')=='OK 1 0'
            q=a.request('Q 2 0 1 0').split();assert q[0]=='Q' and int(q[1])==(0 if ask else -1)
            reject(a,'C 2 1 0 V 1');count+=1
            if ask:
                reject(a,'R 2 0 1');count+=1
                reject(a,'C 2 0 1 V 1');count+=1
                assert a.request('C 2 0 0 V 1').startswith('P 1 ')
                reject(a,'C 2 0 0 V 0');count+=1
                assert a.request('R 2 0 0')=='OK 1 1'
            else:
                reject(a,'C 2 0 0 V 1');count+=1
                before=state(a)[0].split(':')[6]
                assert a.request('R 2 0 1')=='OK 0 0'
                assert state(a)[0].split(':')[6]==before
            reject(a,'R 2 0 1');count+=1
            # Complete a 16-offer dry engineering sequence without observed values.
            paid=int(ask)
            for i in range(1,16):
                # Slot2/3 alternate; generations toggle per slot. Slot2 just closed gen0.
                s=2+i%2;g=(i//2)%2
                q=int(a.request(f'Q {s} {g} 1 0').split()[1])
                if q>=0:
                    paid+=1;assert a.request(f'C {s} {g} {q} T -1')=='P -1 0.5'
                prev=state(a)[0].split(':')[6]
                assert a.request(f'E {s} {g}')=='OK 0 0' and state(a)[0].split(':')[6]==prev
            assert paid==(16 if ask else 8)
            reject(a,'Q 0 1 1 0');count+=1
            a.close()
        except BaseException:a.abort();raise
    return count


def run_one(binary,cwd,k,stream,m):
    actor=Actor(binary,m,cwd)
    planned=[];chosen=[];base=[];estimate=[];replies=[];received=[];hard=[];p=[];pending={};fee=updates=err_updates=warm=0
    try:
        for _,kind,i,x in timeline(stream):
            if kind==1:assert actor.request('N')=='OK 0 0';continue
            if kind==0:
                tag,slot,gen,y=x.receipt('active');had=pending.pop(i);valid=int(y is not None and had)
                err=int(valid and not x.warm and m.endswith('adapt'))
                line=f'E {slot} {gen}' if tag=='expire' else f'R {slot} {gen} {y}'
                assert actor.request(line)==f'OK {valid} {err}'
                if x.warm:warm+=valid
                else:updates+=valid;err_updates+=err
                continue
            tag,slot,gen,u,v,lease=x.opening('active')
            if x.warm:
                assert tag=='observe' and actor.request(f'W {slot} {gen} {u} {v} {lease}')=='OK 0 0';pending[i]=True;continue
            assert tag=='offer'
            qtag,q,plan,b,exp=actor.request(f'Q {slot} {gen} {lease} {coin(k,i-2)}').split()
            assert qtag=='Q' and plan in '01' and q in ('-1',plan)
            planned.append(plan);base.append(float(b));estimate.append(float(exp));chosen.append('-' if q=='-1' else q)
            if q=='-1':
                replies.append('N');received.append('-');hard.append('?');p.append(.5);pending[i]=False
            else:
                fee+=1 # committed before reading response
                kind2,s2,g2,q2,bit=x.paid(int(q));assert (s2,g2,q2)==(slot,gen,int(q))
                reply=STATUS[kind2];replies.append(reply);received.append('-' if bit is None else str(bit))
                ptag,h,value=actor.request(f'C {slot} {gen} {q} {reply} {-1 if bit is None else bit}').split()
                assert ptag=='P';hard.append('?' if h=='-1' else h);p.append(float(value));pending[i]=bit is not None
        assert not pending and warm==2 and len(planned)==16 and fee==(16 if m.startswith('all') else 8)
        s,n=state(actor);digest=sha256(s.encode('ascii')).hexdigest();actor.close()
    except BaseException:actor.abort();raise
    return [*map(str,k),m,''.join(planned),''.join(chosen),','.join(map(float.hex,base)),','.join(map(float.hex,estimate)),
            ''.join(replies),''.join(received),''.join(hard),','.join(map(float.hex,p)),str(fee),str(updates),str(err_updates),str(n),digest]


def audit(row,k,stream):
    """Recompute allowable information from receipts, never feed it back to native."""
    m=row['policy'];plan,chosen,reply,received,hard=(row[x] for x in ('planned','chosen','replies','received','hard'))
    b,estimate,p=([float.fromhex(v) for v in row[x].split(',')] for x in ('base_conf','estimate','probability'))
    assert all(len(v)==16 for v in (plan,chosen,reply,received,hard,b,estimate,p));assert int(row['state_bytes'])*2<=256
    assert len(row['final_sha'])==64
    recent=[];e=0.;paid=updates=err=0;loss=[];bs=[];stats=Counter()
    near=lambda x,y: math.isclose(x,y,rel_tol=0,abs_tol=1e-12)
    for _,kind,j,x in timeline(stream):
        if kind==1:continue
        i=j-2
        if kind==0:
            if x.missing_receipt:continue
            if x.warm:
                ev=(0,tuple(int(v==x.local_z) for v in x.claims))
            elif received[i]=='-':continue
            else:
                correct=int(received[i]==str(x.local_y));src=int(chosen[i]);ev=(1,tuple(correct if j==src else None for j in (0,1)))
                updates+=1
                if m.endswith('adapt'):
                    confidence=p[i] if hard[i]=='1' else 1.-p[i]
                    e=.75*e+.25*(correct-confidence);err+=1
            recent=(recent+[ev])[-2:];continue
        if x.warm:continue
        # Same-info short posterior, calculated from no more than 2 matured legal events.
        odds=1.
        for ty,pair in recent:
            for src,val in enumerate(pair):
                if val is None:continue
                ratio=((.5,1.5),(.75,1.25))[ty][val];odds=odds*ratio if src==0 else odds/ratio
        h=odds/(1.+odds);q=coin(k,i) if abs(h-.5)<=1e-12 else int(h<.5)
        conf=.5+(h if q==0 else 1.-h)/8.
        est=(9/16 if m.endswith('fixed') else min(.625,max(.5+1/1024,conf+e)) if m.endswith('adapt') else conf)
        assert int(plan[i])==q and near(b[i],conf) and near(estimate[i],est)
        may=8-paid
        want=(m.startswith('all') or (may>0 and (may==16-i or (i%2==0 if m=='quota_even' else estimate[i]-.5>=3/32))))
        assert chosen[i]==(str(q) if want else '-')
        if want:
            paid+=1;kind2,_,_,_,value=x.paid(q)
            assert reply[i]==STATUS[kind2] and received[i]==('-' if value is None else str(value))
            stats['paid_'+reply[i]]+=1
        else:assert reply[i]=='N' and received[i]=='-'
        expected_p=.5 if received[i]=='-' else estimate[i] if received[i]=='1' else 1-estimate[i]
        assert near(p[i],expected_p) and hard[i]==('?' if received[i]=='-' else received[i])
        outcome='unknown' if hard[i]=='?' else 'correct' if int(hard[i])==x.local_y else 'wrong'
        stats[outcome]+=1;loss.append(.5 if outcome=='unknown' else float(outcome=='wrong'));bs.append((p[i]-x.local_y)**2)
    assert paid==int(row['fee'])==(16 if m.startswith('all') else 8) and updates==int(row['valid_updates']) and err==int(row['error_updates'])
    assert len(loss)==16
    stats.update(fee=paid,updates=updates,error_updates=err);stats['loss']=sum(loss);stats['brier']=sum(bs)
    return stats


def summarize(rows):
    data=dict(streams());by={};counts=defaultdict(Counter);groups=defaultdict(list)
    path=Path(__file__).with_name('d4_roots.tsv');raw=path.read_bytes();assert sha256(raw).hexdigest()==D4_SHA
    existing={tuple([int(r['seed']),int(r['root']),r['case'],int(r['mirror'])]):r for r in csv.DictReader(raw.decode('ascii').splitlines(),delimiter='\t') if r['policy']=='short'}
    for row in rows:
        k=(int(row['seed']),int(row['root']),row['case'],int(row['mirror']));m=row['policy'];assert m in MODES and (k,m) not in by
        st=audit(row,k,data[k]);by[k,m]=(row,st)
        if m=='all_short':
            before=existing[k]
            assert all(row[field]==before[field] for field in ('chosen','replies','received','hard','probability','fee'))
            assert int(row['valid_updates'])+2==int(before['valid_updates'])
        for g in ('all',k[2]):counts[m,g].update(st)
        groups[m,k[:2]].append(st)
    assert len(by)==len(data)*len(MODES)
    # A differs ONLY in expressed confidence. No need to rerun old D4.
    for k in data:
        a=by[k,'all_short'][0]
        for m in ('all_fixed','all_adapt'):
            b=by[k,m][0];assert all(a[z]==b[z] for z in ('planned','chosen','base_conf','replies','received','hard','fee','valid_updates'))
    report={'groups':{},'comparisons':{},'A_identical_paths':len(data)}
    for (m,g),st in counts.items():
        n=sum(st[z] for z in ('correct','wrong','unknown'));assert n
        report['groups'][m+':'+g]=dict(st,n=n,loss_rate=st['loss']/n,brier_rate=st['brier']/n,coverage=(n-st['unknown'])/n)
        if g=='all':report['groups'][m+':'+g]['worst_root_loss']=max(statistics.mean(t['loss']/16 for t in v) for (mode,_),v in groups.items() if mode==m)
    for a,b in [('all_adapt','all_short'),('all_adapt','all_fixed'),('quota_adapt','quota_short'),('quota_adapt','quota_fixed'),('quota_adapt','quota_even')]:
        differences={};divergent=unequal=0
        for k in data:
            x,y=by[k,a][0],by[k,b][0]
            divergent+=sum(i!=j for i,j in zip(x['chosen'],y['chosen'],strict=True));unequal+=x['hard'].count('?')!=y['hard'].count('?')
        differences['different_query_decisions']=divergent;differences['flows_with_unequal_coverage']=unequal
        for group in ('all','stable','reverse','drift','no_reply'):
            tmp=defaultdict(list)
            for k in data:
                if group=='all' or group==k[2]:
                    x,y=by[k,a][1],by[k,b][1]
                    tmp[k[:2]].append([(x[field]-y[field])/16 for field in ('loss','brier','unknown')])
            for i,field in enumerate(('loss','brier','unknown')):
                root={k:statistics.mean(x[i] for x in v) for k,v in tmp.items()}
                differences[group+':'+field]=sample(list(root.values()))
                if group=='all':differences['seed:'+field]=[sample([v for r,v in root.items() if r[0]==s]) for s in sorted({r[0] for r in root})]
        report['comparisons'][a+'-'+b]=differences
    return report


def collect(binary,output):
    assert not output.exists();assert sha256(Path(__file__).with_name('d4_reader.cpp').read_bytes()).hexdigest()==READER_SHA
    with tempfile.TemporaryDirectory(prefix='d6_actor_',dir=output.parent) as cwd:
        n=contract(binary,cwd);rows=[]
        for k,stream in streams():rows.extend(run_one(binary,cwd,k,stream,m) for m in MODES)
        report=summarize([dict(zip(FIELDS,r,strict=True)) for r in rows]);report['contract_rejections']=n
        with output.open('x',encoding='ascii',newline='') as f:
            w=csv.writer(f,delimiter='\t',lineterminator='\n');w.writerow(FIELDS);w.writerows(rows)
    return report


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--binary',type=Path);parser.add_argument('--output',type=Path,required=True);a=parser.parse_args()
    report=collect(a.binary.resolve(),a.output.resolve()) if a.binary else summarize(list(csv.DictReader(a.output.read_text(encoding='ascii').splitlines(),delimiter='\t')))
    print('result bytes',a.output.stat().st_size,'sha256',sha256(a.output.read_bytes()).hexdigest());print(json.dumps(report,sort_keys=True,indent=2))
if __name__=='__main__':main()
