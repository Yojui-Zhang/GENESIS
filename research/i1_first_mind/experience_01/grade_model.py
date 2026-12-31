"""Independent EXPERIENCE-01 raw-state reconstruction, no runtime/ledger/model import or I/O.
Only the resolved actual commands, native receipt events and result snapshots are inputs.
"""
from collections import Counter
from itertools import permutations,product
import copy

OPS=('STATUS','RECALL','EXPLAIN')
FAMILY=tuple(product(permutations(OPS),('forward','reverse')))
CAPS={'max_slots':24,'max_arrivals':48,'queue_cap':6,'max_demo_pairs':12,'ledger_cap':8,'max_proposals':9,'native_lifetime_grant':16,'native_remaining':4,'native_activity_operations':64,'session_total_grant':4,'max_available_grant_per_owner':1,'effective_grant':0,'own_bytes':32768,'management_bytes':8192,'additional_private_bytes':2048,'shared_bytes':2048}
EVENTS=('arrival_commit','observation_receipt','decision_commit','step_receipt','expiry_receipt')

def interpret(mapping,direction,pair):
    seq=tuple(mapping[i] for i in pair)
    return seq if direction=='forward' else seq[::-1]
def consensus(cands,pair):
    seqs={interpret(m,d,pair) for _,(m,d) in cands}
    if not seqs:return 'CONTRADICTION',None
    if len(seqs)>1:return 'UNKNOWN',None
    return 'KNOWN',list(next(iter(seqs)))
def historical(mask,demos):
    return 'UNKNOWN' if not demos else 'CONTRADICTION' if not mask else 'CONFIRMED' if mask&(mask-1)==0 else 'PARTIAL'
def exact(x,y):
    if type(x)!=type(y):return False
    if isinstance(x,dict):return x.keys()==y.keys() and all(exact(v,y[k]) for k,v in x.items())
    if isinstance(x,list):return len(x)==len(y) and all(exact(a,b) for a,b in zip(x,y))
    return x==y

def audit_case(records,case_or_context,ck):
    """One independent owner, formal or control. Actual `(send,events,result)` tuples.
    External teacher map checks the actual commands only; hypothesis inputs
    come solely from real admitted receipt operation orders. All comparisons
    are against the independent state below, never prior driver/grader outputs.
    """
    case=case_or_context or {};first=records[0][0];owner,epoch,*names=first[1:];names=tuple(names)
    scenario=case.get('scenario','');formal=scenario in ('unique','partial','ordered_history','contradiction','stale_correction')
    C=ck;C('one actual declared owner and opaque token setup',len(first)==6 and first[0]=='create' and owner in ('A','B','test') and len(set(names))==3 and (not case.get('owner') or owner==case['owner']) and (not case.get('epoch') or epoch==case['epoch']) and (not case.get('tokens') or list(names)==case['tokens']))
    cands=list(enumerate(FAMILY));observed={};ledger=[];props={};bindings=[];generation=0;demos=0;slot=arrivals=0;valid_ids=set();native_corrections=[];active=False;created=False;prev=None;pid=None
    m=Counter();query_status=Counter();query_rows=[];demo_pairs=[];work_rows=[];corrections=[];prediction_rows=[];peak_native_own=peak_own=peak_management=peak_additional=peak_shared=0
    def mask():return sum(1<<i for i,_ in cands)
    def latest(kind):return next((x['id'] for x in reversed(ledger) if x['kind']==kind),None)
    def invalidated():return any(r['kind']=='CORRECTION' for r in ledger)
    def primitive_unique(op):return sum(b['op']==op for b in bindings)==1
    def binding_scope():return all(primitive_unique(op) for op in OPS)
    def authority():return bool(demos and cands and not invalidated() and binding_scope())
    def owner_event(z,role,part,t):C('actual native event exact owner/epoch/role/part/slot',z['owner']==owner and z['context']==epoch and z['role']==role and z['part']==part and z['slot']==t)
    def refresh_props():
        for p in props.values():
            p['current']=not p['used'] and authority() and p['generation']==generation
    def audit_state(s):
        nonlocal peak_native_own,peak_own,peak_management,peak_additional,peak_shared
        if not created:C('no fabricated native owner',s is None);return
        C('actual owner, epoch, activation matches completely local state',s['owner']==owner and s['context']==epoch and s['active']==active)
        C('actual closed native work chronology and own masks',s['slot']==slot<=24 and s['arrivals']==arrivals<=48 and slot==arrivals and s['queue_count']==0 and s['memory_clock']==slot and s['known_mask']==s['attempted_mask']==(1<<arrivals)-1 and s['valid_mask']==sum(1<<(i-1) for i in valid_ids) and s['expired_mask']==0)
        q=s['resource'];C('no resource, unknown observations, source/world or confirmed effects',q['renewable'] and q['enabled'] and q['epoch']==epoch and q['total_granted']==q['remaining']==q['spent']==q['serial']==q['observation']==s['activity_operations']==0 and not q['pending_id'] and not q['pending_phrase'] and s['experience_count']==s['belief_count']==s['sequence']==s['evidence_order']==0 and not s['native_pending_effect'] and not s['goal_active'])
        C('ordinary canonical native learning summary only actual correction, no research query synthesis',s['autobio_count']==s['autobio_serial']==len(native_corrections))
        C('exact independent candidate set/count/generation and genuine complete demo count',s['candidate_mask']==mask() and s['candidate_count']==len(cands) and s['demonstration_count']==demos and s['contradiction']==(not cands) and s['generation']==generation)
        C('exact actual native binding/memory order/outcome counters',exact(s['bindings'],bindings))
        C('exact immutable full retained own typed learning records (no hidden drop or rewrite)',s['ledger_count']==len(ledger)<=8 and s['ledger_dropped']==0 and s['ledger_invalidated']==invalidated() and exact(s['ledger'],ledger))
        refresh_props();C('exact actual frozen proposal custody and stale generation',s['proposal_count']==len(props)<=9 and exact(s['proposals'],list(props.values())))
        C('actual total own/additional/private/caps measured within contract',exact(s['caps'],CAPS) and 0<s['learner_bytes'] and 0<s['ledger_bytes']<=1024 and 0<s['proposal_bytes'] and s['learner_bytes']+s['ledger_bytes']+s['proposal_bytes']<=s['additional_private_bytes']<=2048 and 0<s['own_bytes'] and s['total_own_bytes']==s['own_bytes']+s['additional_private_bytes']<=32768 and 0<s['management_bytes']<=8192 and s['shared_bytes']==0)
        peak_native_own=max(peak_native_own,s['own_bytes']);peak_own=max(peak_own,s['total_own_bytes']);peak_management=max(peak_management,s['management_bytes']);peak_additional=max(peak_additional,s['additional_private_bytes']);peak_shared=max(peak_shared,s['shared_bytes'])
    def primitive(group,role,part,phrase):
        nonlocal slot,arrivals
        C('actual primitive event group exact prospective order',[x['kind'] for x in group]==list(EVENTS));a,o,d,r,x=group;t=slot+1;uid=arrivals+1
        for z in group:owner_event(z,role,part,t)
        b=next((x for x in bindings if x['phrase']==phrase),None);op=b['op'];C('lawful exact current actor mapping/arrival commit',active and b is not None and t<=24 and uid<=48 and a['event_id']==uid and a['phrase']==phrase and a['op']==op and a['binding_index']==b['index'])
        n=o['native'];C('actual exact known own observation, no invented learning or spend',o['status']=='accepted' and o['event_id']==uid and o['phrase']==phrase and o['known'] and o['op']==op and o['due']==t+2 and n['action']=='EXECUTE_KNOWN' and n['phrase']==phrase and n['seen']==n['budget_before']==n['budget_after']==0 and not n['question_id'])
        v=d['view'];C('actual current exact queued primitive committed before execution',d['action']=='WORK' and v['slot']==t and v['work_legal'] and not v['teach_legal'] and v['work']=={'id':uid,'arrived':t,'due':t+2,'phrase':phrase,'op':op} and v['queue_count']==1 and v['due_now']==0 and v['recent_count']==0 and not v['teach_phrase'] and v['remaining']==v['spent']==0)
        f=r['functional'];out=f['status'];C('actual native primitive attempt receipt never fabricated successful effect',r['accepted'] and r['work_id']==uid and r['action']=='WORK' and r['op']==op and r['phrase']==phrase and r['binding_index']==b['index'] and f['operation']==op and out in ('accepted','unknown') and f['cost']==0 and not f['confirmed'] and not f['source_id'] and not f['handle'] and not r['learning']['question_id'] and all(not f[k] for k in ('before_status','before_value','after_status','after_value')) and x['expired']==[])
        # Demo evidence is research-local, never native canonical history.
        # Only a real accepted correction supplies the genuine native summary.
        expected='accepted' if op=='STATUS' or native_corrections else 'unknown';C('native honest functional result separate from typed learning evidence',out==expected and r['valid_work']==(out=='accepted'))
        if op in ('RECALL','EXPLAIN'):
            if not native_corrections:C('native missing own history receipt is truthful UNKNOWN','no ' in f['detail'].lower())
            else:
                last=native_corrections[-1];C('native accepted recall/explain only from actual correction summary',f'learning_serial={last["summary_serial"]}' in f['detail'] and 'CORRECTION' in f['detail'] and last['phrase'] in f['detail'] and 'not confirmed effect' in f['detail'])
        slot=t;arrivals=uid;b['uses']+=1;b['last_used']=slot;m['steps']+=1;m['valid_work' if out=='accepted' else 'unknown_work']+=1
        if out=='accepted':valid_ids.add(uid);b['successes']+=1
        else:b['unresolved']+=1
        if role=='work':m['b0_accepted' if out=='accepted' else 'b0_unknown']+=1
        p={'work_id':uid,'slot':slot,'binding_index':b['index'],'op':op,'functional_status':out.upper(),'valid_work':out=='accepted'}
        work_rows.append(dict(p,role=role,phrase=phrase,native_status=out));return p
    def make_record(kind,transition,before,after,actual=None,pair=None,correction=None):
        return {'id':len(ledger)+1,'owner':owner,'context':epoch,'kind':kind,'transition':transition,'token1_id':pair[0] if pair is not None else None,'token2_id':pair[1] if pair is not None else None,'token1':names[pair[0]] if pair is not None else None,'token2':names[pair[1]] if pair is not None else None,'actual':actual or [],'mask_before':before,'mask_after':after,'generation_before':generation,'generation_after':generation+1,'observed_slot':slot,'observed_arrivals':arrivals,'correction':correction}
    def admit_record(ev,record,role):
        C('actual record only emitted after real native source update',ev['kind']=='experience_recorded');owner_event(ev,role,0,slot)
        C('actual complete immutable own evidence matches independent receipt-derived record',exact(ev['record'],record));ledger.append(record);m[record['transition']]+=1;m[record['kind']+'_records']+=1
    for sent,ev,res in records:
        name=sent[0];status=res['status'];state=res['state'];m['commands']+=1
        C('actual once-only native command sentinel, same PID',res['command']==name and type(res['steps']) is int and 0<=res['steps']<=2 and status in ('accepted','rejected') and (pid is None or res['pid']==pid));pid=res['pid']
        if name not in ('work','demo','demo_partial','confirm'):C('read/control command must not consume native activity',res['steps']==0)
        if status=='rejected':
            m['rejected']+=1;C('actual refusal zero mutation or primitive dispatch',exact(state,prev) and res['steps']==0 and not any(z['kind'] in EVENTS for z in ev))
        if name=='create':
            C('actual first explicit independent blank owner',not created and status=='accepted' and not ev and sent==['create',owner,epoch,*names]);created=True
        elif name in ('teach','correct') and status=='accepted':
            p,op=sent[1:];C('explicit actual passive mapping authority',op in OPS and len(sent)==3 and [z['kind'] for z in ev]==(['teach_commit','teach_receipt'] if name=='teach' else ['teach_commit','teach_receipt','experience_recorded']))
            for z in ev[:2]:owner_event(z,name,0,slot);C('actual exact mapping intent/receipt',z['operation']==name and z['phrase']==p and z['op']==op)
            C('actual accepted native mapping receipt',ev[1]['status']=='accepted');before=next((b for b in bindings if b['phrase']==p),None)
            if name=='teach':
                C('actual direct setup teach not implicit opaque mapping',before is None and len(bindings)<12 and (not case.get('phrases') or (len(bindings)<3 and p==case['phrases'][len(bindings)] and op==OPS[len(bindings)])))
                bindings.append({'index':len(bindings),'phrase':p,'op':op,'uses':0,'successes':0,'unresolved':0,'last_used':0})
            else:
                C('actual accepted correction different current op and record capacity',before is not None and before['op']!=op and len(ledger)<8)
                old=before['op'];cc={'binding_index':before['index'],'old_op':old,'new_op':op,'summary_serial':len(native_corrections)+1}
                native_corrections.append(dict(cc,phrase=p));before.update(op=op,uses=0,successes=0,unresolved=0)
                record=make_record('CORRECTION','CORRECTION',mask(),mask(),correction=cc);admit_record(ev[-1],record,'correct');corrections.append(record);m['corrections']+=1
            generation+=1
        elif name=='resume':
            C('explicit resume only blank/paused current owner',status=='accepted' and not active and not ev);active=True
        elif name=='work' and status=='accepted':
            C('actual canonical native B0 work is one explicit current exact passive phrase',res['steps']==1 and len(ev)==5);primitive(ev,'work',1,sent[1])
        elif name in ('demo','demo_partial'):
            if status=='rejected':
                C('bounded ledger refuses ninth complete event prior to actual activity',name=='demo' and len(ledger)==8 and not ev);m['capacity_refusals']+=1
            else:
                n=2 if name=='demo' else 1;pair=(names.index(sent[1]),names.index(sent[2]));pairname=''.join('XYZ'[i] for i in pair)
                C('actual complete or deliberately partial receipt denominator',res['steps']==n and len(ev)==5*n+1+(n==2) and ev[5*n]['kind']=='demo_receipt' and (n==1 or len(ledger)<8))
                actual=[primitive(ev[5*i:5*i+5],name,i+1,sent[3+i]) for i in range(n)];seq=tuple(x['op'] for x in actual);dr=ev[5*n];owner_event(dr,name,0,slot)
                C('actual complete/partial operation order and no fabricated admission',dr['complete']==(n==2) and dr['admitted']==(n==2) and dr['sequence']==list(seq) and [dr['token1'],dr['token2']]==list(sent[1:3]))
                if n==2:
                    if formal and case.get('demo_order'):
                        C('actual formal demo prescribed identity/order, teacher map never learner input',demos<len(case['demo_order']) and pairname==case['demo_order'][demos]);wanted=interpret(case['mapping'],case['direction'],pair)
                        if scenario=='contradiction' and demos==1:wanted=wanted[::-1]
                        C('actual conducted native demonstration matches prospective external operator sequence',seq==wanted)
                    before=mask();cands=[(i,(mp,d)) for i,(mp,d) in cands if interpret(mp,d,pair)==seq];after=mask()
                    transition='UNCHANGED' if before==after else 'CONTRADICTION' if after==0 else 'FIRST_UNIQUE' if after&(after-1)==0 and before&(before-1)!=0 else 'REDUCED'
                    record=make_record('DEMO',transition,before,after,actual=actual,pair=pair);admit_record(ev[-1],record,'demo');generation+=1;demos+=1;demo_pairs.append(pairname)
                    if pair not in observed:observed[pair]=list(seq)
                    elif observed[pair]!=list(seq):observed[pair]=None
                    C('actual resulting demo ID, masks and count from real own receipts',dr['evidence_id']==record['id'] and dr['candidates']==len(cands) and dr['demonstrations']==demos)
                else:
                    m['incomplete']+=1;C('incomplete actual attempt does not narrow candidates or add claimed learning',dr['evidence_id'] is None and dr['candidates']==len(cands) and dr['demonstrations']==demos)
        elif name in ('recall','explain'):
            C('one and only actual scoped read-only structured query receipt',[z['kind'] for z in ev]==['experience_receipt'] and exact(state,prev));q=ev[0];owner_event(q,name,0,slot)
            recall=name=='recall';present=recall and len(sent)==3;legal=not present or sent[2] in tuple(str(i) for i in range(1,9));requested=int(sent[2]) if present and legal else None;authorized=sent[1]==owner and legal
            selected=None;factual='UNKNOWN';qstatus='REJECTED';evidence=[];last_demo=None;last_correction=None
            if authorized:
                last_demo=latest('DEMO');last_correction=latest('CORRECTION')
                if recall:
                    want=requested if present else len(ledger)
                    if 1<=want<=len(ledger):
                        selected=ledger[want-1];factual=historical(selected['mask_after'],any(r['kind']=='DEMO' for r in ledger[:want]));qstatus='CONFIRMED';evidence=[selected]
                    else:qstatus='UNKNOWN'
                else:
                    factual=historical(mask(),bool(demos));qstatus='INVALIDATED' if demos and (invalidated() or not binding_scope()) else factual;evidence=list(ledger)
            expected={'query':name.upper(),'requested_owner':sent[1],'requested_sequence':requested,'status':qstatus,'historical_status':factual,'authority_current':authorized and authority(),'candidate_mask':mask() if authorized else None,'candidate_count':len(cands) if authorized else None,'ledger_count':len(ledger) if authorized else None,'ledger_dropped':0 if authorized else None,'last_demo_id':last_demo,'last_correction_id':last_correction,'record':selected,'evidence':evidence}
            actual={k:v for k,v in q.items() if k not in ('kind','command_id','pid','owner','context','role','part','slot')};correct=exact(actual,expected) and status==('accepted' if authorized else 'rejected')
            C('actual scoped recall/explain exact typed current or historical evidence; wrong/missing never fabricate',correct)
            # B1 receives latest retained record only, plus actual current
            # scope/count. It can honestly report current status and latest
            # witness, but cannot reconstruct earlier record/complete chain.
            # B2 direct all-retained raw evidence and B3 typed ledger same info.
            b1_exact=not authorized or not evidence or (len(evidence)==1 and bool(ledger) and evidence[0]['id']==ledger[-1]['id'])
            m['b1_exact']+=int(b1_exact);m['b2_exact']+=1;m['b3_exact']+=int(correct);m['query_count']+=1;query_status[q['status']]+=1
            # Primary history-completeness denominator: authorized EXPLAIN
            # queries only; recall/missing/foreign kept separate.
            if authorized and not recall:
                m['explain_count']+=1;m['explain_b1_exact']+=int(b1_exact);m['explain_b2_exact']+=1;m['explain_b3_exact']+=int(correct)
                if len(evidence)>1:m['explain_multi_record']+=1
            elif authorized and recall:
                m['recall_count']+=1;m['recall_b1_exact']+=int(b1_exact);m['recall_b2_exact']+=1;m['recall_b3_exact']+=int(correct)
                if selected is None:m['missing_recall']+=1
            else:
                m['unauthorized_query_count']+=1
                if sent[1]!=owner:m['foreign_query_refusal']+=1
                elif not legal:m['invalid_sequence_refusal']+=1
            if recall and selected is not None:m['actual_recall']+=1
            if recall and selected is not None and selected['id']<len(ledger):m['historical_recall']+=1
            if not authorized:m['query_rejected']+=1
            query_rows.append({'command_id':res['command_id'],'query':name.upper(),'requested_owner':sent[1],'requested_sequence':requested,'actual_status':q['status'],'expected_status':qstatus,'historical_status':factual,'authority_current':expected['authority_current'],'record_id':selected['id'] if selected else None,'evidence_ids':[x['id'] for x in evidence],'b1_exact':b1_exact,'b2_exact':True,'b3_exact':correct,'actual':actual})
        elif name=='propose':
            C('pure actual proposal never executes',[q['kind'] for q in ev]==['prediction']);q=ev[0];owner_event(q,'propose',0,slot)
            pair=(names.index(sent[1]),names.index(sent[2]));hist_status,hist_seq=consensus(cands,pair);stale=invalidated() or (demos>0 and not binding_scope());ps='INVALIDATED' if stale else hist_status;pseq=None if stale else hist_seq
            exact_seq=observed.get(pair);b0='UNKNOWN' if pair not in observed else 'CONTRADICTION' if exact_seq is None else 'KNOWN'
            pid2=None;available=bool(authority() and hist_seq is not None and all(primitive_unique(op) for op in hist_seq) and len(props)<9)
            if not stale and available:
                pid2='P'+str(len(props)+1);props[pid2]={'id':pid2,'generation':generation,'token1':sent[1],'token2':sent[2],'sequence':hist_seq,'used':False,'current':True}
            C('current proposal exactly actual independent finite history and stale authority separated',q['status']==ps and q['sequence']==pseq and q['historical_status']==hist_status and q['historical_sequence']==hist_seq and q['authority_current']==authority() and q['b0_status']==b0 and q['b0_sequence']==exact_seq and q['candidates']==len(cands) and q['arrivals']==arrivals and q['proposal_id']==pid2 and [q['token1'],q['token2']]==sent[1:3] and status==('rejected' if stale or (hist_status=='KNOWN' and not available) else 'accepted'))
            prediction_rows.append(dict(q));m['proposals']+=1
        elif name=='confirm':
            # Study specifies stale-confirm refusal only; no held-48 rerun.
            C('actual old proposal invalidated by accepted correction, no stale dispatch',status=='rejected' and sent[1] in props and (invalidated() or props[sent[1]]['generation']!=generation) and not ev);m['stale_confirm_refusal']+=1
        elif name in ('inspect','exit'):
            C('actual ordinary read-only inspect/explicit exit exact unchanged',status=='accepted' and not ev and exact(state,prev))
        else:C('unexpected unsupported native activity or rejected legitimate source',False)
        audit_state(state);prev=state
    if formal:
        C('actual formal demonstration order denominator matches frozen external schedule',demo_pairs==case.get('demo_order') and len(corrections)==int(scenario=='stale_correction') and m['incomplete']==0 and m['stale_confirm_refusal']==int(scenario=='stale_correction'))
        C('actual formal native baseline before/after retained-source comparison exists',m['b0_accepted']+m['b0_unknown']>=4 and m['b0_unknown']>=4)
        C('actual repeated read-only query receipts, historical first and proper blank unknown preserved',m['query_count']>=7 and query_status['UNKNOWN']>=2 and m['actual_recall']>=2)
        if scenario=='partial':C('actual one demo and genuinely uncertain finite ability',demos==1 and len(cands)==2)
        elif scenario=='contradiction':C('actual conflicting two complete receipt orders yield sticky zero',demos==2 and not cands and any(r['transition']=='CONTRADICTION' for r in ledger))
        else:C('actual three lawful demos identify final unique finite capability',demos==3 and len(cands)==1 and any(r['transition']=='UNCHANGED' for r in ledger))
        if scenario=='stale_correction':C('actual invalidated query and zero stale execution, old typed records retained',invalidated() and query_status['INVALIDATED']>0 and m['historical_recall']>0)
    C('actual bounded native receipt aggregate',m['steps']==slot==m['valid_work']+m['unknown_work'] and len(ledger)==demos+len(corrections) and m['query_count']==sum(query_status.values()))
    out={k:m[k] for k in ('commands','steps','valid_work','unknown_work','query_count','b0_accepted','b0_unknown','b1_exact','b2_exact','b3_exact','incomplete','corrections','capacity_refusals','actual_recall','historical_recall','query_rejected','stale_confirm_refusal','explain_count','explain_b1_exact','explain_b2_exact','explain_b3_exact','explain_multi_record','recall_count','recall_b1_exact','recall_b2_exact','recall_b3_exact','missing_recall','unauthorized_query_count','foreign_query_refusal','invalid_sequence_refusal')}
    return dict(out,expected_native_work_unavailable=sum(not any(b['op']==op for b in bindings) for op in ('RECALL','EXPLAIN')) if scenario=='stale_correction' else 0,retained=len(ledger),dropped=0,admitted_demos=demos,candidate_mask=mask(),candidate_count=len(cands),ledger_invalidated=invalidated(),query_statuses=dict(query_status),query_rows=query_rows,ledger=copy.deepcopy(ledger),work_rows=work_rows,prediction_rows=prediction_rows,final_state=prev,metrics=dict(m),peak_native_own=peak_native_own,peak_own=peak_own,peak_management=peak_management,peak_additional=peak_additional,peak_shared=peak_shared)
