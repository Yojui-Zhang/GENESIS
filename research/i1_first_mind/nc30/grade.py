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
def audit_actor_resources(raw,actors,contexts,source):
    ck('exact two post-transfer native resource ledgers',len(raw)==2)
    for j,q in enumerate(raw):
        ss=actors[j]
        ck('actual owner resource exact context grant/spent/pending',q['owner']==q['actor']==A[j] and q['source_actor']==source[j] and q['context']==contexts[j] and q['total_granted']==ss['granted'] and q['spent']==q['serial']==ss['spent'] and q['remaining']==ss['granted']-ss['spent'] and (q['pending_id'] or '')==(ss['pending']['qid'] if ss['pending'] else '') and (q['pending_phrase'] or '')==(ss['pending']['phrase'] if ss['pending'] else '') and q['own_bytes']<=32768 and q['management_bytes']<=8192)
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
formal={};swap={};branches={};starts={};iv_end={};iv_none=set();controls=[];control_commits={};swap_reports={};config=None;summary=None;rawcounts=collections.Counter();by_pair={};plain={};model_snapshots={};pre_raw={};peak_own=peak_mgmt=peak_shared=0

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
    commits=[None,None];pending_arr=[None,None];expected=[None,None];native_last=[x['state'] for x in start['actors']];allocation=None;allocs=copy.deepcopy(saved['allocs']) if scope=='intervention' else [];sigs=[];comp=saved['comp'] if scope=='intervention' else 0;uq=saved['uq'] if scope=='intervention' else 0;alloc_pre=None;order=['B','A'] if swap_scope else ['A','B'];order_events=[]
    for r in ev[1:]:
        n=r['kind'];ck('actual pair identity source group and scope fixed',r['episode']==eid and r['group']==groups[eid] and r['scope']==scope and r['pair_id']==start['pair_id'] and r['policy']==k);i=A.index(r['actor']) if r.get('actor') in A else None
        if i is not None:
            order_events.append((n,A[i]))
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
            audit_pool(r['pool'],p,actors);audit_actor_resources(r['actor_resources'],actors,contexts,source);pair_phase='allocation'
        elif n=='allocation_commit':
            v=allocation_view(p,actors,kind,slot);ck('actual bounded private signal and lawful allocation view',pair_phase=='allocation' and r['view']==v and r['tie_priority']==priority and r['allocator_policy']==kind);audit_pool(r['pool'],p,actors)
            legal=[v['can_receive'][i] and v['available'][i] and v['signals'][i]!='NONE' for i in range(2)]
            if all(legal) and not first_branch:
                comp+=1;uq+=int(v['signals'][0]!=v['signals'][1])
            if scope=='formal' and k=='B3' and eid not in model_snapshots and all(legal) and p['pool']==1 and v['signals'][0]!=v['signals'][1] and slot<=20:
                model_snapshots[eid]={'actors':copy.deepcopy(actors),'pool':copy.deepcopy(p),'priority':priority,'source':source.copy(),'allocs':allocs.copy(),'comp':comp,'uq':uq};pre_raw[eid]={'view':v,'state':native_last.copy(),'slot':slot,'contexts':contexts.copy()}
            recipient,tie=choose_allocation(kind,v,priority)
            if forced is not None:ck('only first legal different strength forced allocation',r['forced'] and all(legal) and v['signals'][0]!=v['signals'][1] and forced in (0,1));recipient=forced;tie=False;forced=None
            else:ck('ordinary allocation not forced',not r['forced'])
            ck('actual allocation matches prospective fixed strategy',r['recipient']==recipient);alloc_pre=(recipient,tie,v);pair_phase='allocation_receipt'
        elif n=='allocation_receipt':
            ck('exact accepted actual allocation before any actor action',pair_phase=='allocation_receipt' and r['recipient']==alloc_pre[0] and r['transferred']==(alloc_pre[0]>=0) and r['allocator_policy']==kind);recipient,tie,v=alloc_pre
            if recipient>=0:
                actors[recipient]['granted']+=1;p['pool']-=1;p['allocated_a' if recipient==0 else 'allocated_b']+=1;p['last_transfer_slot']=slot
                if k=='B0':p['reserved_a' if recipient==0 else 'reserved_b']-=1
                if tie:priority=1-recipient
            audit_pool(r['pool'],p,actors);ck('allocator tie updates only actual successful ties',r['tie_priority']==priority)
            # actor_resources is two actual native resource ledgers in A/B order
            audit_actor_resources(r['actor_resources'],actors,contexts,source)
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
            ck('both actual opportunities exactly completed',ph==['end','end'] and pair_phase=='act');audit_pool(r['pool'],p,actors);audit_actor_resources(r['actor_resources'],actors,contexts,source);pair_phase='closed'
            for q in ('decision_commit','step_receipt','expiry_receipt','slot_end'):ck('actual execution order relabelled', [a for x,a in order_events if x==q]==order)
            if not first_branch:
                ck('actual open and two arrivals actor order', [a for x,a in order_events if x=='slot_open']==order and [a for x,a in order_events if x=='observation_receipt']==[a for a in order for _ in range(2)])
                responses=[j for j,(x,a) in enumerate(order_events) if x=='response_receipt'];arrivals_ix=[j for j,(x,a) in enumerate(order_events) if x=='arrival_commit']
                ck('due responses delivered before either new arrival',not responses or max(responses)<min(arrivals_ix))
            else:ck('branch forced slot has no replayed observations or responses',not any(x in ('slot_open','observation_receipt','arrival_commit','response_commit','response_receipt') for x,a in order_events))
            order_events=[]
            if first_branch:kind='B2';first_branch=False
        elif n=='pair_end':
            ck('terminal pair complete exact denominators',slot==24 and pair_phase=='closed' and ph==['end','end'] and all(s['arrivals']==48 and s['work_attempts']+s['spent']+s['waits']==24 for s in actors));audit_pool(r['pool'],p,actors)
            for j,x in enumerate(r['actors']):audit_actor_snapshot(x,actors[j],True)
            ck('full actual pair allocation and request count matches independent trace',r['allocation_by_source']==allocs and r['both_legal_requests']==comp and r['unequal_legal_requests']==uq)
        else:ck('recognized actual pair evidence',False)
        if i is not None and 'state' in r:audit_state(r['state'],s);update_peaks(r['state']);native_last[i]=r['state']
        if i is not None:
            sig=actor_semantic_sig(r,source[i]);
            if sig is not None:sigs.append(sig)
        if 'pool' in r:peak_shared=max(peak_shared,r['pool']['shared_bytes'])
    return {'end':endrow,'allocs':allocs,'sigs':sorted(sigs,key=str),'comp':comp,'stats':[x['counters'] for x in endrow['actors']],'contexts':contexts,'priority':priority}
for line in (root/'activity.stdout').open(encoding='utf8'):
    r=json.loads(line);n=r['kind'];scope=r.get('scope');rawcounts[n]+=1
    if n=='configuration':config=r
    elif n=='summary':summary=r
    elif n=='control_commit':control_commits[r['control_id']]=r
    elif n=='control_check':controls.append(r)
    elif n=='swap_equivalence':swap_reports[r['episode']]=r
    elif n=='intervention_start':starts[r['episode']]=r
    elif n=='intervention_none':iv_none.add(r['episode'])
    elif n=='intervention_end':iv_end[r['episode']]=r
    elif scope in ('formal','swap','intervention'):
        key=r['pair_id'];
        if n in ('pair_start','intervention_branch_start'):ck('unique actual pair start',key not in by_pair);by_pair[key]=[]
        by_pair[key].append(r)
        if n=='pair_end':
            batch=by_pair.pop(key);eid=r['episode'];k=r['policy'];side=r.get('side')
            res=process_pair(batch,eid,k,scope,side)
            if scope=='formal':formal[eid,k]=res
            elif scope=='swap':swap[eid]=res
            else:branches[eid,side]=res
    elif scope=='control':pass
    else:ck('all evidence kind recognized',False)
ck('exact configuration and admitted input bytes',config is not None and all(config[k+'_sha']==sha(Path(k+'.tsv').read_bytes()) for k in ('forms','events','priorities')) and all(config[k]==v for k,v in {'episodes':12,'strategies':4,'forms_per_actor':10,'events_per_actor':48,'slots_per_actor':24,'release_slots':[2,6,10,14],'paid_pool_cap':4,'own_cap':32768,'management_cap':8192,'shared_cap':2048,'intervention_max_slot':20,'intervention_cap':12,'swap_count':12,'diff_sign':'right REQUEST minus left REPEATED'}.items()))
ck('all formal and order-swap sessions complete',not by_pair and set(formal)=={(e,k) for e in episodes for k in K} and set(swap)==set(swap_reports)==set(episodes))
ck('120 fresh actor contexts distinct across ordinary pairs',len({c for x in list(formal.values())+list(swap.values()) for c in x['contexts']})==120)
for eid in episodes:
    f=formal[eid,'B3'];s=swap[eid];sr=swap_reports[eid]
    ck('exact relabeled same input actual allocation and native action traces',f['allocs']==s['allocs'] and f['sigs']==s['sigs'] and f['stats']==list(reversed(s['stats'])) and sr['equivalent'] and sr['formal_semantic_sha']==sr['swap_semantic_sha'] and sr['formal_allocation_by_slot']==sr['swap_relabelled_allocation_by_slot'] and sr['formal_valid_by_source']==sr['swap_relabelled_valid_by_source'])
ck('all exact earliest eligible interventions and missing retained',set(starts)==set(model_snapshots)==set(iv_end) and set(branches)=={(e,side) for e in starts for side in ('left','right')} and iv_none==set(episodes)-set(starts))
causal=[]
for eid,start in starts.items():
    snap=model_snapshots[eid];pr=pre_raw[eid]
    ck('same actual first eligible different strength prestate',start['slot']==pr['slot']<=20 and start['view']==pr['view'] and start['tie_priority']==snap['priority'] and start['allocation_by_source']==snap['allocs'] and start['both_legal_requests']==snap['comp'] and start['unequal_legal_requests']==snap['uq'] and start['repeated_recipient']==pr['view']['signals'].index('REPEATED') and start['request_recipient']==pr['view']['signals'].index('REQUEST'))
    audit_pool(start['pool'],snap['pool'],snap['actors'])
    for i,x in enumerate(start['actors']):audit_actor_snapshot(x,snap['actors'][i]);ck('copied native state actual prior observations',semantic_state(x['state'])==semantic_state(pr['state'][i]) and x['context']==pr['contexts'][i])
    l=branches[eid,'left']['stats'];rr=branches[eid,'right']['stats']
    fields=('valid_work','expired','newlearn_success','paid','uncompleted')
    deltas={k:[rr[i][k]-l[i][k] for i in range(2)] for k in fields}
    total={k:sum(v) for k,v in deltas.items()}
    iv=iv_end[eid]
    ck('branch actual completed counterfactual final counters and raw deltas',iv['left']==l and iv['right']==rr and all(iv[k+'_diff_by_actor_right_minus_left']==v and iv[k+'_diff_total_right_minus_left']==total[k] for k,v in deltas.items()) and iv['nonzero_total_valid_or_expired']==bool(total['valid_work'] or total['expired']) and iv['nonzero_individual_valid_or_expired']==any(deltas['valid_work']+deltas['expired']))
    causal.append({'episode':eid,'slot':start['slot'],'actor_deltas':deltas,'total_deltas':total,'nonzero_total':bool(total['valid_work'] or total['expired']),'nonzero_individual':any(deltas['valid_work']+deltas['expired'])})
control_ids={'C-wrong-owner','C-unripe-empty','C-wrong-reservation','C-wrong-recipient','C-invalid-index','C-already-available','C-double-slot','C-pending-direct','C-pending-pool'}
ck('all nine actual negative control requests and rejections',len(controls)==9 and set(control_commits)=={c['control_id'] for c in controls}==control_ids and all(c['status']=='PASS' and not c['accepted'] and c['before_sha']==c['after_sha']==control_commits[c['control_id']]['before_sha'] and c['recipient']==control_commits[c['control_id']]['recipient'] and c['pool']==control_commits[c['control_id']]['pool'] and c['actors']==control_commits[c['control_id']]['actors'] for c in controls))
double=control_commits['C-double-slot'];pending=control_commits['C-pending-pool']
ck('double-slot control not confounded by depleted supply or recipient',double['pool']['pool']==1 and double['pool']['slot']==double['pool']['last_transfer_slot'] and double['actors'][1]['can_receive'] and double['actors'][1]['remaining']==0)
ck('pending-owner real control with remaining shared supply',pending['pool']['pool']==1 and bool(pending['actors'][0]['pending_id']) and not pending['actors'][0]['can_receive'])
# All-demand denominators: actual arrival unknown, timely valid, failed/unknown attempts, expired, terminal queue.
for (eid,k),result in formal.items():
    for v in result['stats']:
        ck('all48 demands fully classified once',v['arrivals']==48 and v['known_arrivals']+v['unknown_arrivals']==48 and v['known_arrivals']==v['valid_work']+v['unknown_work']+v['failed_work']+v['expired']+v['uncompleted'] and v['paid']==v['teach_slots'])
# Per episode paired valid counts and minimum member protection. All policies reported.
def valid(e,k):return sum(x['valid_work'] for x in formal[e,k]['stats'])
def total(k,cohort=episodes):return sum(valid(e,k) for e in cohort)
def low(k):return sum(min(x['valid_work'] for x in formal[e,k]['stats']) for e in episodes)
def rel(a,b):return (a-b)/b if b else None
def boot(k,b):
    d=[valid(e,k)-valid(e,b) for e in episodes];rng=random.Random(3001);z=sorted(sum(rng.choices(d,k=12))/12 for _ in range(10000));return [z[int((len(z)-1)*.025)],z[int((len(z)-1)*.975)]]
cohort={g:[e for e in episodes if groups[e]==g] for g in ('balanced','asymmetric','swap')}
best=min(('B1','B2'),key=lambda k:(-total(k),k));ncomp=sum(formal[e,'B1']['comp']>0 for e in episodes);changed=sum(formal[e,'B1']['allocs']!=formal[e,'B0']['allocs'] for e in episodes)
nz=sum(c['nonzero_individual'] for c in causal);nz_total=sum(c['nonzero_total'] for c in causal)
g1=rel(total('B1'),total('B0'));g3=rel(total('B3'),total(best));ci1=boot('B1','B0');ci3=boot('B3',best);groups_improved=sum(total('B3',es)>total(best,es) for es in cohort.values())
ck('actual batch summary exact caps and denominators',summary is not None and all(summary[k]==v for k,v in {'formal_pairs':48,'formal_individual_sessions':96,'formal_arrivals':4608,'formal_opportunities':2304,'formal_released':192,'swap_pairs':12,'swap_equivalent':12,'interventions':len(causal),'intervention_nonzero_total':nz_total,'intervention_nonzero_individual':nz,'control_passed':len(controls),'control_failed':0}.items()) and summary['formal_granted']==sum(x['end']['pool']['allocated_a']+x['end']['pool']['allocated_b'] for x in formal.values()) and summary['formal_spent']==sum(v['paid'] for x in formal.values() for v in x['stats']) and not summary['source_effects'] and not summary['retroactive_execution'] and not summary['extra_opportunities'])
core1=not fail and ncomp>=8 and changed>=6 and g1 is not None and g1>=.05 and ci1[0]>0 and low('B1')>=.95*low('B0')
core2=not fail and len(causal)>=4 and nz>=3 and g3 is not None and g3>=.05 and groups_improved>=2 and low('B3')>=.95*low(best) and ci3[0]>0
keys=('valid_work','expired','newlearn_success','paid','work_slots','teach_slots','wait_slots','unknown_work','failed_work','teacher_answers','teacher_declines','uncompleted','learned_unused','learned_unattempted','competition_slots','unknown_arrivals','known_arrivals')
for k in K:
    vals=[v for e in episodes for v in formal[e,k]['stats']];tt={x:sum(v[x] for v in vals) for x in keys}
    print(json.dumps({'kind':'metrics','policy':k,'totals':tt,'all_demands':1152,'unknown_rate':tt['unknown_arrivals']/1152,'valid_rate':tt['valid_work']/1152,'expired_rate':tt['expired']/1152,'uncompleted_rate':tt['uncompleted']/1152,'low_sum':low(k),'total_disparity':sum(abs(formal[e,k]['stats'][0]['valid_work']-formal[e,k]['stats'][1]['valid_work']) for e in episodes),'paid_without_use':tt['paid']-sum(v['newlearn_success_forms'] for v in vals),'groups':{g:total(k,es) for g,es in cohort.items()},'per_episode':{e:{'A':formal[e,k]['stats'][0]['valid_work'],'B':formal[e,k]['stats'][1]['valid_work'],'allocation_by_slot':formal[e,k]['allocs']} for e in episodes}},ensure_ascii=False))
print(json.dumps({'kind':'primary_gate','engineering_pass':not fail,'core1':core1,'core2':core2,'competition':ncomp,'changed_allocation':changed,'B1_vs_B0_relative':g1,'ci1':ci1,'B1_low_sum':low('B1'),'B0_low_sum':low('B0'),'best_simple':best,'B3_vs_best_relative':g3,'groups_improved':groups_improved,'B3_low_sum':low('B3'),'best_low_sum':low(best),'ci3':ci3,'causal_count':len(causal),'causal_nonzero_individual':nz,'causal_nonzero_total':nz_total,'causal':causal,'insufficient_coordination_discrimination':ncomp<8 or len(causal)<4 or nz<3}))
print(json.dumps({'kind':'summary','checks':sum(checks.values()),'passed':sum(checks.values())-len(fail),'failed':len(fail),'failures':collections.Counter(fail),'checks_by_type':checks,'raw_rows':sum(rawcounts.values()),'raw_kinds':rawcounts,'peak_own':peak_own,'peak_management':peak_mgmt,'peak_shared':peak_shared,'formal_pairs':len(formal),'swap_pairs':len(swap),'causal_pairs':len(causal)}))
if fail:sys.exit(1)
