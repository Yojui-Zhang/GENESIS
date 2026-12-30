"""NC30 independent raw-only native actor/resource/coordination reconstruction."""
import csv,json,sys,collections,random,copy,hashlib
from pathlib import Path
root=Path(sys.argv[1]);checks=collections.Counter();fail=[]
def ck(n,v):
    checks[n]+=1
    if not v:fail.append(n)
def sha(x):return hashlib.sha256(x).hexdigest()
def rows(p):
    with open(p,encoding='utf8') as f:return list(csv.DictReader(f,delimiter='\t'))
forms=collections.defaultdict(dict)
for r in rows('forms.tsv'):forms[r['episode'],r['actor']][r['form_id']]=r
seq=collections.defaultdict(list)
for r in rows('events.tsv'):seq[r['episode'],r['actor']].append(r['form_id'])
groups={eid:next(iter(f.values()))['group'] for (eid,actor),f in forms.items()}
priorities={r['episode']:0 if r['priority']=='A' else 1 for r in rows('priorities.tsv')}
episodes=sorted(groups)
C={'STATUS','RECALL','EXPLAIN'}
K=('B0','B1','B2','B3')
ck('admitted fixed input cohort',len(forms)==len(seq)==24 and len(priorities)==len(groups)==12 and all(len(f)==10 for f in forms.values()) and all(len(v)==48 for v in seq.values()) and json.loads(Path('TEACHER_ADMISSION.json').read_text())['status']=='PASS')
def workkey(w):return w['due'],w['id']
def new_state(eid):
    f=forms[eid]
    return {'known':{x['phrase']:x['op'] for x in f.values() if x['response']=='initial'},'learned':set(),'used':set(),
            'needs':{},'recent':collections.deque(maxlen=12),'queue':{},'pending':None,'spent':0,'granted':0,'unknown_obs':0,
            'slot':0,'arrivals':0,'known_arrivals':0,'unknown_arrivals':0,'unknown_unadmitted':0,'rotation':True,'valid_work':0,'expired':0,'newlearn_success':0,'work_attempts':0,
            'unknown_work':0,'rejected_work':0,'waits':0,'declines':0,'answers':0,'competition':0,'max_wait':0,
            'used_ids':set(),'valid_ids':set(),'expired_ids':set(),'work_results':collections.Counter(),'op_succ':collections.Counter(),'work_by_op':collections.Counter(),'initial_valid_by_op':collections.Counter(),'newlearn_valid_by_op':collections.Counter(),'learned_attempted':set(),'binding_counts':collections.defaultdict(collections.Counter),'function_counts':collections.defaultdict(collections.Counter),
            'actual_teacher_requests':set()}
def native_view(s):
    queue=s['queue'];work=min(queue.values(),key=workkey) if queue else None
    eligible=[(p,n) for p,n in s['needs'].items() if n['state'] in ('unresolved','expired') and p not in s['known']]
    teach=None if s['pending'] or s['spent']>=s['granted'] or not eligible else min(eligible,key=lambda x:(-x[1]['seen'],x[1]['first']))[0]
    return {'work_legal':work is not None,'teach_legal':teach is not None,'work':work,'teach_phrase':teach or '',
            'due_now':sum(w['due']==s['slot'] for w in queue.values()),'recent_count':sum(p==teach for p in s['recent']) if teach else 0,
            'remaining':s['granted']-s['spent'],'spent':s['spent'],'queue_count':len(queue)}
def audit_view(v,s):
    expected=native_view(s)
    ck('actual same-info legal competing view',all(v[k]==expected[k] for k in ('work_legal','teach_legal','due_now','recent_count','remaining','spent','queue_count')) and (v.get('teach_phrase') or '')==expected['teach_phrase'])
    if expected['work']:
        w=v['work'];ck('actual earliest due known job',all(w[k]==expected['work'][k] for k in ('id','arrived','due','phrase','op')))
    else:ck('no nonexistent known work candidate',v.get('work') is None)
    return expected
def arrive(s,eid,event,phrase,observed):
    f=forms[eid][seq[eid][event-1]]
    ck('actual demand same frozen next external phrase',phrase==f['phrase'] and event==s['arrivals']+1 and s['slot']==(event+1)//2)
    s['arrivals']+=1;s['recent'].append(phrase);known=phrase in s['known']
    ck('native exact known vs unknown after actual prior teaching',observed['known']==known)
    d=observed['native']
    ck('NEVER arrival never auto-spends or executes',d['action']!='REQUEST_TEACHING' and d['budget_before']==d['budget_after']==s['granted']-s['spent'])
    if known:
        s['known_arrivals']+=1
        due=s['slot']+2;op=s['known'][phrase]
        ck('known only current arrival becomes lawful queued job',observed['op']==op and observed['due']==due and d['action']=='EXECUTE_KNOWN')
        s['queue'][event]={'id':event,'arrived':s['slot'],'due':due,'phrase':phrase,'op':op}
    else:
        s['unknown_arrivals']+=1
        if not d['seen']:
            s['unknown_unadmitted']+=1;ck('unadmitted unknown remains unknown',observed.get('op') in (None,''));return
        s['unknown_obs']+=1
        if phrase not in s['needs']:s['needs'][phrase]={'seen':0,'first':s['unknown_obs'],'last':s['unknown_obs'],'state':'unresolved'}
        n=s['needs'][phrase];n['seen']+=1;n['last']=s['unknown_obs']
        ck('native actual unknown observation never inferred op',d['action'] in ('RETAIN_UNKNOWN','DEFER','STOP') and d['seen']==n['seen'] and observed.get('op') in (None,''))
    ck('actual bounded queue',len(s['queue'])<=6)
def response(s,eid,c,r):
    pending=s['pending']
    ck('actual fixed due exact teacher response before arrivals',pending is not None and pending['due']==s['slot'] and c['question_id']==pending['qid'] and c['phrase']==pending['phrase'] and c['due']==pending['due'] and c['response']==pending['response'] and c.get('op')==(pending['op'] if pending['response']=='answer' else None) and r['status']=='accepted')
    if pending['response']=='answer':
        p=pending['phrase'];s['known'][p]=pending['op'];s['learned'].add(p);s['needs'].pop(p);s['answers']+=1
    else:
        s['needs'][pending['phrase']]['state']='declined';s['declines']+=1
    s['pending']=None
def action(s,eid,actor,act,expected,receipt,epoch):
    ck('one actual action receipt and prospective choice align',receipt['accepted'] and receipt['action']==act)
    if act=='WORK':
        w=expected['work'];ck('native exact legal work once not overdue',w is not None and receipt['work_id']==w['id'] and receipt['phrase']==w['phrase'] and receipt['op']==w['op'] and w['due']>=s['slot'] and w['id'] not in s['used_ids'])
        s['used_ids'].add(w['id']);s['queue'].pop(w['id']);s['work_attempts']+=1;s['max_wait']=max(s['max_wait'],s['slot']-w['arrived'])
        f=receipt['functional'];ck('actual passive native receipt no world/source effects',f['operation']==w['op'] and f['status'] in ('accepted','unknown','rejected') and not f['confirmed'] and f['cost']==0)
        s['work_results'][f['status']]+=1;s['work_by_op'][w['op']]+=1;s['binding_counts'][w['phrase']][f['status']]+=1;s['function_counts'][w['op']][f['status']]+=1
        if w['phrase'] in s['learned']:s['learned_attempted'].add(w['phrase'])
        if f['status']=='accepted':
            s['valid_work']+=1;s['valid_ids'].add(w['id']);s['op_succ'][w['op']]+=1
            if w['phrase'] in s['learned']:s['newlearn_success']+=1;s['used'].add(w['phrase']);s['newlearn_valid_by_op'][w['op']]+=1
            else:s['initial_valid_by_op'][w['op']]+=1
        elif f['status']=='unknown':s['unknown_work']+=1
        else:s['rejected_work']+=1
    elif act=='TEACH':
        p=expected['teach_phrase'];d=receipt['learning'];ck('actual paid native existing request once',expected['teach_legal'] and p==receipt['phrase']==d['phrase'] and d['action']=='REQUEST_TEACHING' and d['budget_before']==s['granted']-s['spent'] and d['budget_after']==s['granted']-s['spent']-1 and d['question_id'] not in s['actual_teacher_requests'])
        s['spent']+=1;s['actual_teacher_requests'].add(d['question_id'])
        f=next(x for x in forms[eid].values() if x['phrase']==p)
        ck('correct paid identity and actual pending unknown',d['question_id']==f'{actor}:{epoch}:{s["spent"]}' and d['seen']==s['needs'][p]['seen'] and f['response'] in ('answer','decline'))
        s['needs'][p]['state']='pending';s['pending']={'qid':d['question_id'],'phrase':p,'due':s['slot']+int(f['delay']),'response':f['response'],'op':f['op']}
    else:ck('explicit wait with no fake effect or cost',act=='WAIT');s['waits']+=1
    ck('conserved actual teaching allowance and max4',s['spent']<=s['granted']<=4)
def expire(s,actual):
    expected=[w for w in s['queue'].values() if w['due']==s['slot']]
    ck('exact overdue work IDs not revived',sorted(x['id'] for x in actual)==sorted(x['id'] for x in expected))
    for w in expected:
        s['expired']+=1;s['expired_ids'].add(w['id']);s['max_wait']=max(s['max_wait'],s['slot']-w['arrived']);s['queue'].pop(w['id'])
    ck('no expired work remains in queue',all(w['due']>s['slot'] for w in s['queue'].values()))
def final_counts(s):
    return {k:s[k] for k in ('valid_work','expired','newlearn_success','work_attempts','unknown_work','rejected_work','waits','declines','answers','max_wait','competition','spent')}|{'paid':s['spent'],'uncompleted':len(s['queue']),'unused_learned':len(s['learned']-s['used']),'pending':bool(s['pending'])}
def audit_state(st,s):
    r=st['resource']
    ck('native grant4 conserved and no source/world effect',r['renewable'] and r['enabled'] and r['total_granted']==s['granted'] and r['remaining']==s['granted']-s['spent'] and r['spent']==r['serial']==s['spent'] and st['activity_enabled'] and st['activity_operations']==s['spent'] and st['sequence']==st['evidence_order']==st['experience_count']==0 and not st['goal_active'] and not st['native_pending_effect'])
    ck('native bounded actor and activity state bytes',0<st['own_bytes']<=32768 and 0<=st['management_bytes'] and 0<=st['policy_bytes'] and st['combined_management_bytes']==st['management_bytes']+st['policy_bytes']<=8192)
    ck('actual unknown observations and exact pending native id',r['observation']==s['unknown_obs'] and (r['pending_id'] or '')==(s['pending']['qid'] if s['pending'] else '') and (r['pending_phrase'] or '')==(s['pending']['phrase'] if s['pending'] else ''))
    ck('native exact own binding set',len(st['bindings'])==len(s['known']) and {b['phrase']:b['op'] for b in st['bindings']}==s['known'])
    for b in st['bindings']:
        c=s['binding_counts'][b['phrase']]
        ck('actual binding uses and successful/unresolved receipts',b['uses']==sum(c.values()) and b['successes']==c['accepted'] and b['unresolved']==c['unknown']+c['rejected'])
    ck('actual own needs exact retained state and counts',len(st['needs'])==len(s['needs']) and {n['phrase'] for n in st['needs']}==set(s['needs']))
    for n in st['needs']:
        a=s['needs'][n['phrase']]
        ck('actual native own unknown admission and chronology',n['seen']==a['seen'] and n['first_seen']==a['first'] and n['last_seen']==a['last'] and n['state']==a['state'])
    ck('actual private queue and recent own inputs',len(st['queue'])==len(s['queue']) and {q['id']:q for q in st['queue']}==s['queue'] and st['recent']==list(s['recent']))
    ck('actual opportunity chronology native state',st['slot']==s['slot'] and st['seen_arrivals']==s['arrivals'])
    for f in st['functions']:
        c=s['function_counts'][f['op']]
        ck('actual native function history from receipts',f['attempts']==sum(c.values()) and f['successes']==c['accepted'] and f['unresolved']==c['unknown'] and f['rejected']==c['rejected'])
def audit_counters(c,s,terminal=False):
    wait=s['max_wait']
    if terminal:wait=max([wait]+[24-w['arrived'] for w in s['queue'].values()])
    check={'arrivals':s['arrivals'],'known_arrivals':s['known_arrivals'],'unknown_arrivals':s['unknown_arrivals'],'unknown_unadmitted':s['unknown_unadmitted'],'native_unknown_observations':s['unknown_obs'],'work_slots':s['work_attempts'],'teach_slots':s['spent'],'wait_slots':s['waits'],'competition_slots':s['competition'],'valid_work':s['valid_work'],'expired':s['expired'],'unknown_work':s['unknown_work'],'failed_work':s['rejected_work'],'newlearn_success':s['newlearn_success'],'paid':s['spent'],'max_wait':wait,'teacher_answers':s['answers'],'teacher_declines':s['declines'],'teacher_rejected':0,'uncompleted':len(s['queue']) if terminal else 0,'learned_unused':len(s['learned']-s['used']) if terminal else 0,'learned_unattempted':len(s['learned']-s['learned_attempted']) if terminal else 0,'learned_count':len(s['learned']),'newlearn_success_forms':len(s['used'])}
    ck('actual independently reconstructed counters',all(c[k]==v for k,v in check.items()))
    for k,source in [('work_by_op','work_by_op'),('valid_by_op','op_succ'),('newlearn_valid_by_op','newlearn_valid_by_op'),('initial_valid_by_op','initial_valid_by_op')]:
        ck('actual per-operation counters',all(c[k][op]==s[source][op] for op in C))
    ck('actual distinct attempted/scored/expired work IDs',set(c['attempted_ids'])==s['used_ids'] and len(c['attempted_ids'])==len(s['used_ids']) and set(c['expired_ids'])==s['expired_ids'] and len(c['valid_ids'])==len(set(c['valid_ids']))==s['valid_work'] and set(c['valid_ids'])==s['valid_ids'])
    ck('real learned/attempted/used forms',set(c['learned_phrases'])==s['learned'] and set(c['learned_attempted_phrases'])==s['learned_attempted'] and set(c['learned_success_phrases'])==s['used'])
    return check
# Pair coordination reconstructions. Pure raw audit, no strategy/native re-execution.
import math
A=('A','B');RELEASE={2:0,6:1,10:0,14:1}
def initial_pool():return {'unreleased':4,'pool':0,'reserved_a':0,'reserved_b':0,'allocated_a':0,'allocated_b':0,'slot':0,'last_transfer_slot':0}
def signal(s):
    if s['pending'] or s['granted']>s['spent'] or s['granted']>=4:return 'NONE'
    elig=[n for p,n in s['needs'].items() if n['state'] in ('unresolved','expired') and p not in s['known']]
    return 'REPEATED' if any(n['seen']>=2 for n in elig) else 'REQUEST' if elig else 'NONE'
def can_receive(s):return not s['pending'] and s['spent']==s['granted'] and s['granted']<4
def allocation_view(p,actors,k,slot):
    return {'slot':slot,'can_receive':[can_receive(s) for s in actors],'available':[p['reserved_a']>0,p['reserved_b']>0] if k=='B0' else [p['pool']>0]*2,'signals':[signal(s) for s in actors],'allocated':[p['allocated_a'],p['allocated_b']]}
def choose_allocation(k,v,priority):
    eligible=[i for i in range(2) if v['available'][i] and v['can_receive'][i] and (k=='B0' or v['signals'][i]!='NONE')]
    if not eligible:return -1,False
    if len(eligible)==1:return eligible[0],False
    if k=='B0':return min(eligible,key=lambda i:(2+4*i+8*v['allocated'][i])),False
    if k=='B1':return priority,True
    if k=='B3' and v['signals'][0]!=v['signals'][1]:return int(v['signals'][1]=='REPEATED'),False
    if v['allocated'][0]!=v['allocated'][1]:return min(eligible,key=lambda i:v['allocated'][i]),False
    return priority,True
def audit_pool(raw,p,actors):
    ck('shared ledger exact and bounded',all(raw[k]==v for k,v in p.items()) and raw['shared_bytes']==raw['pool_bytes']+raw['allocator_bytes']<=2048)
    ck('actual legal grant conservation',p['unreleased']+p['pool']+sum(s['granted'] for s in actors)==4 and p['allocated_a']==actors[0]['granted'] and p['allocated_b']==actors[1]['granted'])
    ck('reserved pool nonnegative, no duplicate grant',all(v>=0 for v in p.values()) and p['reserved_a']+p['reserved_b']<=p['pool'])
def exp_pending(x,s):
    p=s['pending']
    if p is None:return x is None
    return x is not None and x['question_id']==p['qid'] and x['phrase']==p['phrase'] and x['due']==p['due'] and x['response']==p['response'] and x.get('op')==(p['op'] if p['response']=='answer' else None)
def semantic_state(st):return {k:v for k,v in st.items() if k not in ('management_bytes','combined_management_bytes')}
def actor_semantic_sig(r,source):
    # Compare actual input/operation/grant/action/responses, not relabelled qid or context text.
    n=r['kind'];slot=r['slot']
    if n=='observation_receipt':return (slot,source,n,r['event_id'],r['phrase'],r['known'],r.get('op'),r.get('due'),r['native']['action'],r['native']['seen'])
    if n=='step_receipt':return (slot,source,n,r['action'],r['work_id'],r['phrase'],r.get('op'),r['functional']['status'],r['learning']['action'],r['learning']['phrase'],r['valid_work'],r['newly_learned_work'])
    if n=='response_receipt':return (slot,source,n,r['response']['phrase'],r['response']['response'],r['response'].get('op'),r['status'])
    if n=='expiry_receipt':return (slot,source,n,tuple((w['id'],w['phrase'],w['due'],w['op']) for w in r['expired']))
    return None
# Actual driver fields are prospectively reconciled at source freeze, before input.
formal={};swap={};branches={};starts={};iv_end={};iv_none=set();controls=[];swap_reports={};config=None;summary=None;rawcounts=collections.Counter();by_pair={};plain={};model_snapshots={};pre_raw={};peak_own=peak_mgmt=peak_shared=0

def update_peaks(st):
    global peak_own,peak_mgmt
    peak_own=max(peak_own,st['own_bytes']);peak_mgmt=max(peak_mgmt,st['combined_management_bytes']);
def audit_actor_snapshot(x,s,terminal=False):
    audit_state(x['state'],s);update_peaks(x['state']);audit_counters(x['counters'],s,terminal)
    ck('actor actual private outstanding and uncompleted queue',exp_pending(x.get('external_pending'),s) and {w['id']:w for w in x['uncompleted']}==s['queue'])
def process_pair(ev,eid,k,scope,side=None):
    global peak_shared
    start=ev[0];endrow=ev[-1];swap_scope=scope=='swap';source=['B','A'] if swap_scope else ['A','B'];forced=None;kind=k
    if scope=='intervention':
        saved=model_snapshots[eid];actors,p,priority,source=copy.deepcopy(saved['actors']),copy.deepcopy(saved['pool']),saved['priority'],saved['source']
        for i,x in enumerate(start['actors']):audit_actor_snapshot(x,actors[i])
        audit_pool(start['pool'],p,actors)
        par=starts[eid]
        ck('actual exact visible two-native prestate clone',start['prestate_sha']==par['prestate_sha'] and start['view']==par['view'] and start['tie_priority']==par['tie_priority']==priority and all(semantic_state(a['state'])==semantic_state(b['state']) and a['counters']==b['counters'] and a['external_pending']==b['external_pending'] and a['context']==b['context'] for a,b in zip(start['actors'],par['actors'])))
        forced=start['forced_recipient'];ck('actual intervention forced allocation correct',forced==par['repeated_recipient' if side=='left' else 'request_recipient'])
        slot=p['slot'];ph=['observed','observed'];pair_phase='allocation';first_branch=True
    else:
        actors=[new_state((eid,x)) for x in source];p=initial_pool();priority=(1-priorities[eid]) if swap_scope else priorities[eid];slot=0;ph=['end','end'];pair_phase='closed';first_branch=False
        ck('new independent pair scope and source contexts',start['kind']=='pair_start' and start['priority']==priority and start['actor_order']==(['B','A'] if swap_scope else ['A','B']))
        for i,x in enumerate(start['actors']):audit_actor_snapshot(x,actors[i])
        audit_pool(start['pool'],p,actors)
    contexts=[x['context'] for x in start['actors']]
    ck('two own identities restricted and distinct context',all(x['actor']==x['owner']==A[i] and x['source_actor']==source[i] for i,x in enumerate(start['actors'])) and len(set(contexts))==2)
    commits=[None,None];pending_arr=[None,None];expected=[None,None];native_last=[x['state'] for x in start['actors']];allocation=None;allocs=[];sigs=[];comp=0;alloc_pre=None
    for r in ev[1:]:
        n=r['kind'];i=A.index(r['actor']) if r.get('actor') in A else None
        if i is not None:
            s=actors[i];key=(eid,source[i]);ck('actor real identity, source and epoch fixed',r['actor']==r['owner']==A[i] and r['source_actor']==source[i] and r['context']==contexts[i])
        if n=='slot_open':
            if pair_phase=='closed':slot+=1;pair_phase='observe'
            ck('next actual actor opportunity',pair_phase=='observe' and ph[i]=='end' and r['slot']==slot==s['slot']+1)
            s['slot']+=1;ph[i]='response_due' if s['pending'] and s['pending']['due']==slot else 'arrival'
        elif n=='response_commit':
            ck('native due teacher commit before actor arrivals',ph[i]=='response_due');commits[i]=r['response'];ph[i]='response_receipt'
        elif n=='response_receipt':
            ck('teacher receipt exact committed content',ph[i]=='response_receipt' and r['response']==commits[i]);response(s,key,commits[i],r);commits[i]=None;ph[i]='arrival'
        elif n=='arrival_commit':
            ck('externally supplied current arrival first',ph[i]=='arrival' and r['event_id']==s['arrivals']+1);pending_arr[i]=r;ph[i]='observation'
        elif n=='observation_receipt':
            ck('exact actor observation receipt follows commitment',ph[i]=='observation' and all(r[z]==pending_arr[i][z] for z in ('event_id','form_id','phrase')) and r['form_id']==seq[key][r['event_id']-1]);arrive(s,key,r['event_id'],r['phrase'],r);pending_arr[i]=None;ph[i]='observed' if s['arrivals']%2==0 else 'arrival'
        elif n=='release_commit':
            ck('both actual actors observed before fixed release',ph==['observed','observed'] and pair_phase=='observe' and r['slot']==slot);audit_pool(r['pool'],p,actors);pair_phase='release'
        elif n=='release_receipt':
            ck('actual release receipt one per slot',pair_phase=='release');p['slot']=slot
            if slot in RELEASE:
                p['unreleased']-=1;p['pool']+=1
                if k=='B0':p['reserved_a' if RELEASE[slot]==0 else 'reserved_b']+=1
            audit_pool(r['pool'],p,actors);pair_phase='allocation'
        elif n=='allocation_commit':
            v=allocation_view(p,actors,kind,slot);ck('actual bounded private signal and lawful allocation view',pair_phase=='allocation' and r['view']==v and r['tie_priority']==priority);audit_pool(r['pool'],p,actors)
            legal=[v['can_receive'][i] and v['available'][i] and v['signals'][i]!='NONE' for i in range(2)]
            if all(legal):comp+=1
            if scope=='formal' and k=='B3' and eid not in model_snapshots and all(legal) and p['pool']==1 and v['signals'][0]!=v['signals'][1] and slot<=20:
                model_snapshots[eid]={'actors':copy.deepcopy(actors),'pool':copy.deepcopy(p),'priority':priority,'source':source.copy()};pre_raw[eid]={'view':v,'state':native_last.copy(),'slot':slot,'contexts':contexts.copy()}
            recipient,tie=choose_allocation(kind,v,priority)
            if forced is not None:ck('only first legal different strength forced allocation',r['forced'] and all(legal) and v['signals'][0]!=v['signals'][1] and forced in (0,1));recipient=forced;tie=False;forced=None
            else:ck('ordinary allocation not forced',not r['forced'])
            ck('actual allocation matches prospective fixed strategy',r['recipient']==recipient);alloc_pre=(recipient,tie,v);pair_phase='allocation_receipt'
        elif n=='allocation_receipt':
            ck('exact accepted actual allocation before any actor action',pair_phase=='allocation_receipt' and r['recipient']==alloc_pre[0] and r['transferred']==(alloc_pre[0]>=0));recipient,tie,v=alloc_pre
            if recipient>=0:
                actors[recipient]['granted']+=1;p['pool']-=1;p['allocated_a' if recipient==0 else 'allocated_b']+=1;p['last_transfer_slot']=slot
                if k=='B0':p['reserved_a' if recipient==0 else 'reserved_b']-=1
                if tie:priority=1-recipient
            audit_pool(r['pool'],p,actors);ck('allocator tie updates only actual successful ties',r['tie_priority']==priority)
            # actor_resources is two actual native resource ledgers in A/B order
            for j,q in enumerate(r['actor_resources']):
                ss=actors[j];q=q.get('resource',q)
                ck('native post-grant exact private conservation',q['total_granted']==ss['granted'] and q['spent']==ss['spent'] and q['remaining']==ss['granted']-ss['spent'])
            allocs.append(recipient if not swap_scope or recipient==-1 else 1-recipient);pair_phase='act';ph=['decision','decision'];alloc_pre=None
        elif n=='decision_commit':
            ck('own decision only after allocation',pair_phase=='act' and ph[i]=='decision');v=audit_view(r['view'],s);expected[i]=v
            if v['work_legal'] and v['teach_legal']:s['competition']+=1
            act='WORK' if v['work_legal'] else 'TEACH' if v['teach_legal'] else 'WAIT'
            ck('fixed native internal B2 work-first',r['action']==act);commits[i]=r;ph[i]='step'
        elif n=='step_receipt':
            ck('actual native actor step follows B2 decision',ph[i]=='step' and r['action']==commits[i]['action']);action(s,key,A[i],commits[i]['action'],expected[i],r,contexts[i])
            ck('actual successful work only accepted, learned attempt separate',r['valid_work']==(r['action']=='WORK' and r['functional']['status']=='accepted') and r['newly_learned_work']==(r['action']=='WORK' and r['phrase'] in s['learned']))
            ck('actual native outstanding schedule only after payment',exp_pending(r.get('external_pending'),s));ph[i]='expiry';commits[i]=None
        elif n=='expiry_receipt':ck('expiry after exactly one actual activity',ph[i]=='expiry');expire(s,r['expired']);ph[i]='slot_end'
        elif n=='slot_end':
            ck('actual actor opportunity closure',ph[i]=='slot_end' and r['slot']==slot);audit_counters(r['counters'],s);ck('actual actor outstanding schedule',exp_pending(r.get('external_pending'),s));ph[i]='end'
        elif n=='pair_slot_end':
            ck('both actual opportunities exactly completed',ph==['end','end'] and pair_phase=='act');audit_pool(r['pool'],p,actors);pair_phase='closed'
            if first_branch:kind='B2';first_branch=False
        elif n=='pair_end':
            ck('terminal pair complete exact denominators',slot==24 and pair_phase=='closed' and ph==['end','end'] and all(s['arrivals']==48 and s['work_attempts']+s['spent']+s['waits']==24 for s in actors));audit_pool(r['pool'],p,actors)
            for j,x in enumerate(r['actors']):audit_actor_snapshot(x,actors[j],True)
        else:ck('recognized actual pair evidence',False)
        if i is not None and 'state' in r:audit_state(r['state'],s);update_peaks(r['state']);native_last[i]=r['state']
        if i is not None:
            sig=actor_semantic_sig(r,source[i]);
            if sig is not None:sigs.append(sig)
        if 'pool' in r:peak_shared=max(peak_shared,r['pool']['shared_bytes'])
    return {'end':endrow,'allocs':allocs,'sigs':sorted(sigs,key=str),'comp':comp,'stats':[x['counters'] for x in endrow['actors']],'contexts':contexts,'priority':priority}
