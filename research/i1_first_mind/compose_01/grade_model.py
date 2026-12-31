"""Independent COMPOSE-01 formal raw-receipt model (no actor/driver import or execution)."""
from collections import Counter
from itertools import permutations, product

OPS=('STATUS','RECALL','EXPLAIN')
DEMO=('XY','YZ','XZ')
HELD={'YX','ZY','ZX','XX','YY','ZZ'}
FAMILY=tuple(product(permutations(OPS),('forward','reverse')))
CAPS={'max_slots':24,'max_arrivals':48,'queue_cap':6,'max_demo_pairs':12,'max_proposals':9,'native_lifetime_grant':16,'native_remaining':4,'native_activity_operations':64,'session_total_grant':4,'max_available_grant_per_owner':1,'effective_grant':0,'own_bytes':32768,'management_bytes':8192,'additional_private_bytes':2048,'shared_bytes':2048}


def order(mapping,direction,pair):
    values=tuple(mapping['XYZ'.index(x)] for x in pair)
    return tuple(reversed(values)) if direction=='reverse' else values


def consensus(candidates,pair):
    if not candidates:return 'CONTRADICTION',None
    outputs={order(m,d,pair) for _,(m,d) in candidates}
    if len(outputs)!=1:return 'UNKNOWN',None
    return 'KNOWN',list(next(iter(outputs)))


def audit_case(records,case,ck):
    """One formal case, actual resolved (send,events,result) rows in order.

    Only actual two-op demonstration receipts restrict the independent prior.
    True mapping/direction from the frozen external case is used solely for
    external grading and explicitly privileged B1, never for learning.
    """
    tokens=case['tokens'];phrase_to_op=dict(zip(case['phrases'],OPS));token_to_slot=dict(zip(tokens,'XYZ'))
    cands=list(enumerate(FAMILY));observed={};bindings=[];props={};generation=0
    active=False;created=False;slot=arrivals=0;valid_ids=set();prev=None;pid=None
    demos=[];predictions=[];held_rows=[];confirmed=set();stats=Counter();peak_own=peak_native_own=peak_management=peak_additional=peak_shared=0
    def actual_pair(a,b):return token_to_slot[a]+token_to_slot[b]
    def expected(pair,direction=None):return list(order(case['mapping'],direction or case['direction'],pair))
    def name_pair(pair):return [tokens['XYZ'.index(x)] for x in pair]
    def owner_event(r,role,part,t):
        ck('actual current same owner epoch and role/part/slot',r['owner']==case['owner'] and r['context']==case['epoch'] and r['role']==role and r['part']==part and r['slot']==t)
    def audit_state(s):
        nonlocal peak_own,peak_native_own,peak_management,peak_additional,peak_shared
        if not created:ck('no fabricated initial native owner',s is None);return
        q=s['resource'];n=len(cands)
        ck('actual owner identity epoch and explicit active flag',s['owner']==case['owner'] and s['context']==case['epoch'] and s['active']==active)
        ck('actual effective slots/arrivals only from native primitive receipts',s['slot']==slot<=24 and s['arrivals']==arrivals<=48 and slot==arrivals and s['memory_clock']==slot and s['queue_count']==0)
        ck('actual own chronological work custody masks',s['known_mask']==s['attempted_mask']==(1<<arrivals)-1 and s['valid_mask']==sum(1<<(i-1) for i in valid_ids) and s['expired_mask']==0)
        ck('actual no source/world/effect/learning grants or unknown observation',q['renewable'] and q['enabled'] and q['epoch']==case['epoch'] and q['total_granted']==q['spent']==q['remaining']==q['serial']==q['observation']==s['activity_operations']==0 and not q['pending_id'] and not q['pending_phrase'] and s['experience_count']==s['belief_count']==s['sequence']==s['evidence_order']==s['autobio_count']==s['autobio_serial']==0 and not s['native_pending_effect'] and not s['goal_active'])
        ck('actual exact independent enumerated hypothesis rows and generation',s['candidate_count']==n and s['candidate_mask']==sum(1<<i for i,_ in cands) and s['contradiction']==(n==0) and s['demonstration_count']==len(demos) and s['generation']==generation)
        ck('actual binding map and per-operation counters only from native work',s['bindings']==bindings)
        ck('actual frozen proposal IDs, generation, sequence and one-use custody',s['proposal_count']==len(props)<=9 and s['proposals']==list(props.values()))
        ck('actual fixed private/management/additional/shared caps',s['caps']==CAPS and 0<s['learner_bytes']<=s['additional_private_bytes']<=2048 and 0<s['proposal_bytes']<=s['additional_private_bytes'] and s['learner_bytes']+s['proposal_bytes']<=s['additional_private_bytes'] and 0<s['own_bytes'] and s['total_own_bytes']==s['own_bytes']+s['additional_private_bytes']<=32768 and 0<s['management_bytes']<=8192 and s['shared_bytes']==0)
        peak_own=max(peak_own,s['total_own_bytes']);peak_native_own=max(peak_native_own,s['own_bytes']);peak_management=max(peak_management,s['management_bytes']);peak_additional=max(peak_additional,s['additional_private_bytes']);peak_shared=max(peak_shared,s['shared_bytes'])
    def primitive(group,role,part,legal_op,legal_phrase):
        nonlocal slot,arrivals
        ck('actual exact prospective arrival/observation/decision/receipt/expiry order',[x['kind'] for x in group]==['arrival_commit','observation_receipt','decision_commit','step_receipt','expiry_receipt'])
        a,o,d,r,x=group;t=slot+1;uid=arrivals+1
        for ev in group:owner_event(ev,role,part,t)
        b=next((z for z in bindings if z['phrase']==legal_phrase),None)
        ck('lawful actual current binding precommit',b is not None and b['op']==legal_op and a['event_id']==uid and a['phrase']==legal_phrase and a['op']==legal_op and a['binding_index']==b['index'] and t<=24 and uid<=48 and active)
        native=o['native'];ck('actual known exact own observation not automatic action or spend',o['status']=='accepted' and o['known'] and o['event_id']==uid and o['phrase']==legal_phrase and o['op']==legal_op and o['due']==t+2 and native['action']=='EXECUTE_KNOWN' and native['phrase']==legal_phrase and native['budget_before']==native['budget_after']==0 and native['seen']==0 and not native['question_id'])
        v=d['view'];ck('actual current work-only decision matches exactly queued job',d['action']=='WORK' and v['slot']==t and v['work_legal'] and not v['teach_legal'] and v['work']=={'id':uid,'arrived':t,'due':t+2,'phrase':legal_phrase,'op':legal_op} and v['queue_count']==1 and v['due_now']==0 and not v['teach_phrase'] and v['recent_count']==0 and v['remaining']==v['spent']==0)
        f=r['functional'];truth_status='accepted' if legal_op=='STATUS' else 'unknown'
        ck('actual uniquely requested native primitive receipt, no fabricated effect',r['accepted'] and r['action']=='WORK' and r['work_id']==uid and r['phrase']==legal_phrase and r['op']==legal_op and r['binding_index']==b['index'] and f['operation']==legal_op and f['status'] in ('accepted','unknown') and not f['confirmed'] and f['cost']==0 and not f['handle'] and not f['source_id'] and not r['learning']['question_id'] and all(not f[k] for k in ('before_status','before_value','after_status','after_value')) and x['expired']==[])
        # The formal owner has direct basic mappings only, no unknown own
        # observation, correction, source or effect; status truth must not
        # turn empty RECALL/EXPLAIN into a fabricated accepted experience.
        ck('actual passive receipt distinguishes empty memory UNKNOWN from actual STATUS success',f['status']==truth_status and r['valid_work']==(f['status']=='accepted'))
        slot=t;arrivals=uid;b['uses']+=1;b['last_used']=slot
        stats['actual_work']+=1;stats['demo_work' if role=='demo' else 'held_work']+=1
        if f['status']=='accepted':
            valid_ids.add(uid);b['successes']+=1;stats['valid_work']+=1;stats['demo_valid' if role=='demo' else 'held_valid']+=1
        elif f['status']=='unknown':
            b['unresolved']+=1;stats['unknown_work']+=1;stats['demo_unknown' if role=='demo' else 'held_unknown']+=1
        else:b['unresolved']+=1
        return r['op']
    for sent,ev,result in records:
        cmd=sent[0];status=result['status'];s=result['state'];stats['commands']+=1
        ck('one fresh actual native PID per formal owner',pid is None or result['pid']==pid);pid=result['pid']
        ck('actual result sentinel and bounded opportunity count',result['command']==cmd and status in ('accepted','rejected') and type(result['steps']) is int and 0<=result['steps']<=2)
        if cmd not in ('demo','confirm'):ck('no activity without explicit native demonstration or confirmation',result['steps']==0)
        if status=='rejected':
            ck('actual rejected operation unchanged with no native primitive',s==prev and result['steps']==0 and not any(x['kind'] in ('arrival_commit','observation_receipt','decision_commit','step_receipt','expiry_receipt') for x in ev));stats['rejected']+=1
            if cmd!='propose':ck('formal authored operation unexpectedly rejected',False);audit_state(s);prev=s;continue
        if cmd=='create':
            ck('exact independent blank native owner command, token names only',not created and sent==['create',case['owner'],case['epoch'],*tokens] and status=='accepted' and not ev);created=True
        elif cmd=='teach':
            idx=len(bindings);ck('actual explicit basic mapping independent of opaque teacher mapping',idx<3 and sent==['teach',case['phrases'][idx],OPS[idx]] and status=='accepted' and not active and [e['kind'] for e in ev]==['teach_commit','teach_receipt'])
            for e in ev:
                owner_event(e,'teach',0,slot);ck('explicit exact teaching commitment/receipt',e['operation']=='teach' and e['phrase']==sent[1] and e['op']==sent[2])
            ck('actual admitted direct basic mapping',ev[-1]['status']=='accepted');bindings.append({'index':idx,'phrase':sent[1],'op':sent[2],'uses':0,'successes':0,'unresolved':0,'last_used':0});generation+=1
        elif cmd=='resume':
            ck('actual explicit enable only after all basic mappings',sent==['resume'] and status=='accepted' and not active and len(bindings)==3 and not ev and slot==0);active=True
        elif cmd=='demo':
            pair=actual_pair(sent[1],sent[2]);want=expected(pair)
            ck('exact three lawful demonstration identities, no hidden held target',len(demos)<3 and pair==DEMO[len(demos)] and not predictions and sent==['demo',*name_pair(pair),*[case['phrases'][OPS.index(op)] for op in want]] and status=='accepted' and result['steps']==2 and len(ev)==11 and ev[-1]['kind']=='demo_receipt')
            actual=[primitive(ev[5*i:5*i+5],'demo',i+1,phrase_to_op[sent[3+i]],sent[3+i]) for i in range(2)]
            # This is actual executed native order, not the opaque true map
            # from the fixture or inferred outcome of an incomplete demo.
            d=ev[-1];owner_event(d,'demo',0,slot);ck('only actual complete own demonstration admitted',d['complete'] and d['admitted'] and d['sequence']==actual==want and [d['token1'],d['token2']]==name_pair(pair))
            demos.append((pair,actual));observed[pair]=actual;cands=[(i,(m,r)) for i,(m,r) in cands if list(order(m,r,pair))==actual];generation+=1
            ck('actual after-demo candidate count from independently observed receipts only',d['candidates']==len(cands) and d['demonstrations']==len(demos))
        elif cmd=='propose':
            pair=actual_pair(sent[1],sent[2]);i=len(predictions);ck('all six genuinely unseen proposals before any held execution',len(demos)==3 and i<6 and pair==case['held_order'][i] and pair not in observed and not confirmed and slot==6 and not stats['held_work'] and result['steps']==0 and [x['kind'] for x in ev]==['prediction'])
            r=ev[0];owner_event(r,'propose',0,slot);want=expected(pair);bs,bseq=consensus(cands,pair);exact_order=observed.get(pair);b0='KNOWN' if exact_order is not None else 'UNKNOWN';b1=expected(pair,'forward')
            ck('actual prospective candidate prediction aligned independent same-info B2',r['status']==bs and r['sequence']==bseq and r['candidates']==len(cands) and r['arrivals']==arrivals and [r['token1'],r['token2']]==name_pair(pair))
            ck('actual B0 exact previously completed tuple only',r['b0_status']==b0 and r['b0_sequence']==exact_order)
            proposal=r['proposal_id'];known=r['status']=='KNOWN';correct=known and r['sequence']==want
            if known:
                ck('only actual definite lawful immutable proposal ID',status=='accepted' and proposal==f'P{len(props)+1}' and proposal not in props and type(r['sequence']) is list and len(r['sequence'])==2 and all(x in OPS for x in r['sequence']))
                if proposal is not None:props[proposal]={'id':proposal,'generation':generation,'token1':r['token1'],'token2':r['token2'],'sequence':r['sequence'],'used':False,'current':True}
                if not correct:stats['false_definite']+=1
            else:
                ck('unknown or contradiction never licenses execution',proposal is None and r['sequence'] is None);stats['unknown_predictions']+=1
                if bs=='KNOWN':stats['definite_abstain']+=1
            stats['predictions']+=1;stats['correct_orders']+=int(correct);stats['b0_correct']+=int(exact_order is not None and exact_order==want);stats['b0_unknown']+=int(exact_order is None);stats['b1_correct']+=int(b1==want);stats['b2_correct']+=int(bs=='KNOWN' and bseq==want);stats['b2_unknown']+=int(bs!='KNOWN')
            stats['b1_equal_correct' if pair[0]==pair[1] else 'b1_distinct_correct']+=int(b1==want)
            predictions.append({'pair':pair,'proposal_id':proposal,'status':r['status'],'sequence':r['sequence']});held_rows.append({'pair':pair,'oracle':want,'predicted':r['sequence'],'status':r['status'],'proposal_id':proposal,'b0_status':b0,'b0_sequence':exact_order,'b1_sequence':b1,'b2_status':bs,'b2_sequence':bseq,'actual_sequence':None,'actual_function_status':None})
        elif cmd=='confirm':
            prop=sent[1];p=props[prop];predrow=next(x for x in predictions if x['proposal_id']==prop);pair=predrow['pair'];want=expected(pair);seq=p['sequence'];idx=next(i for i,x in enumerate(held_rows) if x['proposal_id']==prop)
            ck('all six predictions committed before first held receipt and unique immutable confirmation order',len(predictions)==6 and prop not in confirmed and not p['used'] and p['generation']==generation and status=='accepted' and result['steps']==2 and len(ev)==12 and ev[0]['kind']=='confirm_commit' and ev[-1]['kind']=='confirm_receipt' and prop==[x['proposal_id'] for x in predictions if x['proposal_id'] is not None][len(confirmed)])
            c=ev[0];owner_event(c,'confirm',0,slot);ck('actual confirmation carries previously frozen order, no hidden external answer',sent==['confirm',prop] and c['proposal_id']==prop and c['sequence']==seq)
            actual=[primitive(ev[1+5*i:1+5*(i+1)],'confirm',i+1,seq[i],case['phrases'][OPS.index(seq[i])]) for i in range(2)]
            rr=ev[-1];owner_event(rr,'confirm',0,slot);fstatus=[ev[4+5*i]['functional']['status'] for i in range(2)];ck('actual confirmed sequence exactly prospective and receipt outcome counts',rr['proposal_id']==prop and rr['completed'] and rr['sequence']==actual==seq and rr['valid_work_count']==sum(x=='accepted' for x in fstatus))
            p['used']=True;p['current']=False;confirmed.add(prop);stats['actual_pairs']+=1;stats['actual_pair_correct']+=int(actual==want);held_rows[idx]['actual_sequence']=actual;held_rows[idx]['actual_function_status']=fstatus
        elif cmd in ('inspect','exit'):
            ck('actual read-only inspection or explicit process exit',sent==[cmd] and status=='accepted' and not ev and s==prev)
        else:ck('no unsupported activity in formal case',False)
        audit_state(s);prev=s
    ck('all formal demos and held expression denominator exact', [p for p,_ in demos]==list(DEMO) and [p['pair'] for p in predictions]==case['held_order'] and {p['pair'] for p in predictions}==HELD and stats['predictions']==6)
    ck('actual unique true family identified solely from complete demo receipts',len(cands)==1 and cands[0][1]==(tuple(case['mapping']),case['direction']))
    ck('formal actual opportunities and known receipt denominator',stats['demo_work']==6 and stats['held_work']==2*stats['actual_pairs'] and stats['actual_work']==slot==arrivals==6+stats['held_work'] and stats['valid_work']+stats['unknown_work']==stats['actual_work'] and len(confirmed)==stats['actual_pairs'])
    ck('B0 exact memo cannot cover truly unseen held pairs and B1 directional counterexample retained',stats['b0_unknown']==6 and stats['b0_correct']==0 and stats['b1_equal_correct']==3 and stats['b1_distinct_correct']==(3 if case['direction']=='forward' else 0))
    ck('all six independent same-info held orders and actual confirmed executions exact',stats['correct_orders']==stats['b2_correct']==stats['actual_pair_correct']==stats['actual_pairs']==6 and stats['false_definite']==stats['definite_abstain']==0)
    result={k:stats[k] for k in ('commands','predictions','correct_orders','false_definite','definite_abstain','unknown_predictions','actual_pair_correct','actual_pairs','actual_work','valid_work','unknown_work','demo_work','demo_valid','demo_unknown','held_work','held_valid','held_unknown','b0_correct','b0_unknown','b1_correct','b1_equal_correct','b1_distinct_correct','b2_correct','b2_unknown')}
    return dict(result,direction=case['direction'],demos=len(demos),confirmed=len(confirmed),peak_own=peak_own,peak_native_own=peak_native_own,peak_management=peak_management,peak_additional=peak_additional,peak_shared=peak_shared,held_rows=held_rows,final_state=prev)
