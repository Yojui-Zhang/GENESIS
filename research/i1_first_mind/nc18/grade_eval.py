"""External reconstruction of finite NC18 demand stream from saved evaluation JSONL only."""
import json,sys,collections
from pathlib import Path
rows=[json.loads(s) for s in Path(sys.argv[1]).read_text().splitlines()]
stream=Path(sys.argv[2]).read_text().splitlines()[1:]
teacher={p:(o,r) for p,o,r in (s.split('\t') for s in Path(sys.argv[3]).read_text().splitlines()[1:])}; checks=[]
def ck(k,v):checks.append(bool(v));print(json.dumps({'check':k,'pass':bool(v)}))
def grade():
    ck('frozen_stream_shape',24<=len(stream)<=36 and len(set(stream))<=12 and set(stream)==set(teacher) and {o for o,r in teacher.values()}=={'STATUS','RECALL','EXPLAIN'})
    cursor=0; sums={}; decisions={}
    for b in range(5):
        name='B'+str(b); budget=4;spent=0; known={};needs={};first={};answered={};resolved=set(); ids=set(); results=[]; maxprivate=0;maxcur=0;actions=[]
        initial=rows[cursor];cursor+=1
        ck(name+'_empty',initial['kind']=='initial' and initial['strategy']==name and initial['remaining']==4 and initial['spent']==0 and initial['bindings']==initial['needs']==initial['source_refs']==initial['experiences']==0)
        maxprivate=max(maxprivate,initial['private_bytes']);maxcur=max(maxcur,initial['curiosity_bytes'])
        for i,p in enumerate(stream,1):
            tag=f'{name}_{i}';op,rsp=teacher[p];first.setdefault(p,i); wasknown=p in known
            if not wasknown and (p in needs or len(needs)<8):
                seen,state=needs.get(p,(0,'unresolved'));needs[p]=(seen+1,state)
            else:seen=0;state='unavailable'
            seen=needs.get(p,(0,''))[0] if not wasknown else 0;state=needs.get(p,(0,'unavailable'))[1] if not wasknown else 'known'
            q=not wasknown and budget>0 and state=='unresolved' and (b==1 or b==2 and seen>=2 or b>=3 and (budget>2 or seen>=2))
            before=budget;budget-=int(q);spent+=int(q)
            d=rows[cursor];cursor+=1;actions.append(d['action'])
            ck(tag+'_decision',d['kind']=='decision' and d['strategy']==name and d['demand']==i and d['phrase']==p and d['known_before']==wasknown and d['direct_request']==q and (d['action']=='REQUEST_TEACHING')==q and (d['action']=='EXECUTE_KNOWN')==wasknown and d['budget_before']==before and d['budget_after_decision']==budget and d['spent']==spent and 'expected_op_external' not in d and 'revealed_op' not in d)
            maxprivate=max(maxprivate,d['private_bytes']);maxcur=max(maxcur,d['curiosity_bytes'])
            if q:
                qid=d['question_id'];ck(tag+'_actual_pending',qid and qid not in ids and d['pending_id']==qid and d['seen']==seen);ids.add(qid)
                rep=rows[cursor];cursor+=1;ck(tag+'_response_only_after_request',rep['kind']=='response' and rep['strategy']==name and rep['demand']==i and rep['question_id']==qid and rep['response']==rsp and rep['status']=='accepted' and rep['revealed_op']==(op if rsp=='answer' else None) and rep['functional_dispatch'] is False and rep['spent']==spent and rep['remaining']==budget and not rep['pending_id'])
                if rsp=='answer':known[p]=op;answered[p]=i;del needs[p]
                else:needs[p]=(seen,'declined')
                maxprivate=max(maxprivate,rep['private_bytes']);maxcur=max(maxcur,rep['curiosity_bytes'])
            out=rows[cursor];cursor+=1;results.append(out)
            success=wasknown and op=='STATUS';unknown=wasknown and op!='STATUS'
            firstresolve=wasknown and p not in resolved
            if wasknown:resolved.add(p)
            ck(tag+'_actual_result',out['kind']=='result' and out['strategy']==name and out['demand']==i and out['phrase']==p and out['expected_op_external']==op and out['known_before']==wasknown and out['unknown_demand']==(not wasknown) and out['query']==q and out['answer']==(q and rsp=='answer') and out['decline']==(q and rsp=='decline') and out['dispatched']==wasknown and out['correct_dispatch']==wasknown and out['functional_success']==success and out['functional_unknown']==unknown and not out['functional_other'] and not out['false_execution'] and out['first_resolved_form']==firstresolve)
            rec=out['receipt'];ck(tag+'_no_retroexecution', (rec is None if not wasknown else rec['operation']==op and rec['status']==('accepted' if success else 'unknown') and rec['cost']==0 and not rec['confirmed'] and not rec['source_id']) and out['lag_from_first']==(i-first[p] if wasknown else None) and out['lag_from_answer']==(i-answered[p] if wasknown else None))
            ck(tag+'_state_cost',out['bindings']==len(known) and out['needs']==len(needs) and out['spent']==spent and out['remaining']==budget and out['experiences']==out['source_refs']==0 and out['private_bytes']<=32768 and out['curiosity_bytes']<=4096)
            maxprivate=max(maxprivate,out['private_bytes']);maxcur=max(maxcur,out['curiosity_bytes'])
        sums[name]=(results,maxprivate,maxcur,budget,spent,len(known),len(needs));decisions[name]=actions
    for b in range(5):
        n='B'+str(b);a,m,c,rem,spent,k,needs=sums[n];s=rows[cursor];cursor+=1
        mapping={'unknown_demands':'unknown_demand','queries':'query','answers':'answer','declines':'decline','correct_dispatch':'correct_dispatch','functional_success':'functional_success','functional_unknown':'functional_unknown','functional_other':'functional_other','false_execution':'false_execution','first_resolved_forms':'first_resolved_form'}
        ck(n+'_aggregate',s['kind']=='summary' and s['strategy']==n and s['demands']==len(stream) and all(s[t]==sum(v[f] for v in a) for t,f in mapping.items()) and s['first_encounter_lag_sum']==sum(v['lag_from_first'] for v in a if v['first_resolved_form']) and s['first_answer_lag_sum']==sum(v['lag_from_answer'] for v in a if v['first_resolved_form']) and s['max_private']==m and s['max_curiosity']==c and s['remaining']==rem and s['spent']==spent and s['known_bindings']==k and s['retained_needs']==needs)
    x=rows[cursor];cursor+=1;cnt=collections.Counter(stream);upper=sum(sorted((n-1 for p,n in cnt.items() if teacher[p][1]=='answer'),reverse=True)[:4]);ck('external_hindsight_only',x['kind']=='external_bound' and x['relaxed_correct_dispatch_upper_bound']==upper and x['demand_denominator']==len(stream) and x['hindsight_only'] and not x['candidate_input'])
    ck('same_information_B3_B4',decisions['B3']==decisions['B4'])
    ck('no_extra_rows',cursor==len(rows))
try:grade()
except (IndexError,KeyError,TypeError,ValueError) as e:ck('malformed_'+type(e).__name__,False)
f=len(checks)-sum(checks);print(json.dumps({'summary':True,'checks':len(checks),'failed':f,'result':'PASS_NC18_BOUNDED_EVAL' if not f else 'FAIL'}));sys.exit(bool(f))
