"""Independent own-state and action-custody audit of recorded NC32 commands.
No actor, fixture, evaluator, binary or file I/O at import; does not run a policy.
Records are actual resolved commands, ordered native events and result snapshots.
"""
import collections
import copy

OPS=('STATUS','RECALL','EXPLAIN')
STATUSES={'accepted','unknown','abstained','failed','rejected'}
CAPS={'max_owners':2,'max_slots_per_owner':24,'max_arrivals_per_owner':48,'session_total_grant':4,'max_available_grant_per_owner':1,'max_run_steps':16,'queue_cap':6,'native_lifetime_grant':16,'native_remaining':4,'native_activity_operations':64,'own_bytes':32768,'management_bytes':8192,'shared_bytes':2048,'checkpoint_bytes':262144}
FACTS=('blank_created','paid_then_answer_then_work','no_backfill','similar_unknown','correction_then_work','honest_unknown_work','stale_or_wrong_qid_rejected','actual_reopen','carried_work_after_reopen','dual_distinct_mapping','dual_isolation','dual_actual_work_and_initial_unknown','post_reopen_work','stale_after_reopen','idle_stable')

def owner(identity,epoch,label):
    return dict(id=identity,epoch=epoch,label=label,active=False,slot=0,arrivals=0,granted=0,spent=0,unknown_obs=0,known={},needs={},recent=collections.deque(maxlen=12),queue={},pending=None,known_ids=set(),attempted=set(),valid=set(),expired=set(),unknown_ids={},binding_counts={},binding_order={},functions=collections.defaultdict(collections.Counter),function_last={},summaries={},summary_serial=0,retained=set(),answered={},corrected={},restored_queue=set(),reopened=False,expired_reopen_qids=set(),work_seen=set())

def mask(ids):return sum(1<<(i-1) for i in ids)
def _record(s,entry):
    s['summary_serial']+=1;entry=dict(serial=s['summary_serial'],**entry);s['summaries'][entry['serial']]=entry
    return entry

def _learn(s,d):
    request=d['action']=='REQUEST_TEACHING'
    reason=('retained seen=' if d['reason'].startswith('reconsider retained') else 'observed seen=')+str(d['seen'])+'; '+d['reason']
    if len(reason.encode('utf8'))>512 or any(ord(c)<32 or 127<=ord(c)<=159 for c in reason):reason='accepted observed learning decision'
    _record(s,dict(cost=int(request),phrase=d['phrase'],question_id=d['question_id'],action=d['action'],response='pending' if request else '',old_op='',new_op='',reason=reason))

def _reply(s,q,response,op=''):
    for x in s['summaries'].values():
        if x['action']=='REQUEST_TEACHING' and x['question_id']==q['qid'] and x['phrase']==q['phrase'] and x['response']=='pending':x['response']=response;x['new_op']=op;break

def _bind(s,phrase,op):
    s['known'][phrase]=op;s['binding_counts'][phrase]=collections.Counter();s['binding_order'].setdefault(phrase,0)

def audit_case(records,ck):
    """Audit one independent formal case (or separate controls if supplied).
    Each record: (expanded_actual_send, ordered_events, actual_result).  The
    containing raw module proves exact bytes, process PIDs and restart custody.
    Returns observed coverage facts, not declared intentions or score claims.
    """
    owners={};selected=None;saved={};prev=None;pid=None;oldexit=False
    facts=dict.fromkeys(FACTS,False);counts=collections.Counter();peak_own=peak_activity=peak_shared=0
    def resource(q,s):
        ck('actual native legal owner epoch and conserved grant/spend/serial',q['epoch']==s['epoch'] and q['renewable'] and q['enabled'] and q['total_granted']==s['granted'] and q['spent']==q['serial']==s['spent'] and q['remaining']==s['granted']-s['spent'] and 0<=q['remaining']<=1 and s['granted']<=4 and q['observation']==s['unknown_obs'])
        p=s['pending'];ck('only exact current native question authority',q['pending_id']==(p['qid'] if p else '') and q['pending_phrase']==(p['phrase'] if p else ''))
    def audit_owner(x,s):
        nonlocal peak_own,peak_activity
        st=x['state'];resource(st['resource'],s)
        ck('actual identity and display name separate; exact epoch and activity',x['owner']==s['id'] and x['context']==s['epoch'] and x['display_name']==s['label'] and x['active']==s['active'])
        ck('actual bounded native own, no source/world/confirmed effects',0<st['own_bytes']<=32768 and 0<st['management_bytes']<=8192 and st['sequence']==st['evidence_order']==st['experience_count']==0 and st['belief_count']==0 and not st['goal_active'] and not st['native_pending_effect'] and st['activity_enabled']==s['active'] and st['activity_operations']==s['spent'] and st['memory_policy']=='K0' and st['goal']=={'scope':'','key':'','budget':0,'active':False,'used':False} and st['experiences']==[])
        peak_own=max(peak_own,st['own_bytes']);peak_activity=max(peak_activity,st['management_bytes'])
        ck('actual lawful opportunities and external arrivals only',st['slot']==s['slot']<=24 and st['seen_arrivals']==s['arrivals']<=48 and len(s['attempted'])+s['spent']==s['slot'] and st['memory_clock']==len(s['attempted']))
        for k,key in (('known_mask','known_ids'),('attempted_mask','attempted'),('valid_mask','valid'),('expired_mask','expired')):ck('exact own work masks',st[k]==mask(s[key]))
        ck('actual queue/recent/exact binding state',st['queue']==list(s['queue'].values()) and len(st['queue'])<=6 and st['recent']==list(s['recent']) and {b['phrase']:b['op'] for b in st['bindings']}==s['known'] and [b['phrase'] for b in st['bindings']]==list(s['known']) and len(st['bindings'])<=12)
        for b in st['bindings']:
            q=s['binding_counts'][b['phrase']];ck('actual binding counters, corrections reset use counts',b['uses']==sum(q.values()) and b['successes']==q['accepted'] and b['unresolved']==sum(q.values())-q['accepted'] and b['last_used']==s['binding_order'][b['phrase']] and not b['protected'])
        ck('actual retained need set and order from observations',list(s['needs'])==[n['phrase'] for n in st['needs']])
        for n in st['needs']:
            q=s['needs'][n['phrase']];ck('actual own observed recurrence and need state',n['seen']==q['seen'] and n['state']==q['state'] and n['first_seen']==q['first'] and n['last_seen']==q['last'])
        ck('native exact supported passive history fields', [f['op'] for f in st['functions']]==list(OPS)+['VERIFY','STOP'])
        for f in st['functions']:
            q=s['functions'][f['op']];ck('actual native function history solely from receipts',f['attempts']==sum(q.values()) and f['successes']==q['accepted'] and f['unresolved']==sum(q.values())-q['accepted']-q['rejected'] and f['rejected']==q['rejected'] and f['last']==s['function_last'].get(f['op'],''))
        ss=st['autobiography'];serials=[z['serial'] for z in ss];ck('actual bounded autobiography and serial/drop conservation',len(ss)==st['autobio_count']<=32 and st['autobio_serial']==s['summary_serial']==st['autobio_dropped']+len(ss) and serials==sorted(set(serials)))
        ck('no fabricated learning summary or response provenance',all(s['summaries'].get(z['serial'])==z for z in ss))
        # History can be evicted, never reappear from an unavailable source.
        ck('no previously lost summary resurrected',all(i in s['retained'] or i>s.get('last_audit_serial',0) for i in serials))
        s['retained']=set(serials);s['last_audit_serial']=s['summary_serial']
    def audit_state(st):
        nonlocal peak_shared
        if not owners:ck('no fabricated initial or additional owner',st is None);return
        ck('normal candidate contains only explicitly created owners/selection',st['owner_count']==len(owners)==len(st['owners'])<=2 and st['selected']==selected and [a['owner'] for a in st['owners']]==list(owners))
        ck('actual explicit global allowance and visible effective/native caps',st['session_granted']==sum(s['granted'] for s in owners.values())<=4 and st['session_remaining_grants']==4-st['session_granted'] and st['caps']==CAPS and 0<st['shared_bytes']<=2048)
        peak_shared=max(peak_shared,st['shared_bytes'])
        for x in st['owners']:audit_owner(x,owners[x['owner']])
    def event_owner(ev,s,slot):
        ck('actual receipt same selected native owner epoch and slot',ev['owner']==s['id'] and ev['context']==s['epoch'] and ev['slot']==slot)
    def own_view(s):
        enabled=s['active'] and s['slot']<24
        work=min(s['queue'].values(),key=lambda q:(q['due'],q['id'])) if s['queue'] and enabled else None
        eligible=[(p,n) for p,n in s['needs'].items() if n['state'] in ('unresolved','expired') and p not in s['known']]
        teach=min(eligible,key=lambda x:(-x[1]['seen'],x[1]['first']))[0] if enabled and not s['pending'] and s['granted']>s['spent'] and len(s['known'])<12 and eligible else None
        return work,teach
    def expire_epoch(s,epoch):
        ck('fresh epoch differs from prior authority',s['epoch']!=epoch)
        if s['pending']:
            q=s['pending'];s['needs'][q['phrase']]['state']='expired';_reply(s,q,'expired');s['pending']=None;counts['expired_question']+=1
        s['epoch']=epoch;s['active']=False
    def observe(s,phrase,r):
        ck('actual observation no automatic action or spend',r['status']=='accepted' and r['phrase']==phrase and r['event_id']==s['arrivals']+1 and r['native']['phrase']==phrase and r['native']['action']!='REQUEST_TEACHING' and r['native']['budget_before']==r['native']['budget_after']==s['granted']-s['spent'])
        s['arrivals']+=1;s['recent'].append(phrase);known=phrase in s['known'];ck('exact mapping only; no similarity inference',r['known']==known)
        if known:
            ck('actual known arrival queue exact operation/deadline',r['op']==s['known'][phrase] and r['due']==s['slot']+3 and r['native']['action']=='EXECUTE_KNOWN' and len(s['queue'])<6)
            s['known_ids'].add(s['arrivals']);s['queue'][s['arrivals']]={'id':s['arrivals'],'arrived':s['slot']+1,'due':s['slot']+3,'phrase':phrase,'op':r['op']};counts['known_arrivals']+=1
        else:
            ck('unresolved observed demand has no inferred work/op',r['op'] is None and r['due'] is None and r['native']['action'] in ('RETAIN_UNKNOWN','DEFER','STOP'))
            s['unknown_ids'][s['arrivals']]=phrase;counts['unknown_arrivals']+=1
            if s['known']:facts['similar_unknown']=True
            d=r['native']
            if d['seen']:
                s['unknown_obs']+=1
                if phrase not in s['needs']:s['needs'][phrase]={'seen':0,'first':s['unknown_obs'],'last':s['unknown_obs'],'state':'unresolved'}
                n=s['needs'][phrase];n['seen']+=1;n['last']=s['unknown_obs'];ck('actual observation count/frequency only arrived unknown',d['seen']==n['seen']);_learn(s,d)
            else:counts['native_unretained_unknown']+=1
    for sent,ev,res in records:
        cmd=sent[0];status=res['status'];counts['commands']+=1;counts[status]+=1
        # A different actual PID begins with no live owner, yet local saved
        # files remain. Root raw audit independently proves prior process exit.
        newpid=res['pid'];cross_process=pid is not None and newpid!=pid
        if cross_process:
            ck('fresh process after actual prior exit',oldexit and cmd=='open');owners={};selected=None;prev=None
        pid=newpid;oldexit=cmd=='exit' and status=='accepted'
        before=copy.deepcopy(prev);chosen=selected;s=owners.get(selected)
        expected_kinds=[]
        ck('actual command sentinel aligned and bounded',res['command']==cmd and status in ('accepted','rejected','idle') and type(res['steps']) is int and 0<=res['steps']<=16)
        if cmd!='run':ck('no activity opportunity consumed by non-run',res['steps']==0)
        if cmd=='create' and status=='accepted':
            ck('genuine blank explicitly requested native owner',len(sent) in (3,4) and sent[1] in ('A','B','test') and sent[1] not in owners and len(owners)<2)
            selected=sent[1];owners[selected]=owner(selected,sent[2],sent[3] if len(sent)==4 else selected);facts['blank_created']=True;counts['owners_created']+=1
        elif cmd=='choose' and status=='accepted':
            ck('explicit selection only existing owner',len(sent)==2 and sent[1] in owners);selected=sent[1]
        elif cmd=='resume' and status=='accepted':
            ck('explicit resume only paused eligible owner',s is not None and not s['active'] and s['slot']<24);s['active']=True
        elif cmd=='pause' and status=='accepted':
            ck('explicit pause only active selected owner',s is not None and s['active']);expire_epoch(s,sent[1])
        elif cmd=='save' and status=='accepted':
            ck('actual save existing snapshot only',s is not None and len(sent)==2);saved[sent[1]]=(copy.deepcopy(owners),selected);counts['saves']+=1
        elif cmd=='open' and status=='accepted':
            ck('actual restore only previously saved checkpoint',sent[1] in saved)
            restored,selected=copy.deepcopy(saved[sent[1]])
            ck('live open does not remove or roll back owner resource/chronology',all(a in restored and restored[a]['granted']>=z['granted'] and restored[a]['spent']>=z['spent'] and restored[a]['slot']>=z['slot'] and restored[a]['arrivals']>=z['arrivals'] and restored[a]['label']==z['label'] for a,z in owners.items()))
            owners=restored
            for a,z in owners.items():
                if cross_process and z['pending']:z['expired_reopen_qids'].add(z['pending']['qid'])
                expire_epoch(z,sent[2]+'-'+a);z['restored_queue']=set(z['queue']) if cross_process else set();z['reopened']=cross_process
            counts['opens']+=1
            if cross_process:facts['actual_reopen']=True;counts['fresh_reopens']+=1
        elif cmd=='submit':
            if ev:
                expected_kinds=['arrival_commit','observation_receipt' if status=='accepted' else 'observation_rejected']
                c,r=ev;event_owner(c,s,s['slot']+1);event_owner(r,s,s['slot']+1);ck('actual arrival precommit exact input and next ID',c['event_id']==s['arrivals']+1 and c['phrase']==sent[1] and r['phrase']==sent[1])
                if status=='accepted':
                    ck('accepted external demand within effective horizon',s['slot']<24 and s['arrivals']<48);observe(s,sent[1],r)
                else:ck('actual rejected arrival receipt',r['status']=='rejected')
            else:ck('accepted submission cannot omit native observation receipt',status!='accepted')
        elif cmd in ('teach','correct'):
            if ev:
                expected_kinds=['teach_commit','teach_receipt'];c,r=ev
                for e in ev:event_owner(e,s,s['slot']);ck('exact explicit mapping intent/receipt',e['operation']==cmd and e['phrase']==sent[1] and e['op']==sent[2])
                ck('real teaching status',r['status']==status)
                if status=='accepted':
                    p,op=sent[1:];old=s['known'].get(p);ck('lawful passive mapping admission only',op in OPS and ((cmd=='teach' and old is None and len(s['known'])<12) or (cmd=='correct' and old is not None and old!=op and not any(q['phrase']==p for q in s['queue'].values()))) and (not s['pending'] or p!=s['pending']['phrase']))
                    if cmd=='correct':
                        _record(s,dict(cost=0,phrase=p,question_id='',action='CORRECTION',response='corrected',old_op=old,new_op=op,reason='explicit replacement of the exact private mapping'));s['corrected'][p]=op if (p,old) in s['work_seen'] else None;counts['corrections']+=1
                    else:counts['direct_teaches']+=1
                    if p in s['unknown_ids'].values():facts['no_backfill']=True
                    _bind(s,p,op)
            else:ck('accepted teach/correct requires actual native receipt',status!='accepted')
        elif cmd in ('answer','decline'):
            if ev:
                expected_kinds=['response_commit','response_receipt'];c,r=ev
                for e in ev:event_owner(e,s,s['slot']);ck('actual qid/explicit response fields',e['question_id']==sent[1] and e['response']==cmd and e['op']==(sent[2] if cmd=='answer' else None))
                ck('actual exact response status',r['status']==status);q=s['pending']
                if status=='accepted':
                    ck('response exact currently paid native question',q is not None and q['qid']==sent[1]);p=q['phrase'];ck('response tied to retained pending observed need',p in s['needs'] and s['needs'][p]['state']=='pending')
                    if cmd=='answer':
                        ck('actual answer explicitly passive and not prior knowledge',sent[2] in OPS and p not in s['known']);_bind(s,p,sent[2]);s['needs'].pop(p);s['answered'][p]=sent[2];_reply(s,q,'answer',sent[2]);counts['answers']+=1
                        if p in s['unknown_ids'].values():facts['no_backfill']=True
                    else:s['needs'][p]['state']='declined';_reply(s,q,'decline');counts['declines']+=1
                    s['pending']=None
                elif q is None or q['qid']!=sent[1]:
                    facts['stale_or_wrong_qid_rejected']=True;counts['stale_rejected']+=1
                    if sent[1] in s['expired_reopen_qids']:facts['stale_after_reopen']=True
                resource(r['resource'],s)
            else:ck('accepted response requires actual native receipt',status!='accepted')
        elif cmd=='grant':
            if ev:
                expected_kinds=['grant_commit','grant_receipt'];c,r=ev
                for e in ev:event_owner(e,s,s['slot']);ck('only explicit single grant',e['amount']==1)
                total=sum(x['granted'] for x in owners.values());ck('actual grant precommit global and exact status',c['session_granted']==total and r['status']==status)
                if status=='accepted':ck('actual grant within global/owner/resource limits',total<4 and s['granted']==s['spent'] and s['pending'] is None and s['slot']<24);s['granted']+=1;total+=1;counts['grants']+=1
                ck('grant receipt actual global total',r['session_granted']==total);resource(r['resource'],s)
            else:ck('accepted grant requires actual native receipt',status!='accepted')
        elif cmd=='run':
            num=res['steps'];expected_kinds=['decision_commit','step_receipt','expiry_receipt']*num;ck('exact run receipt groups and bounded actual requested steps',len(ev)==3*num and (num==0 or status=='accepted' and s is not None and s['active'] and len(sent)==2 and sent[1].isdigit() and num<=int(sent[1])<=16))
            for i in range(num):
                c,r,x=ev[3*i:3*i+3];t=s['slot']+1;work,teach=own_view(s);v=c['view']
                for e in (c,r,x):event_owner(e,s,t)
                action='WORK' if work else 'TEACH' if teach else None
                ck('actual predecision current own data and fixed work-first rule',t<=24 and v['slot']==t and v['work_legal']==bool(work) and v['work']==work and v['teach_legal']==bool(teach) and v['teach_phrase']==(teach or '') and v['due_now']==sum(q['due']==t for q in s['queue'].values()) and v['recent_count']==(list(s['recent']).count(teach) if teach else 0) and v['remaining']==s['granted']-s['spent'] and v['spent']==s['spent'] and v['queue_count']==len(s['queue']) and action==c['action']==r['action'] and r['accepted'])
                if r['action']=='WORK':
                    job=s['queue'].pop(r['work_id']);ph=job['phrase'];op=job['op'];f=r['functional'];out=f['status'];
                    ck('actual same-owner timely unique known work and real passive receipt',job==work and job['arrived']<=t<=job['due'] and r['phrase']==ph and r['op']==op==s['known'][ph] and r['work_id'] not in s['attempted']|s['expired'] and f['operation']==op and out in STATUSES and not f['confirmed'] and f['cost']==0 and not f['source_id'] and not f['handle'] and not r['learning']['question_id'])
                    ck('valid work requires actual native accepted result',r['valid_work']==(out=='accepted'))
                    s['work_seen'].add((ph,op));
                    if s['reopened']:facts['post_reopen_work']=True
                    s['attempted'].add(job['id']);s['binding_counts'][ph][out]+=1;s['binding_order'][ph]=len(s['attempted']);s['functions'][op][out]+=1;s['function_last'][op]=out;counts['work']+=1
                    if out=='accepted':s['valid'].add(job['id']);counts['valid_work']+=1
                    if out=='unknown' and op in ('RECALL','EXPLAIN'):facts['honest_unknown_work']=True;counts['unknown_work']+=1
                    if s['answered'].get(ph)==op and out=='accepted':facts['paid_then_answer_then_work']=True
                    if s['corrected'].get(ph)==op:facts['correction_then_work']=True
                    if job['id'] in s['restored_queue']:
                        if out=='accepted':facts['carried_work_after_reopen']=True
                        s['restored_queue'].discard(job['id'])
                elif r['action']=='TEACH':
                    d=r['learning'];p=d['phrase'];q=f'{s["id"]}:{s["epoch"]}:{s["spent"]+1}'
                    ck('actual single paid existing unknown request, no phantom observation',p==teach==r['phrase'] and d['action']=='REQUEST_TEACHING' and d['question_id']==q and d['seen']==s['needs'][p]['seen'] and d['budget_before']==s['granted']-s['spent'] and d['budget_after']==d['budget_before']-1 and not s['pending'] and r['work_id']==0 and r['op'] is None and not r['functional']['status'] and not r['valid_work'])
                    s['spent']+=1;s['pending']={'qid':q,'phrase':p};s['needs'][p]['state']='pending';_learn(s,d);counts['paid_questions']+=1
                else:ck('no fabricated WAIT consuming slot',False)
                s['slot']=t;actual_due=[job for job in s['queue'].values() if job['due']==t];ck('actual expiry exactly still-live due work',x['expired']==actual_due)
                for job in actual_due:s['expired'].add(job['id']);s['queue'].pop(job['id']);s['restored_queue'].discard(job['id']);counts['expired_work']+=1
            if status=='idle':
                ck('true idle no lawful work or teaching and no fake time',s is not None and s['active'] and own_view(s)==(None,None) and not num);facts['idle_stable']=True
            if status=='accepted':ck('accepted run consumed at least one actual opportunity',num>0)
        elif status=='accepted':ck('accepted ordinary read only or exit command',cmd in ('inspect','experience','capabilities','exit'))
        ck('exact native event kinds and ordering, no hidden side effects',[x['kind'] for x in ev]==expected_kinds)
        if status in ('rejected','idle') or cmd in ('inspect','experience','capabilities','save','exit'):
            ck('rejection/idle/readonly/save/exit exact full state unchanged',res['state']==before)
        if cmd=='choose' and status=='accepted':
            ck('choosing owner only changes selection',before is not None and res['state']==dict(before,selected=selected))
        if before is not None and res['state'] is not None and chosen and cmd not in ('open','choose','create'):
            prior={x['owner']:x for x in before['owners']};later={x['owner']:x for x in res['state']['owners']}
            same=all(later[a]==x for a,x in prior.items() if a!=chosen);ck('other owners exact isolated unchanged by selected command',same)
            if len(owners)==2 and same and status=='accepted' and cmd in ('submit','teach','correct','answer','decline','grant','run'):facts['dual_isolation']=True
        audit_state(res['state']);prev=res['state']
        if len(owners)==2:
            a,b=owners.values()
            if any(b['known'].get(p) is not None and b['known'][p]!=op for p,op in a['known'].items()):facts['dual_distinct_mapping']=True
            if any(p in b['unknown_ids'].values() and b['known'].get(p) is not None and b['known'][p]!=op and (p,op) in a['work_seen'] and (p,b['known'][p]) in b['work_seen'] for p,op in a['known'].items()):facts['dual_actual_work_and_initial_unknown']=True
    return dict(counts=dict(counts),facts=facts,peak_own=peak_own,peak_activity=peak_activity,peak_shared=peak_shared,final_state=prev)
