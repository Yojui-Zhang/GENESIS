"""Independent actual COMPOSE composition and control gates; never executes candidate."""
import collections,hashlib,json,sys
from pathlib import Path
from grade_raw import audit_raw
from grade_model import audit_case
root=Path(sys.argv[1]);checks=collections.Counter();bad=[];context='batch'
def ck(name,condition):
    checks[name]+=1
    if not condition:bad.append({'scope':context,'check':name})
fixture=json.loads(Path('cases.json').read_text());a=json.loads(Path('CASE_ADMISSION.json').read_text());ck('independent exact one A PASS input SHA',a['status']=='PASS' and a['input_sha256']==hashlib.sha256(Path('cases.json').read_bytes()).hexdigest())
records,controls,resolve,by,raw=audit_raw(root,fixture,ck)
results=[]
for c in fixture['cases']:
    context=c['id'];start=len(bad);r=audit_case(records[c['id']],c,ck);r['id']=c['id'];r['status']='PASS' if start==len(bad) else 'FAIL';results.append(r)
context='batch'
nums=('predictions','correct_orders','false_definite','definite_abstain','actual_pair_correct','actual_work','valid_work','unknown_work','demo_work','held_work','held_valid','held_unknown','b0_correct','b0_unknown','b1_correct','b2_correct')
agg={d:{k:sum(r[k] for r in results if r['direction']==d) for k in nums} for d in ('forward','reverse')}
tot={k:sum(r[k] for r in results) for k in nums}
ck('actual exact held order 48/48 and no false definite/abstention',tot['predictions']==tot['correct_orders']==tot['actual_pair_correct']==48 and tot['false_definite']==tot['definite_abstain']==0 and all(agg[d]['correct_orders']==24 for d in agg))
ck('actual formal 24 completed two-step demos and 48 actual held pairs',tot['demo_work']==48 and tot['held_work']==96 and tot['actual_work']==144 and tot['valid_work']+tot['unknown_work']==144 and tot['held_valid']+tot['held_unknown']==96)
ck('exact unseen B0 honest unknown, privileged fixed B1 selective reverse fail, independent same-info B2',tot['b0_correct']==0 and tot['b0_unknown']==48 and tot['b1_correct']==36 and agg['forward']['b1_correct']==24 and agg['reverse']['b1_correct']==12 and tot['b2_correct']==48)
# Distinct real owner paths: teacher pair symbols identical but actual learned outputs differ.
paired=[]
byid={r['id']:r for r in results}
for i,c in enumerate(fixture['cases']):
    for q in fixture['cases'][i+1:]:
        if c['tokens']==q['tokens'] and (c['mapping'],c['direction'])!=(q['mapping'],q['direction']):paired.append((c['id'],q['id']))
ck('two disjoint independent same-token private groups with distinct actual learned rules',any(len(set(x+y))==4 for i,x in enumerate(paired) for y in paired[i+1:]))
# Independent control-specific gates appended below after actual wire integration.
from grade_controls import audit_controls
context='controls';audit_controls(records,controls,resolve,ck)
context='batch';ck('all formal cases complete and bounded at most eight actual controls',len(results)==8 and all(r['status']=='PASS' for r in results) and 1<=len(controls)<=8)
status='PASS' if not bad else 'FAIL';out={'status':status,'gate':'BOUNDED_DEMONSTRATION_GROUNDED_COMPOSITION' if status=='PASS' else 'NOT_PASS','checks':sum(checks.values()),'failed':len(bad),'failures':bad,'check_classes':dict(checks),'formal':tot,'direction':agg,'cases':results,'paired':paired,'raw':raw,'formal_first_mind':False,'actual_user':False}
(root/'grade.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n');print(json.dumps({'status':status,'checks':out['checks'],'failed':out['failed'],'formal':tot,'direction':agg,'failures':bad[:30]},ensure_ascii=False));sys.exit(0 if not bad else 1)
