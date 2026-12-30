"""NC32 independent raw-only grader; never invokes the native candidate."""
import collections, hashlib, json, sys
from pathlib import Path
from grade_model import audit_case
from grade_raw import audit_raw
from grade_controls import audit_controls, audit_package

root=Path(sys.argv[1]); counts=collections.Counter(); failures=[]
context='batch'
def ck(name,condition):
    counts[name]+=1
    if not condition:failures.append({'scope':context,'check':name})
fixture=json.loads(Path('cases.json').read_text())
qualification=json.loads(Path('CASE_ADMISSION.json').read_text())
ck('actual frozen independent admitted eight cases',qualification['status']=='PASS' and qualification['cases_sha256']==hashlib.sha256(Path('cases.json').read_bytes()).hexdigest() and len(fixture['cases'])==8)
records,controls,resolve,raw_summary=audit_raw(root,fixture,ck)
all_facts=collections.defaultdict(list); cases=[]
for c in fixture['cases']:
    cid=c['id'];context=cid;start=len(failures)
    ck('actual frozen raw expectation and transcript pass for case',cid in raw_summary['valid_case_ids'])
    r=audit_case(records[cid],ck); f=r['facts'];cat=c['category']
    ck('actual blank initial individual',f['blank_created'])
    required={'new':('paid_then_answer_then_work','no_backfill','similar_unknown'),'correction':('correction_then_work','no_backfill'),'persistence':('actual_reopen','post_reopen_work'),'dual':('dual_distinct_mapping','dual_isolation','dual_actual_work_and_initial_unknown')}
    for k in required[cat]:ck('actual category evidence '+k,f[k])
    for k,v in f.items():
        if v:all_facts[k].append(cid)
    cases.append({'id':cid,'category':cat,'status':'PASS' if len(failures)==start else 'FAIL','facts':f,'counts':r['counts'],'peak_own':r['peak_own'],'peak_activity':r['peak_activity'],'peak_shared':r['peak_shared']})
context='batch'
for k in ('honest_unknown_work','stale_or_wrong_qid_rejected','carried_work_after_reopen','stale_after_reopen','idle_stable'):
    ck('required cross-case actual evidence '+k,bool(all_facts[k]))
context='controls';audit_controls(root,controls,resolve,ck)
context='package';audit_package(root,ck)
context='batch';ck('actual all eight cases and both new boundary controls',len(cases)==8 and all(c['status']=='PASS' for c in cases) and raw_summary['formal_cases']==8 and raw_summary['control_passed']==2 and raw_summary['control_failed']==0)
summary={'status':'PASS' if not failures else 'FAIL','gate':'bounded NC32 engineering and independent usability operations only; not First Mind acceptance or genuine human validation','checks':sum(counts.values()),'failed':len(failures),'categories':dict(counts),'failures':failures,'cases':cases,'coverage':dict(all_facts),'raw_summary':raw_summary,'actual_human_use':False}
(root/'grade.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({'status':summary['status'],'checks':summary['checks'],'failed':len(failures),'coverage':dict(all_facts),'case_status':{x['id']:x['status'] for x in cases}},ensure_ascii=False))
sys.exit(0 if not failures else 1)
