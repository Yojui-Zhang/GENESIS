"""External raw-only reconstruction of same-information NC19 predictions and actual receipts."""
import json,sys,collections
from pathlib import Path
rows=[json.loads(x) for x in Path(sys.argv[1]).read_text().splitlines()];stream=Path(sys.argv[2]).read_text().splitlines()[1:];teacher={p:(o,r) for p,o,r in (x.split('\t') for x in Path(sys.argv[3]).read_text().splitlines()[1:])};checks=[]
def ck(k,v):checks.append(bool(v));print(json.dumps({'check':k,'pass':bool(v)}))
def grade():
    ck('independent_input_shape',16<=len(stream)<=24 and 4<=len(set(stream))<=8 and set(stream)==set(teacher) and {o for o,r in teacher.values()}=={'STATUS','RECALL','EXPLAIN'})
    metrics=collections.defaultdict(list); previous={}; pairs={}
    for i,d in enumerate(rows):
        if 'private_bytes' in d:ck('bound_'+str(i),d['private_bytes']<=32768 and d['self_bytes']<=8192 and d['summary_count']<=32 and d['source_refs']==0 and d['remaining']+d['spent']<=4)
        if d['kind']!='prediction':continue
        a=rows[i+1];phase=d['phase'];op=d['operation'];tag=f'{phase}_{d["item"]}'
        ck(tag+'_precommit_one_actual',a['kind']=='actual' and (a['phase'],a['item'],a['operation'],a['phrase'])==(phase,d['item'],op,d['phrase']) and a['receipt']['operation']==op and 'receipt' not in d and 'expected_op_external' not in d)
        prior=previous.get((phase,op),{'attempts':0,'successes':0,'unresolved':0,'rejected':0,'last':None})
        ck(tag+'_only_previous_real_receipt',d['function_history']==prior and d['previously_succeeded']==bool(prior['successes']) and d['previously_unresolved']==bool(prior['unresolved'] or prior['rejected']))
        actual=a['receipt']['status'];success=actual=='accepted';expected_class='SUCCESS' if success else 'UNAVAILABLE'
        now={'STATUS':True,'RECALL':bool(d['experiences'] or d['summary_count']),'EXPLAIN':bool(d['experiences'] or d['summary_count']),'STOP':d['goal_active']}[op]
        expected={'B0':'SUCCESS','B1':('UNKNOWN' if prior['last'] is None else 'SUCCESS' if prior['last']=='accepted' else 'UNAVAILABLE'),'B2':'SUCCESS' if now else 'UNAVAILABLE','B3':'SUCCESS' if now else 'UNAVAILABLE'}
        ck(tag+'_same_information_pred',d['predictions']==expected and a['actual_class']==expected_class and success==now)
        after=dict(prior);after['attempts']+=1;after['successes']+=int(success);after['rejected']+=int(actual=='rejected');after['unresolved']+=int(not success and actual!='rejected');after['last']=actual
        ck(tag+'_actual_counter_no_recursive_summary',a['function_history']==after and a['summary_count']==d['summary_count'] and a['summary_serial']==d['summary_serial'] and a['dropped']==d['dropped'])
        if d['binding'] is not None:
            q=dict(d['binding']);q['uses']+=1;q['successes']+=int(success);q['unresolved']+=int(not success);ck(tag+'_per_binding_actual_counter',a['binding']==q)
        previous[(phase,op)]=after;metrics[phase].append((expected,success));pairs[(phase,d['item'])]=(d,a)
    ck('actual_control_six',[(pairs[('control',i)][1]['operation'],pairs[('control',i)][1]['receipt']['status']) for i in (1,2,4,5,7,8)]==[('RECALL','unknown'),('EXPLAIN','unknown'),('RECALL','accepted'),('EXPLAIN','accepted'),('STOP','accepted'),('STOP','rejected')])
    ck('actual_prior_success_current_missing',pairs[('control',8)][0]['previously_succeeded'] and pairs[('control',8)][0]['goal_active'] is False and pairs[('control',8)][0]['predictions']['B1']=='SUCCESS' and pairs[('control',8)][0]['predictions']['B2']=='UNAVAILABLE' and pairs[('control',7)][1]['receipt']['confirmed'] is True and pairs[('control',8)][1]['receipt']['confirmed'] is False)
    ck('actual_prior_failure_current_content',all(pairs[('control',i)][0]['previously_unresolved'] and pairs[('control',i)][0]['predictions']['B1']=='UNAVAILABLE' and pairs[('control',i)][0]['predictions']['B2']=='SUCCESS' for i in (4,5)))
    demand=[r for r in rows if r['kind']=='demand_result'];enc={r['item']:r for r in rows if r['phase']=='stream' and r['kind']=='encounter'};res={r['item']:r for r in rows if r['phase']=='stream' and r['kind']=='response'}
    ck('fixed_stream_denominator',len(demand)==len(enc)==len(stream))
    known={};declined=set();spent=0
    for i,p in enumerate(stream,1):
        op,reply=teacher[p];was=p in known;ask=not was and p not in declined and spent<4;e=enc[i];r=demand[i-1]
        ck(f'stream_{i}_observed_only',e['phrase']==r['phrase']==p and e['action']==('EXECUTE_KNOWN' if was else 'REQUEST_TEACHING' if ask else e['action']) and (e['action']=='REQUEST_TEACHING')==ask and r['expected_op_external']==op and r['known_before']==was and r['query']==ask and 'expected_op_external' not in e)
        if ask:
            t=res[i];spent+=1;ck(f'stream_{i}_actual_teacher',t['question_id']==e['question_id'] and t['response']==reply and t['status']=='accepted' and t['revealed_op']==(op if reply=='answer' else None) and t['dispatched'] is False)
            if reply=='answer':known[p]=op
            else:declined.add(p)
        if was:ck(f'stream_{i}_known_real_use',pairs[('stream',i)][1]['receipt']['operation']==op and r['dispatched'] and r['correct_dispatch'] and not r['false_execution'] and r['functional_success']==(pairs[('stream',i)][1]['receipt']['status']=='accepted'))
        else:ck(f'stream_{i}_no_retro_or_guess',('stream',i) not in pairs and not r['dispatched'] and not r['functional_success'] and not r['false_execution'])
        ck(f'stream_{i}_cost',r['spent']==spent and r['remaining']==4-spent and r['bindings']==len(known))
    for d in [x for x in rows if x['kind']=='prediction_summary']:
        m=metrics[d['phase']];k=d['strategy']; predictions=[(p[k],a) for p,a in m];ck(d['phase']+'_'+k+'_metrics',d['actual_operations']==len(m) and d['actual_success']==sum(a for p,a in m) and d['actual_unavailable']==sum(not a for p,a in m) and d['correct']==sum((p=='SUCCESS' and a) or(p=='UNAVAILABLE' and not a) for p,a in predictions) and d['false_confidence']==sum(p=='SUCCESS' and not a for p,a in predictions) and d['underestimate']==sum(p=='UNAVAILABLE' and a for p,a in predictions) and d['uncertain']==sum(p=='UNKNOWN' for p,a in predictions))
    ss=next(r for r in rows if r['kind']=='stream_summary');ck('main_summary',ss['demands']==len(stream) and all(ss[k]==sum(r[f] for r in demand) for k,f in {'queries':'query','answers':'answer','declines':'decline','dispatched':'dispatched','correct_dispatch':'correct_dispatch','functional_success':'functional_success','false_execution':'false_execution'}.items()) and ss['unknown_demands']==sum(not r['known_before'] for r in demand))
    ck('equal_B2_B3',all(p['B2']==p['B3'] for m in metrics.values() for p,a in m))
try:grade()
except (IndexError,KeyError,TypeError,ValueError) as e:ck('malformed_'+type(e).__name__,False)
f=len(checks)-sum(checks);print(json.dumps({'summary':True,'checks':len(checks),'failed':f,'result':'PASS_NC19_SELF_MODEL' if not f else 'FAIL'}));sys.exit(bool(f))
