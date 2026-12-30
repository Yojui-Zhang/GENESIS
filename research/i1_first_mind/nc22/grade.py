"""Independent raw sequence and state metric audit. Keep all performance tradeoffs."""
import csv,json,sys,subprocess
from pathlib import Path
root=Path(sys.argv[1]);checks=[]
def ck(n,y):checks.append((n,bool(y)))
def read(file):return [json.loads(s) for s in (root/file).read_text().splitlines()]
forms={r['id']:r for r in csv.DictReader(open('forms.tsv',encoding='utf-8'),delimiter='\t')}
events=list(csv.DictReader(open('events.tsv',encoding='utf-8'),delimiter='\t'));pre=read('pre.stdout');post=read('post.stdout')
allrows=pre+post;policies=('K0','K1','K2');C={'STATUS','RECALL','EXPLAIN'}
def state(r):return (r['bindings'],r['policy'],r['memory_clock'],r['spent'])
for r in allrows:
    if 'bindings' not in r:continue
    ck('actual private/metadata/paid bounds',len(r['bindings'])==r['binding_count']<=12 and r['private_bytes']+6156<=32768 and r['management_bytes']<=1024 and r['spent']<=4 and r['spent']+r['remaining']<=4)
    ck('valid ranks unique',len({b['phrase'] for b in r['bindings']})==len(r['bindings']) and len({b['last_used'] for b in r['bindings'] if b['last_used']})==sum(bool(b['last_used']) for b in r['bindings']) and all(b['last_used']<=r['memory_clock'] for b in r['bindings']))
    if len(r['bindings'])==12 and r['policy']!='K0':
        eligible=[b for b in r['bindings'] if not b['protected'] and b['op'] in C and b['phrase']!=r['pending_phrase']]
        candidate=(min(eligible,key=lambda b:b['last_used']) if r['policy']=='K2' else eligible[0]) if eligible else None
        ck('actual victim matches K1 or K2',r['victim']==(candidate['phrase'] if candidate else None))
    else:ck('no full replacement required or K0',r['victim'] is None)
ctrl=[r for r in allrows if r['kind']=='control']
ck('all genuine C01..C12 controls',set(r['case'] for r in ctrl)=={f'C{i:02d}' for i in range(1,13)} and all(r['pass'] for r in ctrl))
summary={}
for policy in policies:
    for mode,rows in [('pre',pre),('post',post)]:
        relevant=[r for r in rows if r.get('run')==policy]
        real=[r for r in relevant if r['kind'] in ('teach_result','demand_result','relearn_result')]
        expected=[e for e in events if (e['phase']!='T8')==(mode=='pre')]
        ck('fixed external event sequence',len(real)==len(expected) and all(r['phase']==e['phase'] and r['id']==e['id'] and r['kind']=={'teach':'teach_result','correct':'teach_result','use':'demand_result','relearn':'relearn_result'}[e['action']] for r,e in zip(real,expected)))
        metrics=next(r for r in relevant if r['kind']=='run_summary')
        uses=[r for r in real if r['kind']=='demand_result'];teaches=[r for r in real if r['kind']=='teach_result'];rel=[r for r in real if r['kind']=='relearn_result']
        ck('exact actual demand count',len(uses)==(56 if mode=='pre' else 4))
        for r in uses:
            rec=r['receipt'];correct=r['dispatched'] and rec['operation']==r['intended_op_external'] if rec is not None else False
            ck('actual functional result',r['dispatched']==(rec is not None) and r['correct_dispatch']==correct and r['useful']==(correct and rec['status']=='accepted') and r['unknown']==(rec is None) and (rec is None or not rec['confirmed'] and not rec['cost']))
        for r in teaches:
            before={b['phrase']:b for b in r['before_bindings']};after={b['phrase']:b for b in r['bindings']};removed=set(before)-set(after)
            ck('atomic teaching and actual removed disclosure',len(removed)<=1 and removed==({r['forgotten']} if r['forgotten'] else set()) and (r['status']=='accepted' or before==after) and r['before_clock']==r['memory_clock'])
            if r['status']=='accepted':ck('correct current mapping',after[r['phrase']]['op']==r['requested_op'])
        count=lambda rr,f:sum(bool(f(r)) for r in rr)
        counts={'regular_demands':len(uses),'known_dispatch':count(uses,lambda r:r['dispatched']),'correct_dispatch':count(uses,lambda r:r['correct_dispatch']),'U_useful':count(uses,lambda r:r['useful']),'unknown_demands':count(uses,lambda r:r['unknown']),'wrong_dispatch':count(uses,lambda r:r['wrong_dispatch']),'correct_but_unavailable':count(uses,lambda r:r['correct_dispatch'] and not r['useful']),'teach_accept':count(teaches,lambda r:r['action']=='teach' and r['status']=='accepted'),'teach_reject':count(teaches,lambda r:r['action']=='teach' and r['status']!='accepted'),'correction_accept':count(teaches,lambda r:r['action']=='correct' and r['status']=='accepted'),'correction_reject':count(teaches,lambda r:r['action']=='correct' and r['status']!='accepted'),'forgotten':count(teaches,lambda r:r['forgotten'])+count(rel,lambda r:r.get('forgotten')),'relearn_attempt':count(rel,lambda r:not r['known_before']),'relearn_success':count(rel,lambda r:r['admitted']),'paid_relearn':sum(r['cost'] for r in rel)}
        ck('independent raw metrics',all(metrics[k]==v for k,v in counts.items()))
        probes=[r for r in relevant if r['kind']=='probe'];ret=next(r for r in relevant if r['kind']=='retention')
        ck('read-only retention 18 probes',len(probes)==18 and [r['id'] for r in probes]==list(forms) and all(r['memory_clock']==ret['memory_clock'] for r in probes) and ret['readonly_unchanged'])
        ck('retention/raw known counts',ret['Rold_correct']==sum(r['correct'] for r in probes[:8]) and ret['Anew_correct']==sum(r['correct'] for r in probes[8:]) and ret['old_retained']==sum(r['known'] for r in probes[:8]) and ret['new_retained']==sum(r['known'] for r in probes[8:]))
        summary[(policy,mode)]=(metrics,ret,teaches)
    sa=next(r for r in pre if r['kind']=='checkpoint' and r.get('run')==policy);sb=next(r for r in post if r['kind']=='checkpoint' and r.get('run')==policy)
    ck('fresh actual restored exact state',sa['operation']=='save' and sb['operation']=='fresh_restore' and state(sa)==state(sb) and sa['bytes']==sb['bytes']<=65536)
    m0,r0,t=summary[(policy,'pre')];m1,r1,_=summary[(policy,'post')]
    print(json.dumps({'policy':policy,'Anew_acquired':sum(r['status']=='accepted' and r['action']=='teach' and int(r['id'][1:])>8 for r in t),'Rold_T6':r0['Rold_correct'],'Rold_T8':r1['Rold_correct'],'Anew_retained_T6':r0['Anew_correct'],'Anew_retained_T8':r1['Anew_correct'],'U_useful':m0['U_useful']+m1['U_useful'],'cost':m1['paid_relearn'],'relearn_success':m1['relearn_success'],'corrections':m0['correction_accept']}))
for n,v in checks:
    if not v:print('FAIL',n)
print(json.dumps({'eval_checks':len(checks),'eval_passed':sum(v for n,v in checks),'eval_failed':sum(not v for n,v in checks)}),flush=True)
if not all(v for n,v in checks):sys.exit(1)
subprocess.run([sys.executable,'-B','grade_cli.py',str(root)],check=True)
