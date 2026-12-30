"""NC31 independent raw-only native persistence and receipt reconstruction."""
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
ck('admitted fixed input cohort',len(forms)==len(seq)==12 and len(priorities)==len(groups)==6 and all(len(f)==10 for f in forms.values()) and all(len(v)==48 for v in seq.values()) and json.loads(Path('TEACHER_ADMISSION.json').read_text())['status']=='PASS')
def workkey(w):return w['due'],w['id']
def new_state(eid):
    f=forms[eid]
    return {'known':{x['phrase']:x['op'] for x in f.values() if x['response']=='initial'},'learned':set(),'used':set(),
            'needs':{},'recent':collections.deque(maxlen=12),'queue':{},'pending':None,'stale':{},'spent':0,'granted':0,'unknown_obs':0,'active':False,'epoch':'','known_ids':set(),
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
        s['known_arrivals']+=1;s['known_ids'].add(event)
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
    ck('native grant4 conserved and no source/world effect',r['renewable'] and r['enabled'] and r['total_granted']==s['granted'] and r['remaining']==s['granted']-s['spent'] and r['spent']==r['serial']==s['spent'] and st['activity_enabled']==s['active'] and st['activity_operations']==s['spent'] and st['sequence']==st['evidence_order']==st['experience_count']==0 and not st['goal_active'] and not st['native_pending_effect'])
    ck('native bounded actor and activity state bytes',0<st['own_bytes']<=32768 and 0<=st['management_bytes'] and st['management_bytes']==st['controller_management_bytes']+st['buffer_bytes']==st['combined_management_bytes']<=8192 and st['policy_bytes']==0)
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
    ck('actual opportunity chronology native state',st['slot']==s['slot'] and st['seen_arrivals']==s['arrivals'] and r['epoch']==s['epoch'])
    for name,key in [('known_mask','known_ids'),('attempted_mask','used_ids'),('valid_mask','valid_ids'),('expired_mask','expired_ids')]:ck('actual bounded native work custody mask',st[name]==sum(1<<(j-1) for j in s[key]))
    ck('native full bounded autobiography serialization',len(st['autobiography'])==st['autobio_count']<=32 and len(st['experiences'])==st['experience_count'] and st['belief_count']==0)
    for f in st['functions']:
        c=s['function_counts'][f['op']]
        ck('actual native function history from receipts',f['attempts']==sum(c.values()) and f['successes']==c['accepted'] and f['unresolved']==c['unknown'] and f['rejected']==c['rejected'])

import os,re,hashlib
A=('A','B');RELEASE={2:0,6:1,10:0,14:1}
def init_pool():return {'unreleased':4,'pool':0,'reserved_a':0,'reserved_b':0,'allocated_a':0,'allocated_b':0,'slot':0,'last_transfer_slot':0}
def poolcheck(raw,p,own):
    ck('actual pair checkpoint accounting exact release/owner pool',all(raw[k]==v for k,v in p.items()) and raw['shared_bytes']==raw['pool_bytes']+raw['allocator_bytes']<=2048)
    ck('all four authorized grant units conserved',p['unreleased']+p['pool']+sum(s['granted'] for s in own)==4 and p['allocated_a']==own[0]['granted'] and p['allocated_b']==own[1]['granted'])
def maskstate(s):return {k:sum(1<<(j-1) for j in s[v]) for k,v in [('known_mask','known_ids'),('attempted_mask','used_ids'),('valid_mask','valid_ids'),('expired_mask','expired_ids')]}
def need_signal(s):
    if s['pending'] or s['granted']>s['spent'] or s['granted']>=4:return 'NONE'
    elig=[n for p,n in s['needs'].items() if n['state'] in ('unresolved','expired') and p not in s['known']]
    return 'REPEATED' if any(n['seen']>=2 for n in elig) else 'REQUEST' if elig else 'NONE'
def can_receive(s):return not s['pending'] and s['spent']==s['granted'] and s['granted']<4
def choose_B0(p,own):
    v={'slot':p['slot'],'can_receive':[can_receive(s) for s in own],'available':[p['reserved_a']>0,p['reserved_b']>0],'signals':[need_signal(s) for s in own],'allocated':[p['allocated_a'],p['allocated_b']]}
    eligible=[i for i in range(2) if v['can_receive'][i] and v['available'][i]]
    return v,min(eligible,key=lambda i:2+4*i+8*v['allocated'][i]) if eligible else -1
def epoch_switch(s,epoch):
    # Match native public load/session expiration: no refund, no synthesized action.
    if s['pending']:
        q=s['pending'];s['stale'][q['qid']]=q;s['needs'][q['phrase']]['state']='expired';s['pending']=None
    ck('fresh actual epoch does not reuse previous authority',epoch!=s['epoch']);s['epoch']=epoch;s['active']=False
def new_model(eid,epoch):
    own=[new_state((eid,a)) for a in A]
    for i,s in enumerate(own):s['epoch']=epoch+'-'+A[i]
    return own,init_pool()
# Process/command provenance parsed independently of runtime or driver grade.
def checked_path(rel):
    p=(root/rel).resolve();ck('original path within admitted output directory',p.is_relative_to(root.resolve()));return p
def read_jsonl_bytes(p):
    return [(json.loads(line),sha(line)) for line in p.read_bytes().splitlines(keepends=True)]
def decode_commands(p):
    return [(l.decode('utf8').rstrip('\n').split('\t'),sha(l)) for l in p.read_bytes().splitlines(keepends=True)]
# Formal native pair reconstruction from independently admitted external input.
peak_own=peak_mgmt=peak_shared=0
def audit_result_state(st,own,p,buffers,responses):
    global peak_own,peak_mgmt,peak_shared
    ck('runtime actor and pool exact closed result',st['allocator']=='B0' and st['slot']==p['slot'] and st['active']==all(s['active'] for s in own) and st['tie_priority']==0 and len(st['actors'])==2)
    poolcheck(st['pool'],p,own);peak_shared=max(peak_shared,st['pool']['shared_bytes'])
    for i,x in enumerate(st['actors']):
        ck('actual own identity and legal epoch in every result',x['actor']==x['owner']==A[i] and x['context']==own[i]['epoch']);audit_state(x['state'],own[i]);peak_own=max(peak_own,x['state']['own_bytes']);peak_mgmt=max(peak_mgmt,x['state']['management_bytes'])
    ck('actual buffered inputs no hidden additions',len(st['buffers'])==2 and all(x['actor']==A[i] and x['arrivals']==buffers[i] and x['responses']==responses[i] for i,x in enumerate(st['buffers'])))
def actor_state_or_none(r):
    st=r.get('state');return st if isinstance(st,dict) and 'resource' in st else None
def event_sig(r):
    n=r['kind'];actor=r.get('actor');slot=r.get('slot')
    if n=='observation_receipt':return (slot,actor,n,r['event_id'],r['phrase'],r['known'],r.get('op'),r.get('due'),r['native']['action'],r['native']['seen'])
    if n=='step_receipt':return (slot,actor,n,r['action'],r['work_id'],r['phrase'],r.get('op'),r['functional']['status'],r['learning']['action'],r['learning']['phrase'],r['valid_work'])
    if n=='response_receipt':return (slot,actor,n,r['response'],r.get('op'),r['status'])
    if n=='expiry_receipt':return (slot,actor,n,tuple((w['id'],w['phrase'],w['due'],w['op']) for w in r['expired']))
    if n=='allocation_receipt':return (slot,None,n,r['recipient'],r['transferred'])
    return None
def check_resource_receipt(q,s):
    ck('actual resource receipt conserved and exact live native authorization',q['total_granted']==s['granted'] and q['remaining']==s['granted']-s['spent'] and q['spent']==q['serial']==s['spent'] and q['epoch']==s['epoch'] and q['observation']==s['unknown_obs'] and (q['pending_id'] or '')==(s['pending']['qid'] if s['pending'] else '') and (q['pending_phrase'] or '')==(s['pending']['phrase'] if s['pending'] else ''))
def process_advance(ev,eid,own,p,buffers,responses,nat,after_cut):
    global peak_own,peak_mgmt,peak_shared
    slot=p['slot']+1
    for i,s in enumerate(own):
        due=[q['qid'] for q in list(s['stale'].values())+([s['pending']] if s['pending'] else []) if q['due']==slot]
        ck('all actual due authorized/stale external responses submitted once',sorted(due)==sorted(q['question_id'] for q in responses[i]))
    ph=['open','open'];rc=[None,None];ac=[None,None];dc=[None,None];views=[None,None];observed=[0,0];received=[0,0];poolphase='observe';alloc=None;order=[];sigs=[]
    for r in ev:
        n=r['kind'];i=A.index(r['actor']) if r.get('actor') in A else None
        ck('actual event belongs to current logical opportunity',r['slot']==slot)
        if i is not None:
            s=own[i];key=(eid,A[i]);order.append((n,A[i]));ck('actual owner identity and current fresh epoch',r['actor']==r['owner']==A[i] and r['context']==s['epoch'])
        if n=='slot_open':ck('one actual next native open per actor',ph[i]=='open' and slot==s['slot']+1);s['slot']=slot;ph[i]='ready'
        elif n=='response_commit':ck('explicit external due submission before arrival',ph[i]=='ready' and received[i]<len(responses[i]) and all(r[k]==responses[i][received[i]][k] for k in ('question_id','response','op')));rc[i]=r;ph[i]='response'
        elif n=='response_receipt':
            q=rc[i];ck('actual native response exact external submission',ph[i]=='response' and all(r[k]==q[k] for k in ('question_id','response','op')));pending=s['pending'];qid=r['question_id']
            if pending and qid==pending['qid']:
                ck('valid actual teacher only scheduled same due',pending['due']==slot and r['response']==pending['response'] and r.get('op')==(pending['op'] if pending['response']=='answer' else None) and r['status']=='accepted');response(s,key,{'question_id':qid,'phrase':pending['phrase'],'due':slot,'response':r['response'],'op':r.get('op')},r)
            else:ck('stale old native answer rejected with no payment or knowledge',qid in s['stale'] and r['status']=='rejected' and s['stale'][qid]['due']==slot);nat['stale_reject']+=1
            check_resource_receipt(r['resource'],s);received[i]+=1;ph[i]='ready';rc[i]=None
        elif n=='arrival_commit':ck('actual explicit current arrival not invented or replayed',ph[i]=='ready' and received[i]==len(responses[i]) and observed[i]<2 and r['event_id']==s['arrivals']+1 and r['phrase']==buffers[i][observed[i]]);ac[i]=r;ph[i]='observation'
        elif n=='observation_receipt':
            q=ac[i];ck('exact real observation matches committed phrase',ph[i]=='observation' and r['event_id']==q['event_id'] and r['phrase']==q['phrase']);arrive(s,key,r['event_id'],r['phrase'],r);observed[i]+=1;ph[i]='observed' if observed[i]==2 else 'ready';ac[i]=None
            if after_cut:nat['seen_since_cut'][i].add(r['phrase'])
        elif n=='release_commit':ck('both actual actor observations before shared release',ph==['observed','observed'] and poolphase=='observe');poolcheck(r['pool'],p,own);poolphase='release'
        elif n=='release_receipt':
            ck('actual fixed release after commit',poolphase=='release');p['slot']=slot
            if slot in RELEASE:p['unreleased']-=1;p['pool']+=1;p['reserved_a' if RELEASE[slot]==0 else 'reserved_b']+=1
            poolcheck(r['pool'],p,own);poolphase='alloc'
        elif n=='allocation_commit':
            v,recipient=choose_B0(p,own);ck('actual fixed reference reservation choice and limited private signal',poolphase=='alloc' and r['view']==v and r['recipient']==recipient and r['tie_priority']==0);poolcheck(r['pool'],p,own);alloc=recipient;poolphase='transfer'
        elif n=='allocation_receipt':
            ck('actual allocation receipt exact and not auto-spent',poolphase=='transfer' and r['recipient']==alloc and r['transferred']==(alloc>=0) and r['tie_priority']==0)
            if alloc>=0:own[alloc]['granted']+=1;p['pool']-=1;p['reserved_a' if alloc==0 else 'reserved_b']-=1;p['allocated_a' if alloc==0 else 'allocated_b']+=1;p['last_transfer_slot']=slot
            poolcheck(r['pool'],p,own)
            for j,q in enumerate(r['actor_resources']):
                ck('actual post-transfer resource owner',q['actor']==q['owner']==A[j] and q['context']==own[j]['epoch']);check_resource_receipt(q['resource'],own[j])
            poolphase='act';ph=['decision','decision']
        elif n=='decision_commit':
            ck('own fixed B2 prospective decision after native grant',poolphase=='act' and ph[i]=='decision');v=audit_view(r['view'],s);act='WORK' if v['work_legal'] else 'TEACH' if v['teach_legal'] else 'WAIT';ck('fixed actual B2 only',r['action']==act);views[i]=v;dc[i]=r;ph[i]='step'
        elif n=='step_receipt':
            q=dc[i];ck('actual native activity receipt follows commitment',ph[i]=='step' and r['action']==q['action']);action(s,key,A[i],q['action'],views[i],r,s['epoch']);good=r['action']=='WORK' and r['functional']['status']=='accepted';ck('real effective work only actual accepted timely receipt',r['valid_work']==good)
            if after_cut and good:
                if r['phrase'] in nat['prior_learned'][i]:nat['restored_learn_success']+=1
                if r['work_id'] in nat['prior_queue'][i]:nat['restored_queue_success']+=1
            if after_cut and r['action']=='TEACH' and r['phrase'] in nat['prior_needs'][i] and r['phrase'] not in nat['seen_since_cut'][i]:nat['reconsider']+=1
            ph[i]='expiry';dc[i]=None
        elif n=='expiry_receipt':ck('actual expiry only after native action',ph[i]=='expiry');expire(s,r['expired']);ph[i]='slot_end'
        elif n=='slot_end':ck('actual actor closes single opportunity',ph[i]=='slot_end');ph[i]='end'
        elif n=='pair_slot_end':ck('actual both native actors close slot',ph==['end','end'] and poolphase=='act');poolcheck(r['pool'],p,own);poolphase='closed'
        else:ck('recognized actual native advance evidence',False)
        st=actor_state_or_none(r)
        if i is not None and st is not None:audit_state(st,s);peak_own=max(peak_own,st['own_bytes']);peak_mgmt=max(peak_mgmt,st['management_bytes'])
        if 'pool' in r:peak_shared=max(peak_shared,r['pool']['shared_bytes'])
        sig=event_sig(r)
        if sig is not None:sigs.append(sig)
    ck('real slots exactly 2 observations, one activity each, all supplied replies',observed==[2,2] and received==[len(x) for x in responses] and poolphase=='closed' and ph==['end','end'])
    for q in ('slot_open','decision_commit','step_receipt','expiry_receipt','slot_end'):ck('actual ordered actor events',[a for x,a in order if x==q]==list(A))
    return sigs
def cut_capture(nat,own):
    nat['prior_learned']=[set(s['learned']) for s in own];nat['prior_queue']=[set(s['queue']) for s in own];nat['prior_needs']=[set(p for p,n in s['needs'].items() if n['state'] in ('unresolved','expired','pending')) for s in own];nat['seen_since_cut']=[set(),set()]
    if any(s['pending'] for s in own):nat['cut_pending']+=1
    if any(s['learned'] for s in own):nat['distinct_private']+=1
def process_formal(processes,eid,mode):
    own=None;p=None;buffers=[[],[]];responses=[[],[]];nat={'restored_learn_success':0,'restored_queue_success':0,'reconsider':0,'cut_pending':0,'stale_reject':0,'distinct_private':0,'prior_learned':[set(),set()],'prior_queue':[set(),set()],'prior_needs':[set(),set()],'seen_since_cut':[set(),set()]};after_cut=False;cut_count=0;slot_logs=[];cut_logs=[];last_st=None;cmd_count=0;exits=0;idle=0
    for part,pr in enumerate(processes):
        for cmd,ev,res in pr['commands']:
            cmd_count+=1;name=cmd[0];status=res['status'];st=res.get('state')
            if name=='create':
                ck('formal new pair exact one creation',own is None and part==0 and status=='accepted' and cmd[1]=='B0');own,p=new_model(eid,cmd[2]);expect=[]
                for a in A:
                    for f in forms[eid,a].values():
                        if f['response']=='initial':expect.extend((f['phrase'],f['op']))
                ck('exact frozen initial native explicit mappings',cmd[3:]==expect)
            elif name=='open':
                ck('actual C2 new process restores exactly at cut',mode=='C2' and part in (1,2) and status=='accepted' and own is not None and p['slot']==8*part and not any(buffers+responses));cut_capture(nat,own);cut_count+=1;after_cut=True
                for i,s in enumerate(own):epoch_switch(s,cmd[2]+'-'+A[i])
            elif name=='pause':
                ck('actual C1 same process pauses exact cut only',mode=='C1' and status=='accepted' and p['slot'] in (8,16) and not any(buffers+responses));cut_capture(nat,own);cut_count+=1;after_cut=True
                for i,s in enumerate(own):epoch_switch(s,cmd[1]+'-'+A[i])
            elif name=='resume':
                ck('explicit actual resume only authorized paused state',status=='accepted' and not any(s['active'] for s in own))
                for s in own:s['active']=True
            elif name=='submit':
                i=A.index(cmd[1]);s=own[i];ck('exact frozen next external demand submit',status=='accepted' and len(buffers[i])<2 and cmd[2]==forms[eid,A[i]][seq[eid,A[i]][s['arrivals']+len(buffers[i])]]['phrase']);buffers[i].append(cmd[2])
            elif name=='respond':
                i=A.index(cmd[1]);s=own[i];q=s['pending'] if s['pending'] and s['pending']['qid']==cmd[2] else s['stale'].get(cmd[2]);ck('actual externally due response fixed by input, including stale',q is not None and q['due']==p['slot']+1 and q['response']==cmd[3] and (cmd[3]=='decline' or q['op']==cmd[4]) and status=='accepted');responses[i].append({'question_id':cmd[2],'response':cmd[3],'op':None if cmd[3]=='decline' else cmd[4]})
            elif name in ('advance','run'):
                if status=='idle':ck('no event means no autonomous busy work or time',not ev and st==last_st);idle+=1
                else:
                    ck('one actual native slot only from complete supplied four inputs',status=='accepted' and all(s['active'] for s in own) and [len(x) for x in buffers]==[2,2]);sig=process_advance(ev,eid,own,p,buffers,responses,nat,after_cut);buffers=[[],[]];responses=[[],[]];slot_logs.append((p['slot'],[{k:v for k,v in x.items() if k not in ('pid','command_id')} for x in ev],copy.deepcopy(st),sig))
            elif name=='save':ck('actual C2 checkpoint save at exact completed cut',mode=='C2' and status=='accepted' and p['slot'] in (8,16) and not any(buffers+responses) and st==last_st)
            elif name=='inspect':ck('inspect never consumes native time',status=='accepted' and (last_st is None or st==last_st))
            elif name=='exit':ck('actual process exit leaves no buffered input',status=='accepted' and not any(buffers+responses));exits+=1
            else:ck('formal contains only authorized runtime commands',False)
            if st is not None:
                audit_result_state(st,own,p,buffers,responses);last_st=copy.deepcopy(st)
                if name in ('open','pause','resume') and p['slot'] in (8,16):cut_logs.append((p['slot'],'paused' if name in ('open','pause') else 'resumed',copy.deepcopy(st)))
    ck('complete actual formal trajectory 48 arrivals and 24 actions each',p['slot']==24 and len(slot_logs)==24 and all(s['arrivals']==48 and s['work_attempts']+s['spent']+s['waits']==24 for s in own))
    ck('exact authorized two cuts and sequential process exits',cut_count==(0 if mode=='C0' else 2) and exits==len(processes)==(3 if mode=='C2' else 1))
    return {'nat':nat,'slots':slot_logs,'cuts':cut_logs,'final':last_st,'processes':len(processes),'commands':cmd_count,'exits':exits,'idle':idle,'valid':[s['valid_work'] for s in own],'expired':[s['expired'] for s in own],'paid':[s['spent'] for s in own]}
# Read exact orchestration records and actual child transcripts, independently reconstruct actual command boundaries.
raw=[json.loads(l) for l in (root/'activity.stdout').open(encoding='utf8')]
counts=collections.Counter(r['kind'] for r in raw);starts={};ends={};commits={};receipts={};traj_end={};cuts=[];controls={};comparisons={};boundary=None;config=None;summary=None
for r in raw:
    n=r['kind']
    if n=='configuration':config=r
    elif n=='summary':summary=r
    elif n=='process_start':ck('distinct child process launch id',r['process_id'] not in starts);starts[r['process_id']]=r
    elif n=='process_exit':ck('distinct actual child wait event',r['process_id'] not in ends);ends[r['process_id']]=r
    elif n=='command_commit':commits[r['process_id'],r['command_id']]=r
    elif n=='command_receipt':receipts[r['process_id'],r['command_id']]=r
    elif n=='cut':cuts.append(r)
    elif n=='trajectory_end':traj_end[r['episode'],r['mode']]=r
    elif n=='trajectory_compare':comparisons[r['episode']]=r
    elif n=='control_result':controls[r['control_id']]=r
    elif n=='control_boundary':boundary=r
ck('exact frozen NC31 configuration and native executable SHA',config is not None and all(config[k+'_sha']==sha(Path(k+'.tsv').read_bytes()) for k in ('forms','events','priorities')) and config['native_binary_sha']==sha((root/'genesis_mind').read_bytes()) and config['episodes']==6 and config['modes']==['C0','C1','C2'] and config['cuts']==[8,16] and config['pair_checkpoint_cap']==262144 and config['raw_cap']==128*1024*1024)
ck('every child process actually exits',set(starts)==set(ends))
children={};command_raw={};formal_processes=collections.defaultdict(list)
for pidkey,start in starts.items():
    end=ends[pidkey];lines=checked_path(start['stdout_path']).read_bytes().splitlines(keepends=True);commands=decode_commands(checked_path(start['commands_path']));out=[];at=0
    ck('exact child artifacts and exit report',end['pid']==start['pid'] and end['returncode']==0 and end['normal_exit_requested'] and end['stdout_lines']==len(lines) and end['commands']==len(commands) and end['trailing_bytes']==0 and end['commands_sha']==sha(checked_path(start['commands_path']).read_bytes()) and end['stdout_sha']==sha(checked_path(start['stdout_path']).read_bytes()) and end['stderr_sha']==sha(checked_path(start['stderr_path']).read_bytes()))
    ex=json.loads(checked_path(start['exit_path']).read_text());ck('actual exit file agrees with orchestration',ex['pid']==start['pid'] and ex['returncode']==end['returncode'])
    for j,(cmd,h) in enumerate(commands,1):
        c=commits[pidkey,j];r=receipts[pidkey,j];ck('command actual exact external bytes and precommit',c['command_sha']==h==r['command_sha'] and c['command']==r['command']==cmd[0] and c['pid']==r['pid']==start['pid'])
        first=r['stdout_first_line'];last=r['stdout_last_line'];ck('all raw stdout lines exactly partitioned per command',first==at+1 and first<=last<=len(lines))
        actual=lines[first-1:last];items=[json.loads(z) for z in actual];res=items[-1];ev=items[:-1];at=last
        ck('actual native receipt SHA and result command',sha(b''.join(actual))==r['stdout_slice_sha'] and sha(actual[-1])==r['result_line_sha'] and res['kind']=='result' and res['command_id']==j and res['pid']==start['pid'] and res['status']==r['status'] and res['command']==cmd[0] and all(x['pid']==start['pid'] and x['command_id']==j for x in ev))
        out.append((cmd,ev,res));command_raw[pidkey,j]=(cmd,ev,res)
    ck('no omitted stdout or command tail',at==len(lines));child={'start':start,'end':end,'commands':out};children[pidkey]=child
    if start['scope']=='formal':formal_processes[start['episode'],start['mode']].append(child)
ck('exact all command commit and receipt custody',set(command_raw)==set(commits)==set(receipts))

def ref(r):
    ck('actual referenced command custody',r is not None and (r['process_id'],r['command_id']) in command_raw)
    return command_raw[r['process_id'],r['command_id']]
def rstate(r):return ref(r)[2]['state']
def rstatus(r):return ref(r)[2]['status']
formal={}
for e in episodes:
    for m in ('C0','C1','C2'):
        ps=sorted(formal_processes[e,m],key=lambda x:x['start']['part']);ck('actual separate owner processes for C2 only',len(ps)==(3 if m=='C2' else 1) and len({x['start']['pid'] for x in ps})==len(ps));formal[e,m]=process_formal(ps,e,m)
ck('exact18 formal trajectories and 12 actual restart process cuts',len(formal_processes)==len(traj_end)==18 and len(cuts)==24 and sum(r['true_restart'] for r in cuts)==12)
def epochs_of(rows):
    out={}
    for st in rows:
        if st:
            for i,a in enumerate(st['actors']):out[a['context']]='@epoch-'+A[i]
    return out
def normalize_epoch(x,m):
    if isinstance(x,str):
        for k in sorted(m,key=len,reverse=True):x=x.replace(k,m[k])
        return x
    if isinstance(x,list):return [normalize_epoch(v,m) for v in x]
    if isinstance(x,dict):return {k:normalize_epoch(v,m) for k,v in x.items()}
    return x
for e in episodes:
    c0,c1,c2=[formal[e,m] for m in ('C0','C1','C2')];comp=comparisons[e]
    same_slots=all(a==b for a,b in zip(c1['slots'],c2['slots']));same_cuts=c1['cuts']==c2['cuts'];same_end=c1['final']==c2['final']
    ck('C1/C2 exact all legal states/action outcomes and cuts without hidden normalization',same_slots and same_cuts and same_end and comp['exact_continuity'] and all(comp['state_equal_by_slot']) and all(comp['event_equal_by_slot']) and comp['terminal_equal'])
    if not c1['nat']['cut_pending'] and not c2['nat']['cut_pending']:
        m=epochs_of([row[2] for tr in (c0,c2) for row in tr['slots']]);ck('no actual expiration C0 versus C2 same actions and semantic state apart from authorized epoch',all(a[0]==b[0] and normalize_epoch(a[1],m)==normalize_epoch(b[1],m) and normalize_epoch(a[2],m)==normalize_epoch(b[2],m) and a[3]==b[3] for a,b in zip(c0['slots'],c2['slots'])))
    else:ck('actual expiration retained separately not forced to C0 equality',c1['nat']['cut_pending']==c2['nat']['cut_pending'])
for q in cuts:
    ck('cut exact runtime state and explicit resume',q['slot'] in (8,16) and rstatus(q['before_ref'])=='accepted' and rstatus(q['paused_ref'])=='accepted' and rstatus(q['resumed_ref'])=='accepted' and not rstate(q['paused_ref'])['active'] and rstate(q['resumed_ref'])['active'] and rstate(q['paused_ref'])['slot']==rstate(q['before_ref'])['slot']==q['slot'])
    if q['true_restart']:
        ck('actual old child exited before opening new native process',q['mode']=='C2' and q['old_pid']!=q['new_pid'] and q['old_process_id']!=q['new_process_id'] and ends[q['old_process_id']]['returncode']==0 and rstatus(q['save_ref'])==rstatus(q['open_ref'])==rstatus(q['exit_ref'])=='accepted')
        f=q['checkpoint'];data=checked_path(f['path']).read_bytes();ck('actual complete single pair checkpoint retained exact',len(data)==f['bytes']<=262144 and sha(data)==f['sha256'])
    else:ck('actual same process pause authority control',q['mode']=='C1' and q['old_pid']==q['new_pid'] and rstatus(q['pause_ref'])=='accepted')
# Twelve actual controls; controlled malformed input must exercise semantic rather than only digest rejection.
ck('all twelve preregistered actual control IDs',set(controls)=={f'N{i:02}' for i in range(1,13)})
def filebytes(f):
    b=checked_path(f['path']).read_bytes();ck('actual checkpoint file exact byte custody',sha(b)==f['sha256'] and len(b)==f['bytes']);return b
def valid_outer(b):
    return len(b)>=48 and b[:8]==b'GMPAIR1\n' and int.from_bytes(b[12:16],'little')==len(b)-48 and hashlib.sha256(b[48:]).digest()==b[16:48]
for i in (1,2,3,4,5,6,7,12):
    q=controls[f'N{i:02}'];v=filebytes(q['valid_checkpoint']);bad=filebytes(q['invalid_checkpoint']);ck('actual malformed checkpoint refused without replacing valid runtime',q['status']=='PASS' and rstatus(q['mutate_ref'])=='accepted' and rstatus(q['rejected_open_ref'])=='rejected' and rstate(q['before_ref'])==rstate(q['after_ref']) and valid_outer(v))
    if i in (4,5,6,7,12):ck('semantic invalid payload had valid outer checksum',valid_outer(bad))
    elif i==3:ck('actual unsupported version differs from valid',bad[8:12]!=v[8:12])
    elif i==1:ck('actual truncated bytes retained',len(bad)<len(v))
    elif i==2:ck('actual checksum mismatch retained',not valid_outer(bad))
q=controls['N08'];d=q['actual_stale_delivery'];ck('actual old question after real new process explicitly refused',q['status']=='PASS' and q['old_pid']!=q['new_pid'] and rstatus(q['open_ref'])=='accepted' and bool(q['old_question_id']) and d['actual_status']=='rejected');filebytes(q['checkpoint'])
old_events=ref(d['advance_ref'])[1];ck('actual stale native rejection confirmed from child receipt rather than summary',any(x['kind']=='response_receipt' and x['question_id']==q['old_question_id'] and x['status']=='rejected' for x in old_events))
q=controls['N09'];ck('actual restored resource pool did not release as part of reopen/idle',q['status']=='PASS' and rstatus(q['idle_ref'])=='idle' and not ref(q['idle_ref'])[1] and rstate(q['before_ref'])==rstate(q['after_ref']) and rstate(q['before_ref'])['pool']==q['before_pool']);filebytes(q['checkpoint'])
np=rstate(q['next_actual_slot_ref'])['pool'];ck('next actual nonrelease slot preserved total and prior released grants',np==q['next_pool'] and np['slot']==3 and all(np[k]==q['before_pool'][k] for k in ('unreleased','pool','reserved_a','reserved_b','allocated_a','allocated_b','last_transfer_slot')))
q=controls['N10'];ck('actual midwrite failure preserves original complete checkpoint and live state',q['status']=='PASS' and rstatus(q['failed_save_ref'])=='rejected' and q['before_file']==q['after_file'] and rstate(q['before_ref'])==rstate(q['after_ref']));filebytes(q['valid_checkpoint'])
q=controls['N11'];filebytes(q['valid_checkpoint']);a=rstate(q['first_inspect_ref']);b=rstate(q['second_inspect_ref']);m=epochs_of([a,b]);ck('actual repeated reopen no native activity and no event idle exact',q['status']=='PASS' and rstatus(q['first_open_ref'])==rstatus(q['second_open_ref'])=='accepted' and q['first_epochbase']!=q['second_epochbase'] and normalize_epoch(a,m)==normalize_epoch(b,m) and rstatus(q['idle_ref'])=='idle' and not ref(q['idle_ref'])[1] and rstate(q['before_idle_ref'])==rstate(q['idle_ref'])==rstate(q['after_idle_ref']))
# Separate predeclared isolated retained-need/private-binding evidence, never counted in natural ratios.
reconsider_control=False;distinct_control=False
ck('one bounded control boundary report',boundary is not None and boundary['control_id']=='N08-BOUNDARY' and boundary['engineering_only'])
if boundary is not None:
    request=boundary['later_actual_request'];delivery=boundary['later_actual_delivery'];phrase=boundary['old_paid_phrase']
    if boundary['reconsidered_without_reobserve']:
        reconsider_control=request is not None and request['question_id']!=boundary['old_question_id'] and request['phrase']==phrase and request['slot']==6 and phrase not in boundary['post_cut_arrivals_before_reconsideration'] and any(r['kind']=='step_receipt' and r['actor']=='A' and r['action']=='TEACH' and r['learning']['question_id']==request['question_id'] and r['learning']['phrase']==phrase for r in ref(request['advance_ref'])[1])
        ck('actual old retained need new paid question without reobservation',reconsider_control)
    if boundary['distinct_private_learned']:
        term=rstate(boundary['terminal_inspect_ref']);reopened=rstate(controls['N11']['second_inspect_ref']);phrase=delivery['phrase']
        distinct_control=delivery is not None and delivery['actual_status']=='accepted' and any(r['kind']=='response_receipt' and r['actor']=='A' and r['question_id']==request['question_id'] and r['status']=='accepted' for r in ref(delivery['advance_ref'])[1]) and all(phrase in {z['phrase'] for z in st['actors'][0]['state']['bindings']} and phrase not in {z['phrase'] for z in st['actors'][1]['state']['bindings']} for st in (term,reopened))
        ck('actual separately retained private learned binding after repeated reopen',distinct_control)
# Distinct learned work and pre-cut queue success on natural C2 only. All dedicated controls remain separate.
natural={e:formal[e,'C2']['nat'] for e in episodes};nlearn=sum(v['restored_learn_success']>0 for v in natural.values());nwork=sum(v['restored_queue_success']>0 for v in natural.values());nstale=sum(v['stale_reject']>0 for v in natural.values());nrec=sum(v['reconsider']>0 for v in natural.values());ndistinct=sum(v['distinct_private']>0 for v in natural.values());
ck('actual complete orchestration formal denominator and control summary',summary is not None and all(summary[k]==v for k,v in {'formal_trajectories':18,'formal_individual_sessions':36,'formal_demands':1728,'formal_acts':864,'true_formal_restarts':12,'exact_c1_c2_episodes':6,'natural_restored_learned_episodes':nlearn,'natural_carried_work_episodes':nwork,'natural_stale_episodes':nstale,'natural_reconsidered_episodes':nrec,'control_passed':12,'control_failed':0,'child_processes':len(children)}.items()) and not summary['source_effects'] and not summary['extra_formal_opportunities'])
# Explicit dedicated boundary controls can support the one-off requirements; do not pad ratios.
learned_ratio=nlearn>=4;queue_ratio=nwork>=3;stale_ok=nstale>=1 or controls['N08']['status']=='PASS';idle_ok=controls['N11']['status']=='PASS';function_gate=not fail and learned_ratio and queue_ratio and stale_ok and (nrec>=1 or reconsider_control) and (ndistinct>=1 or distinct_control) and idle_ok
for e in episodes:
    for m in ('C0','C1','C2'):
        f=formal[e,m];print(json.dumps({'kind':'trajectory','episode':e,'mode':m,'valid':f['valid'],'expired':f['expired'],'paid':f['paid'],'commands':f['commands'],'actual_processes':f['processes'],'natural':{k:v for k,v in f['nat'].items() if isinstance(v,int)}},ensure_ascii=False))
print(json.dumps({'kind':'primary_gate','engineering_pass':not fail,'functional_gate':function_gate,'natural_restored_learned_episodes':nlearn,'natural_carried_work_episodes':nwork,'natural_stale_episodes':nstale,'natural_reconsidered_episodes':nrec,'natural_distinct_private_episodes':ndistinct,'native_idle_control':idle_ok,'native_stale_control':stale_ok,'learned_ratio_pass':learned_ratio,'queue_ratio_pass':queue_ratio,'reconsider_natural_boundary':nrec>=1,'distinct_private_natural_boundary':ndistinct>=1,'dedicated_reconsider_control':reconsider_control,'dedicated_distinct_private_control':distinct_control}))
print(json.dumps({'kind':'summary','checks':sum(checks.values()),'passed':sum(checks.values())-len(fail),'failed':len(fail),'failures':collections.Counter(fail),'checks_by_type':checks,'orchestration_rows':len(raw),'raw_kinds':counts,'child_processes':len(children),'command_count':len(command_raw),'peak_own':peak_own,'peak_management':peak_mgmt,'peak_shared':peak_shared}))
if fail:sys.exit(1)
