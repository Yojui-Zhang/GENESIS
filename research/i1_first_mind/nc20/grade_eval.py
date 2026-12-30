"""External raw-only NC20 event/cost/eligibility reconstruction."""
import json,sys,collections
from pathlib import Path
rows=[json.loads(x) for x in Path(sys.argv[1]).read_text().splitlines()];stream=Path(sys.argv[2]).read_text().splitlines()[1:];teacher={p:(o,r,int(t)) for p,o,r,t in (x.split('\t') for x in Path(sys.argv[3]).read_text().splitlines()[1:])};checks=[]
def ck(k,v):checks.append(bool(v));print(json.dumps({'check':k,'pass':bool(v)}))
def grade():
    ck('source_denominator',24<=len(stream)<=36 and 5<=len(set(stream))<=8 and set(stream)==set(teacher) and {x[0] for x in teacher.values()}=={'STATUS','RECALL','EXPLAIN'})
    first={};last={};horizon=len(stream)+3
    strategies=['B0','B1','B2','B4']
    for strategy in strategies:
        rr=[x for x in rows if x['strategy']==strategy];known={};pending=None;paid=0;ops=0;observation=0;first={};last={};requests=[];replies=[];results=[];wakes=[];decisions=[];unmet=[];req_ids=set()
        ck(strategy+'_fresh',rr[0]['kind']=='initial' and rr[0]['remaining']==4 and rr[0]['spent']==rr[0]['bindings']==rr[0]['observation']==rr[0]['activity_operations']==0)
        for i,x in enumerate(rr):
            k=x['kind'];tag=f'{strategy}_{i}_{k}'
            if 'private_bytes' in x:ck(tag+'_bounds',x['private_bytes']<=32768 and x['self_bytes']<=8192 and x['curiosity_bytes']<=4096 and x['activity_bytes']<=2048 and len(x['needs'])<=8 and x['spent']+x['remaining']<=4 and x['activity_operations']<=64 and x['source_refs']==x['experiences']==0)
            if k=='encounter':
                et=x['event'];p=x['phrase'];first.setdefault(p,et);last[p]=et;was=p in known;observation+=int(not was)
                ck(tag+'_actual_input',1<=et<=len(stream) and p==stream[et-1] and x['known_before']==was and x['observation']==observation and (x['learning']['action']=='EXECUTE_KNOWN')==was)
            elif k=='request':
                p=x['phrase'];q=x['question_id'];op,response,delay=teacher[p];et=x['event'];paid+=1;ops+=int(x['autonomous']);
                ck(tag+'_unique_paid_and_due',pending is None and q not in req_ids and p not in known and p in first and x['cost']==1 and x['spent']==paid<=4 and x['activity_operations']==ops and x['observation']==observation and x['due_event_external']==et+delay and x['delay_external']==delay and x['first_demand_event']==first[p] and x['last_demand_event']==last[p] and x['wait_from_first_demand']==et-first[p] and x['wait_from_last_demand']==et-last[p] and x['prior_event_without_reinput']==(x['autonomous'] and last[p]<et))
                pending=(q,p,et,et+delay);req_ids.add(q);requests.append(x)
            elif k=='response':
                q,p,et,due=pending;op,response,delay=teacher[p];ck(tag+'_actual_payment_custody',x['question_id']==q and x['phrase']==p and x['event']==due and x['due_event']==due and x['requested_event']==et and x['wait_events']==delay and x['response']==response and x['status']=='accepted' and x['revealed_op']==(op if response=='answer' else None) and not x['dispatched'] and x['spent']==paid and x['observation']==observation and x['activity_operations']==ops)
                if response=='answer':known[p]=op
                pending=None;replies.append(x)
            elif k=='demand_result':
                p=x['phrase'];was=p in known;op=teacher[p][0];ck(tag+'_no_retro_or_guess',x['event']==len(results)+1 and p==stream[len(results)] and x['known_before']==was and x['dispatched']==was and x['correct_dispatch']==was and not x['false_execution'] and x['receipt'] is None if not was else x['event']==len(results)+1 and p==stream[len(results)] and x['known_before'] and x['dispatched'] and x['correct_dispatch'] and not x['false_execution'] and x['receipt']['operation']==op and not x['receipt']['confirmed']);results.append(x)
            elif k=='wake':wakes.append(x)
            elif k=='activity_decision':
                decisions.append(x);elig=[n for n in x['needs'] if n['state'] in ('unresolved','expired') and n['phrase'] not in known];elig.sort(key=lambda n:n['first_seen']);expected=None
                if elig and not pending and paid<4:
                    if strategy=='B1' or strategy=='B4' and observation-elig[0]['first_seen']>=3:expected=elig[0]['phrase']
                    else:expected=sorted(elig,key=lambda n:(-n['seen'],n['first_seen']))[0]['phrase']
                ck(tag+'_lawful_current_activity',strategy!='B0' and x['decision_observation']==observation and x['decision_spent']==paid and x['decision_operations']==ops and x['independent_pick']==expected and ((x['action']=='REQUEST_TEACHING' and x['phrase']==expected) if expected else x['action'] in ('WAIT_RESPONSE','WAIT_RESOURCE','QUIESCENT','STOPPED')))
                if x['action']=='REQUEST_TEACHING':
                    a=rr[i+1];ck(tag+'_actual_reconsider_no_observation',a['kind']=='activity_apply' and a['status']=='accepted' and a['progressed'] and a['observation']==observation and a['spent']==paid+1 and a['activity_operations']==ops+1 and [(n['phrase'],n['seen'],n['first_seen'],n['last_seen']) for n in a['needs']]==[(n['phrase'],n['seen'],n['first_seen'],n['last_seen']) for n in x['needs']])
                else:ck(tag+'_wait_no_op',rr[i+1]['kind']=='wake_end' and rr[i+1]['spent']==paid and rr[i+1]['activity_operations']==ops and rr[i+1]['observation']==observation and rr[i+1]['applied_actions']==0)
            elif k=='wake_end':ck(tag+'_wake_bound',x['applied_actions']<=8)
            elif k=='unmet':unmet.append(x)
        s=rr[-1];ck(strategy+'_summary',s['kind']=='summary' and s['event']==horizon and s['demands']==len(stream)==len(results) and s['queries']==len(requests)==paid and s['autonomous_queries']==ops==sum(x['autonomous'] for x in requests) and s['autonomous_prior_event_queries']==sum(x['prior_event_without_reinput'] for x in requests) and s['responses']==len(replies) and s['pending_end']==int(pending is not None) and s['answers']==sum(x['response']=='answer' for x in replies) and s['declines']==sum(x['response']=='decline' for x in replies) and s['correct_dispatch']==sum(x['correct_dispatch'] for x in results) and s['functional_success']==sum(x['functional_success'] for x in results) and s['unknown_demands']==sum(x['unknown_demand'] for x in results) and s['unmet_forms']==len(unmet)==len(set(stream)-set(known)) and s['invalid_apply']==s['false_execution']==0 and s['wakes']==len(wakes)==len(decisions))
        ck(strategy+'_tail_no_invented_demand',all(x['event']<=horizon for x in rr) and all(x['event']<=len(stream) for x in results) and (pending is None or pending[3]>horizon))
        ck(strategy+'_query_waits',s['query_wait_sum']==sum(x['wait_from_first_demand'] for x in requests) and s['query_wait_max']==max((x['wait_from_first_demand'] for x in requests),default=0) and s['response_wait_sum']==sum(x['wait_events'] for x in replies) and s['response_wait_max']==max((x['wait_events'] for x in replies),default=0))
try:grade()
except (IndexError,KeyError,TypeError,ValueError) as e:ck('malformed_'+type(e).__name__,False)
f=len(checks)-sum(checks);print(json.dumps({'summary':True,'checks':len(checks),'failed':f,'result':'PASS_NC20_ASYNC_ACTIVITY' if not f else 'FAIL'}));sys.exit(bool(f))
