"""Independent raw event sequence and renewable budget reconciliation."""
import csv,json,sys,subprocess
from pathlib import Path
root=Path(sys.argv[1]);checks=[]
def ck(n,x):checks.append((n,bool(x)))
def read(f):return [json.loads(s) for s in (root/f).read_text().splitlines()]
forms={r['id']:r for r in csv.DictReader(open('forms.tsv',encoding='utf-8'),delimiter='\t')}
demands=[r['id'] for r in csv.DictReader(open('demands.tsv',encoding='utf-8'),delimiter='\t')]
modes=('pre','mid','post');by_mode={x:read(x+'.stdout') for x in modes};allrows=sum(by_mode.values(),[]);strategies=('R0','R1','R2','R3');opps=[1,10,19,28,37,46,55,64]
for r in allrows:
    if 'resource' not in r:continue
    x=r['resource'];ck('actual resource conservation and bounded actor',x['serial']==x['S'] and 0<=x['A']<=4 and x['conserved'] and (x['G']==x['S']+x['A']<=16 if x['renewable'] else x['G']==0 and x['S']+x['A']<=4) and r['binding_count']<=12 and r['private_bytes']+6156<=32768 and r['resource_metadata_bytes']<=256 and r['activity_operations']<=64 and len(r['needs'])<=8)
ctrl=[r for r in allrows if r['kind']=='control']
ck('actual R01..R12 controls',set(r['case'] for r in ctrl)=={f'R{i:02d}' for i in range(1,13)} and all(r['pass'] for r in ctrl))
ck('complete frozen inputs',len(forms)==14 and len(demands)==72 and set(demands)==set(forms))
for st in strategies:
    rows=[r for r in allrows if r.get('strategy')==st];summ=[];last=None;all_requests=[];all_responses=[];grants=[];retention=[];learned_early=set();ever=set();relearns=0
    for r in rows:
        if 'resource' not in r:continue
        x=r['resource']
        if last is not None:
            old=last['resource']
            if r['kind']=='encounter':paid=r['learning']['action']=='REQUEST_TEACHING'
            elif r['kind']=='activity_apply':paid=r['progressed'] and r['learning']['action']=='REQUEST_TEACHING'
            else:paid=False
            ck('only real staged request spends one',x['S']-old['S']==int(paid))
            delta=r['actual_grant'] if r['kind']=='opportunity' else 0
            ck('actual resource supply only at fixed opportunity',x['G']-old['G']==(delta if st!='R0' else 0) and x['A']-old['A']==delta-int(paid))
            if r['kind']=='activity_apply':
                ck('real retained activity no fake observation or clock',r['observation']==last['observation'] and r['memory_clock']==last['memory_clock'] and r['bindings']==last['bindings'])
        last=r
        if r['kind']=='opportunity':
            b=r['before_resource'];head=4-b['A'];cap=12-b['G'];amount=(4 if r['event']==1 else 0) if st=='R0' else min(4,cap) if st=='R1' and b['A']==0 else 0 if st=='R1' else min(2 if st=='R2' else 4,head,cap)
            ck('fixed supply allocation',r['event'] in opps and r['planned_amount']==r['actual_grant']==amount and (r['status']=='accepted' if amount else r['status']=='skipped'))
            grants.append(r)
        if r['kind']=='request':
            f=forms[r['id']]
            ck('actual paid request known external input and timing',r['phrase']==f['phrase'] and r['cost']==1 and r['delay_external']==int(f['delay']) and r['due_event_external']==r['event']+int(f['delay']) and r['question_id']==r['pending_id'] and int(r['question_id'].rsplit(':',1)[1])==x['S'] and demands[r['first_demand_event']-1]==r['id'] and demands[r['last_demand_event']-1]==r['id'] and r['prior_event_without_reinput']==(r['autonomous'] and r['last_demand_event']<r['event']))
            all_requests.append(r)
        if r['kind']=='response':
            f=forms[r['id']];request=next(q for q in all_requests if q['question_id']==r['question_id'])
            ck('exact external scheduled response',r['event']==request['due_event_external']==r['due_event'] and r['response_external']==f['response'] and not r['retro_dispatched'] and (not r['stale'] or r['status']=='rejected'))
            if r['status']=='accepted' and r['response_external']=='answer':
                ck('actual accepted current exact binding',any(b['phrase']==f['phrase'] and b['op']==f['op'] for b in r['bindings']))
                relearns+=r['id'] in ever;ever.add(r['id'])
                if r['mode']=='pre':learned_early.add(r['id'])
            all_responses.append(r)
    ck('eight identical supply opportunities',[r['event'] for r in grants]==opps)
    ck('all actual request IDs unique and paid at most limit',len({r['question_id'] for r in all_requests})==len(all_requests)<= (4 if st=='R0' else 12) and len({r['question_id'] for r in all_responses})==len(all_responses))
    for i,mode in enumerate(modes):
        x=[r for r in rows if r['mode']==mode];ds=[r for r in x if r['kind']=='demand_result'];s=next(r for r in x if r['kind']=='phase_summary');summ.append(s)
        ck('same frozen actual 24 demands each phase',[r['event'] for r in ds]==list(range(i*24+1,i*24+25)) and [r['id'] for r in ds]==demands[i*24:i*24+24])
        for r in ds:
            actual=r['receipt'];correct=actual is not None and actual['operation']==forms[r['id']]['op']
            ck('actual receipt distinct useful/unknown',r['dispatched']==(actual is not None) and r['correct_dispatch']==correct and r['useful']==(correct and actual['status']=='accepted') and r['unknown']==(actual is None) and (actual is None or not actual['confirmed'] and actual['cost']==0))
        n=lambda kind,cond=lambda z:True:sum(r['kind']==kind and cond(r) for r in x)
        expected={'demands':len(ds),'dispatched':sum(r['dispatched'] for r in ds),'correct_dispatch':sum(r['correct_dispatch'] for r in ds),'useful':sum(r['useful'] for r in ds),'unavailable':sum(r['unavailable'] for r in ds),'unknown':sum(r['unknown'] for r in ds),'false_execution':sum(r['false_execution'] for r in ds),'grants':sum(r['actual_grant'] for r in x if r['kind']=='opportunity'),'grant_events':n('opportunity',lambda r:r['actual_grant']>0),'skips':n('opportunity',lambda r:r['actual_grant']==0),'direct_queries':n('request',lambda r:not r['autonomous']),'autonomous_queries':n('request',lambda r:r['autonomous']),'prior_without_reinput':n('request',lambda r:r['prior_event_without_reinput']),'responses':n('response'),'answers':n('response',lambda r:r['response_external']=='answer' and r['status']=='accepted'),'declines':n('response',lambda r:r['response_external']=='decline' and r['status']=='accepted'),'rejected_responses':n('response',lambda r:r['status']=='rejected'),'stale_responses':n('response',lambda r:r['stale']),'forgotten':n('response',lambda r:bool(r['forgotten'])),'wakes':n('activity_decision'),'activity_applied':n('activity_apply'),'invalid_apply':n('activity_apply',lambda r:not r['progressed']),'wait_response':n('activity_decision',lambda r:r['action']=='WAIT_RESPONSE'),'wait_resource':n('activity_decision',lambda r:r['action']=='WAIT_RESOURCE'),'quiescent':n('activity_decision',lambda r:r['action']=='QUIESCENT'),'stopped':n('activity_decision',lambda r:r['action']=='STOPPED')}
        ck('actual disjoint phase metrics',all(s[k]==v for k,v in expected.items()))
        pr=[r for r in x if r['kind']=='retention_probe'];ck('readonly retention probe',s['correct_retained_forms']==sum(r['correct'] for r in pr) and len(pr)==s['observed_distinct_forms'] and all(r['memory_clock']==s['memory_clock'] for r in pr))
        if i:
            prior=next(r for r in rows if r['mode']==modes[i-1] and r['kind']=='save_checkpoint');opened=next(r for r in x if r['kind']=='fresh_restore')
            ck('real restore preserves resource and actor binding state',all(prior[k]==opened[k] for k in ('resource','bindings','observation','activity_operations','memory_clock','checkpoint_bytes')) and not opened['activity_enabled'] and not opened['pending_id'])
    final=summ[-1];retained={id for id in learned_early if any(b['phrase']==forms[id]['phrase'] and b['op']==forms[id]['op'] for b in final['bindings'])}
    # Exhaustion recovery waits measured in external event indices, not real time. No inference when not resumed.
    intervals=[]
    for j,r in enumerate(rows):
        if r['kind']!='request' or r['resource']['A']!=0:continue
        nextq=next((q for q in rows[j+1:] if q['kind']=='request'),None)
        intervals.append({'exhausted_event':r['event'],'next_paid_event':None if nextq is None else nextq['event'],'wait':None if nextq is None else nextq['event']-r['event']})
    print(json.dumps({'strategy':st,'total_granted_actual':sum(r['actual_grant'] for r in grants),'spent':final['resource']['S'],'remaining':final['resource']['A'],'useful':sum(s['useful'] for s in summ),'correct':sum(s['correct_dispatch'] for s in summ),'unknown':sum(s['unknown'] for s in summ),'answers':sum(s['answers'] for s in summ),'declines':sum(s['declines'] for s in summ),'prior_no_reinput':sum(s['prior_without_reinput'] for s in summ),'early_correct_retained':len(retained),'early_admitted':len(learned_early),'relearns':relearns,'exhaustion_intervals':intervals}))
for n,v in checks:
    if not v:print('FAIL',n)
print(json.dumps({'eval_checks':len(checks),'eval_passed':sum(v for n,v in checks),'eval_failed':sum(not v for n,v in checks)}),flush=True)
if not all(v for n,v in checks):sys.exit(1)
subprocess.run([sys.executable,'-B','grade_cli.py',str(root)],check=True)
