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
    ck('native bounded actor and activity state bytes',0<st['own_bytes']<=32768 and 0<=st['management_bytes'] and st['management_bytes']<=8192)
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
def process_advance(ev,eid,own,p,buffers,responses,nat,after_cut):
    global peak_own,peak_mgmt,peak_shared
    slot=p['slot']+1;ph=['open','open'];rc=[None,None];ac=[None,None];dc=[None,None];views=[None,None];observed=[0,0];received=[0,0];poolphase='observe';alloc=None;order=[];sigs=[]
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
            received[i]+=1;ph[i]='ready';rc[i]=None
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
            poolcheck(r['pool'],p,own);poolphase='act';ph=['decision','decision']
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
                    ck('one actual native slot only from complete supplied four inputs',status=='accepted' and all(s['active'] for s in own) and [len(x) for x in buffers]==[2,2]);sig=process_advance(ev,eid,own,p,buffers,responses,nat,after_cut);buffers=[[],[]];responses=[[],[]];slot_logs.append((p['slot'],sig,copy.deepcopy(st)))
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
