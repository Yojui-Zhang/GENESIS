"""Independent EXPERIENCE-01 source, actual typed history and control gates; never runs native."""
import collections,hashlib,json,sys
from pathlib import Path
from grade_raw import audit_raw
from grade_model import audit_case
root=Path(sys.argv[1]);checks=collections.Counter();failures=[];context='batch'
def ck(name,v):
    checks[name]+=1
    if not v:failures.append({'scope':context,'check':name})
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def ev(r,kind):
    a=[x for x in r[1] if x['kind']==kind];ck('one actual '+kind+' native event',len(a)==1);return a[0] if a else {}
def actual_ops(r):return [{'owner':x['owner'],'context':x['context'],'slot':x['slot'],'work_id':x['work_id'],'op':x['op'],'status':x['functional']['status'],'valid_work':x['valid_work'],'confirmed':x['functional']['confirmed'],'cost':x['functional']['cost']} for x in r[1] if x['kind']=='step_receipt']
fixture=json.loads(Path('cases.json').read_text());a=json.loads(Path('CASE_ADMISSION.json').read_text());ck('exact frozen case input individual A pass',a['status']=='PASS' and a['input_sha256']==sha(Path('cases.json')))
records,controls,resolve,by,raw=audit_raw(root,fixture,ck)
ck('exact actual preserved external transport source',raw['configuration']['transport_sha']==sha(Path('../compose_01/experiment.py')) and raw['configuration']['formal_fixture_in_native'] is False)
formal={c['id']:c for c in fixture['cases']};ctrl_names={'BLANK','INCOMPLETE','FOREIGN','RETENTION'};ck('exact eight actual formal and four control owners',set(records)==set(formal)|ctrl_names and set(controls)==ctrl_names)
contexts=dict(formal);contexts.update({k:dict(fixture['cases'][0],id=k,owner='A',epoch='C01-EXP-CTL-'+k,scenario=k.lower(),demo_order=[]) for k in ctrl_names})
ends={x['case_id']:x for _,x in by['case_end']};starts={x['case_id']:x for _,x in by['case_start']};ck('every actual process has exactly one scoped case start/end',len(ends)==len(by['case_end'])==len(starts)==len(by['case_start'])==12 and set(ends)==set(starts)==set(records))
metrics={};query_agg=collections.defaultdict(collections.Counter);actual_agg=collections.defaultdict(collections.Counter)
for cid,case in contexts.items():
    context=cid;rows=records[cid];scope='formal' if cid in formal else 'control';end=ends[cid];start=starts[cid];ck('actual start/end match independent owner/category',start['scope']==end['scope']==scope and start['scenario']==end['scenario']==case['scenario'] and start['owner']==case['owner'] and start['context']==case['epoch'] and start['demo_order']==case['demo_order'])
    metric=audit_case(rows,case,ck);metrics[cid]=metric
    final=rows[-1][2]['state'];ck('actual terminal explicit inspect and exit exact unchanged state',rows[-1][0]==['exit'] and rows[-2][0]==['inspect'] and final==rows[-2][2]['state'] and resolve(end['terminal_ref'])==rows[-2] and resolve(end['exit_ref'])==rows[-1]);ck('actual case summary retained exact ledger and effective state',end['retained']==final['ledger_count']==len(final['ledger']) and end['dropped']==final['ledger_dropped']==0 and end['candidate_mask']==final['candidate_mask'] and end['candidate_count']==final['candidate_count'] and end['generation']==final['generation'] and end['ledger_invalidated']==final['ledger_invalidated'] and end['commands']==len(rows) and end['steps']==sum(r[2]['steps'] for r in rows)==final['slot']<=24)
    ops=[o for r in rows for o in actual_ops(r)];valid=sum(o['valid_work'] for o in ops);unknown=sum(o['status']=='unknown' for o in ops);q=[ev(r,'experience_receipt') for r in rows if r[0][0] in ('recall','explain')];qcount=collections.Counter(x['status'] for x in q)
    num_demos=sum(bool(ev(r,'demo_receipt').get('admitted')) for r in rows if r[0][0] in ('demo','demo_partial') and r[2]['status']=='accepted')
    ck('actual outcomes and read-only query denominator',len(ops)==final['slot']==final['arrivals'] and end['valid_work']==valid and end['unknown_work']==unknown and end['query_statuses']==dict(qcount) and end['admitted_demos']==num_demos)
    for kind,refkey,commandnames in [('setup','setup_refs',('create','teach','resume')),('demo','demo_refs',('demo','demo_partial')),('query','query_refs',('recall','explain')),('native_work','native_work_refs',('work',)),('proposal','proposal_refs',('propose',)),('correction','correction_refs',('correct',)),('confirmation','confirmation_refs',('confirm',))]:
        ck('actual '+kind+' ref denominator and exact sequence',[resolve(x) for x in end[refkey]]==[r for r in rows if r[0][0] in commandnames])
    for capture,cl,refkey in [('query_capture',('recall','explain'),'query_ref'),('demo_capture',('demo','demo_partial'),'demo_ref'),('native_work_capture',('work',),'work_ref'),('proposal_capture',('propose',),'propose_ref'),('correction_capture',('correct',),'correction_ref'),('stale_confirmation',('confirm',),'confirm_ref')]:
        caps=[x for _,x in by[capture] if x['case_id']==cid];expected=[r for r in rows if r[0][0] in cl];ck('actual '+capture+' complete unique refs',[resolve(x[refkey]) for x in caps]==expected)
        for x in caps:
            captured_command=resolve(x[refkey]);prev=resolve(x['prior_ref']);idx=next(i for i,z in enumerate(rows) if z[2]['command_id']==captured_command[2]['command_id']);ck('actual captured prior timestamp immediately preceding command',idx>0 and rows[idx-1]==prev)
    for _,x in by['query_capture']:
        if x['case_id']!=cid:continue
        prior=resolve(x['prior_ref']);actual=resolve(x['query_ref']);qrow=ev(actual,'experience_receipt');ck('exact actual structured read-only query capture and no evidence increase',qrow==x['receipt'] and prior[2]['state']==actual[2]['state'] and x['unchanged_state'] and actual[2]['steps']==0 and actual[0][0].upper()==x['query'] and actual[0][1]==x['requested_owner'] and (len(actual[0])==2 and x['requested_sequence'] is None and x['invalid_sequence'] is None or len(actual[0])==3 and ((x['requested_sequence'] is not None and actual[0][2]==str(x['requested_sequence']) and x['invalid_sequence'] is None) or (x['requested_sequence'] is None and actual[0][2]==x['invalid_sequence']))))
    for _,x in by['demo_capture']:
        if x['case_id']!=cid:continue
        before=resolve(x['prior_ref']);r=resolve(x['demo_ref']);d=[v for v in r[1] if v['kind']=='demo_receipt'];ck('actual demo capture, own op sequence and ledger not fabricated',x['actual_operations']==actual_ops(r) and x['actual_sequence']==[v['op'] for v in actual_ops(r)] and x['token_pair']==r[0][1:3] and x['complete']==bool(d and d[0]['complete']) and x['admitted']==bool(d and d[0]['admitted']) and x['ledger_before']==before[2]['state']['ledger_count'] and x['ledger_after']==r[2]['state']['ledger_count'])
    for _,x in by['native_work_capture']:
        if x['case_id']!=cid:continue
        before=resolve(x['prior_ref']);r=resolve(x['work_ref']);ck('actual native B0 raw passive status separate from scoped research memory',x['actual_operations']==actual_ops(r) and x['ledger_before']==x['ledger_after']==before[2]['state']['ledger_count']==r[2]['state']['ledger_count'] and len(actual_ops(r))==1 and actual_ops(r)[0]['op']==x['requested_op'])
    for _,x in by['native_work_unavailable']:
        if x['case_id']!=cid:continue
        before=resolve(x['prior_ref']);ck('no fake unavailable native B0 operation',not any(v['op']==x['requested_op'] for v in before[2]['state']['bindings']))
    for _,x in by['proposal_capture']:
        if x['case_id']!=cid:continue
        r=resolve(x['propose_ref']);ck('actual finite proposal raw receipt metadata',ev(r,'prediction')==x['prediction'] and r[2]['steps']==0)
    for _,x in by['correction_capture']:
        if x['case_id']!=cid:continue
        prior=resolve(x['prior_ref']);r=resolve(x['correction_ref']);ck('actual accepted explicit correction and additional genuine record',r[0][0]=='correct' and r[0][2]==x['new_op'] and x['new_op']!=x['old_op'] and r[2]['status']=='accepted' and r[2]['steps']==0 and x['ledger_before']==prior[2]['state']['ledger_count'] and x['ledger_after']==r[2]['state']['ledger_count']==x['ledger_before']+1)
    for _,x in by['stale_confirmation']:
        if x['case_id']!=cid:continue
        prior=resolve(x['prior_ref']);r=resolve(x['confirm_ref']);ck('actual stale confirmation refused unchanged with no native work',r[0]==['confirm',x['proposal_id']] and r[2]['status']=='rejected' and r[2]['steps']==0 and r[2]['state']==prior[2]['state'] and x['unchanged_state'])
    ck('actual independently expected native missing mapping denominator',sum(x['case_id']==cid for _,x in by['native_work_unavailable'])==metric['expected_native_work_unavailable'])
    actual_agg[scope].update({'commands':len(rows),'steps':len(ops),'valid_work':valid,'unknown_work':unknown,'retained':final['ledger_count'],'dropped':final['ledger_dropped'],'admitted_demos':num_demos,'query_count':len(q),'native_work_unavailable':sum(x['case_id']==cid for _,x in by['native_work_unavailable'])});query_agg[scope].update(qcount)
    if cid in formal:
        sc=case['scenario'];ck('exact prescribed formal actual learning-history outcome',final['ledger_count']==(1 if sc=='partial' else 2 if sc=='contradiction' else 4 if sc=='stale_correction' else 3) and final['candidate_count']==(2 if sc=='partial' else 0 if sc=='contradiction' else 1) and final['ledger_invalidated']==(sc=='stale_correction'))
        ck('normal formal owner recalls actual admitted own history',any(x['query']=='RECALL' and x['status']=='CONFIRMED' and x['record'] is not None for x in q))
    elif cid=='BLANK':ck('blank genuine no experience and read-only history unknown',final['ledger_count']==0 and all(x['status']=='UNKNOWN' for x in q) and len(ops)==2 and unknown==2)
    elif cid=='INCOMPLETE':ck('actual single incomplete attempt cannot add mastery or own evidence',final['ledger_count']==0 and final['candidate_count']==12 and len(ops)==1 and all(x['status']=='UNKNOWN' for x in q))
    elif cid=='FOREIGN':ck('actual own evidence vs foreign/missing invalid scope/non-sequence',final['ledger_count']==1 and sum(x['status']=='REJECTED' for x in q)==3 and sum(x['status']=='UNKNOWN' for x in q)>=1 and any(x['status']=='CONFIRMED' for x in q))
    elif cid=='RETENTION':ck('actual eight complete retained records and ninth refused before any native work',final['ledger_count']==8 and final['ledger_dropped']==0 and final['candidate_count']==2 and len(ops)==16 and any(r[0][0]=='demo' and r[2]['status']=='rejected' and r[2]['steps']==0 for r in rows) and all(x['status'] in ('CONFIRMED','PARTIAL') for x in q))
context='pair';a=records['C05'][-1][2]['state'];b=records['C06'][-1][2]['state'];ck('actual same unique final ability but genuinely different personal acquisition history',a['candidate_mask']==b['candidate_mask'] and a['candidate_count']==b['candidate_count']==1 and a['ledger']!=b['ledger'] and (a['ledger'][0]['token1'],a['ledger'][0]['token2'])!=(b['ledger'][0]['token1'],b['ledger'][0]['token2']))
context='batch';summary=raw['driver_summary'];ck('actual exact count/no external fixture/within originals cap',summary['formal_cases']==8 and summary['control_cases']==4 and summary['child_processes']==raw['actual_children']==12 and summary['formal_fixture_in_native'] is False and summary['originals_bytes']<=64*1024*1024)
for scope,key in [('formal','formal'),('control','controls')]:
    derived=dict(actual_agg[scope],query_statuses=dict(query_agg[scope]));ck('actual independent aggregate reconciles driver '+scope,summary[key]==derived)
baseline={}
for scope,cids in [('formal',list(formal)),('controls',sorted(ctrl_names))]:
    baseline[scope]={k:sum(metrics[cid][k] for cid in cids) for k in ('b0_accepted','b0_unknown','explain_count','explain_b1_exact','explain_b2_exact','explain_b3_exact','explain_multi_record','recall_count','recall_b1_exact','recall_b2_exact','recall_b3_exact','missing_recall','actual_recall','historical_recall','unauthorized_query_count','foreign_query_refusal','invalid_sequence_refusal')}
    z=baseline[scope];ck('authorized full actual history explanations same-info B2/B3 exact, recent-only limited',z['explain_b2_exact']==z['explain_b3_exact']==z['explain_count'] and z['explain_b1_exact']<=z['explain_count'] and z['explain_multi_record']>=1);ck('authorized actual own recall exact independently reconstructed',z['recall_b2_exact']==z['recall_b3_exact']==z['recall_count'])
ck('actual formal historical evidence value versus latest-only, not algorithm superiority',baseline['formal']['explain_b1_exact']<baseline['formal']['explain_count'] and baseline['formal']['historical_recall']>0)
ck('genuine same final private history explains distinct actual first evidence',all(metrics[cid]['explain_b3_exact']==metrics[cid]['explain_count'] and any(x['query']=='EXPLAIN' and x['evidence_ids']==[1,2,3] and x['b3_exact'] for x in metrics[cid]['query_rows']) for cid in ('C05','C06')))
status='PASS' if not failures else 'FAIL';report={'status':status,'gate':'GROUNDED_AUTOBIOGRAPHICAL_LEARNING_EVIDENCE' if status=='PASS' else 'NOT_PASS','checks':sum(checks.values()),'failed':len(failures),'failures':failures,'check_classes':dict(checks),'metrics':metrics,'baseline':baseline,'formal':dict(actual_agg['formal'],query_statuses=dict(query_agg['formal'])),'controls':dict(actual_agg['control'],query_statuses=dict(query_agg['control'])),'raw':raw,'actual_user':False,'formal_first_mind':False}
(Path(sys.argv[2])/'grade.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n');print(json.dumps({k:report[k] for k in ('status','checks','failed','formal','controls','baseline')},ensure_ascii=False));sys.exit(0 if not failures else 1)
