"""NC29 independent raw-only receipt/resource/opportunity and paired audit."""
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
for r in rows('forms.tsv'):forms[r['episode']][r['form_id']]=r
seq=collections.defaultdict(list)
for r in rows('events.tsv'):seq[r['episode']].append(r['form_id'])
groups={eid:next(iter(f.values()))['group'] for eid,f in forms.items()}
C={'STATUS','RECALL','EXPLAIN'}
K=('B0','B1','B2','B3','B4')
ck('admitted fixed input cohort',len(forms)==len(seq)==12 and all(len(f)==10 for f in forms.values()) and all(len(v)==48 for v in seq.values()) and json.loads(Path('TEACHER_ADMISSION.json').read_text())['status']=='PASS')
def choose(k,w,t,d,n,rotation):
    if k=='B0':return ('WORK' if w else 'WAIT'),rotation
    if not w and not t:return 'WAIT',rotation
    if w and not t:return 'WORK',rotation
    if t and not w:return 'TEACH',rotation
    if k=='B1':return 'TEACH',rotation
    if k=='B2':return 'WORK',rotation
    if k=='B3':return ('WORK' if rotation else 'TEACH'),not rotation
    return ('WORK' if d or n<2 else 'TEACH'),rotation
def workkey(w):return w['due'],w['id']
def new_state(eid):
    f=forms[eid]
    return {'known':{x['phrase']:x['op'] for x in f.values() if x['response']=='initial'},'learned':set(),'used':set(),
            'needs':{},'recent':collections.deque(maxlen=12),'queue':{},'pending':None,'spent':0,'unknown_obs':0,
            'slot':0,'arrivals':0,'known_arrivals':0,'unknown_arrivals':0,'unknown_unadmitted':0,'rotation':True,'valid_work':0,'expired':0,'newlearn_success':0,'work_attempts':0,
            'unknown_work':0,'rejected_work':0,'waits':0,'declines':0,'answers':0,'competition':0,'max_wait':0,
            'used_ids':set(),'valid_ids':set(),'expired_ids':set(),'work_results':collections.Counter(),'op_succ':collections.Counter(),'work_by_op':collections.Counter(),'initial_valid_by_op':collections.Counter(),'newlearn_valid_by_op':collections.Counter(),'learned_attempted':set(),'binding_counts':collections.defaultdict(collections.Counter),'function_counts':collections.defaultdict(collections.Counter),
            'actual_teacher_requests':set()}
def native_view(s):
    queue=s['queue'];work=min(queue.values(),key=workkey) if queue else None
    eligible=[(p,n) for p,n in s['needs'].items() if n['state'] in ('unresolved','expired') and p not in s['known']]
    teach=None if s['pending'] or s['spent']>=4 or not eligible else min(eligible,key=lambda x:(-x[1]['seen'],x[1]['first']))[0]
    return {'work_legal':work is not None,'teach_legal':teach is not None,'work':work,'teach_phrase':teach or '',
            'due_now':sum(w['due']==s['slot'] for w in queue.values()),'recent_count':sum(p==teach for p in s['recent']) if teach else 0,
            'remaining':4-s['spent'],'spent':s['spent'],'queue_count':len(queue)}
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
    ck('NEVER arrival never auto-spends or executes',d['action']!='REQUEST_TEACHING' and d['budget_before']==d['budget_after']==4-s['spent'])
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
def action(s,eid,k,act,expected,receipt,epoch):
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
        p=expected['teach_phrase'];d=receipt['learning'];ck('actual paid native existing request once',expected['teach_legal'] and p==receipt['phrase']==d['phrase'] and d['action']=='REQUEST_TEACHING' and d['budget_before']==4-s['spent'] and d['budget_after']==3-s['spent'] and d['question_id'] not in s['actual_teacher_requests'])
        s['spent']+=1;s['actual_teacher_requests'].add(d['question_id'])
        f=next(x for x in forms[eid].values() if x['phrase']==p)
        ck('correct paid identity and actual pending unknown',d['question_id']==f'A:{epoch}:{s["spent"]}' and d['seen']==s['needs'][p]['seen'] and f['response'] in ('answer','decline'))
        s['needs'][p]['state']='pending';s['pending']={'qid':d['question_id'],'phrase':p,'due':s['slot']+int(f['delay']),'response':f['response'],'op':f['op']}
    else:ck('explicit wait with no fake effect or cost',act=='WAIT');s['waits']+=1
    ck('conserved actual teaching allowance and max4',s['spent']<=4)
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
    ck('native grant4 conserved and no source/world effect',r['renewable'] and r['enabled'] and r['total_granted']==4 and r['remaining']==4-s['spent'] and r['spent']==r['serial']==s['spent'] and st['activity_enabled'] and st['activity_operations']==s['spent'] and st['sequence']==st['evidence_order']==st['experience_count']==0 and not st['goal_active'] and not st['native_pending_effect'])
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
# Form input is synthetic independent operator work demand, not actual human demand.
formal={};branches={};starts={};branch_starts={};iv_ends={};iv_none=set();rawcounts=collections.Counter();config=None;summary=None
pre_model={};pre_raw={};pre_actor={};formal_stats={};branch_stats={};peak_own=0;peak_mgmt=0
def external_pending_equal(x,s):
    p=s['pending']
    if p is None:return x is None
    return x is not None and x['question_id']==p['qid'] and x['phrase']==p['phrase'] and x['due']==p['due'] and x['response']==p['response'] and x.get('op')==(p['op'] if p['response']=='answer' else None)
def semantic_state(st):
    return {k:v for k,v in st.items() if k not in ('management_bytes','combined_management_bytes')}
def process(events,eid,k,side=None,parent=None):
    global peak_own,peak_mgmt
    z=events[0];last=events[-1];epoch=z['context'];owner=z['owner']
    if side is None:
        s=new_state(eid);ck('fresh actual formal session starts',z['kind']=='session_start' and z['slot']==0 and owner=='A')
        audit_state(z['state'],s)
        phase='await_slot';forced=None
    else:
        s=copy.deepcopy(pre_model[eid]);ck('actual branch begins at copied native prestate',z['kind']=='intervention_branch_start' and z['slot']==s['slot'] and epoch==starts[eid]['context'] and owner=='A' and z['prestate_sha']==starts[eid]['prestate_sha'])
        audit_state(z['state'],s);audit_counters(z['counters'],s)
        ck('full visible copied semantic native prestate',semantic_state(z['state'])==semantic_state(starts[eid]['state']) and z['counters']==starts[eid]['counters'] and z['view']==starts[eid]['view'] and z['external_pending']==starts[eid]['external_pending'] and z['first_action']==('WORK' if side=='left' else 'TEACH'))
        ck('copied external response schedule exactly same',external_pending_equal(z.get('external_pending'),s))
        phase='decision';forced='WORK' if side=='left' else 'TEACH'
    seen_first=False;commit=None;expected=None;pending_arrival=None;last_obs=None
    for r in events[1:]:
        n=r['kind']
        ck('actual actor context and group fixed',r['episode']==eid and r['group']==groups[eid] and r['policy']==k and r['owner']==owner and r['context']==epoch)
        if 'state' in r:
            peak_own=max(peak_own,r['state']['own_bytes']);peak_mgmt=max(peak_mgmt,r['state']['combined_management_bytes'])
        if n=='slot_open':
            ck('each actual next opportunity sequential',phase=='await_slot' and r['slot']==s['slot']+1)
            s['slot']+=1;phase='response_due' if s['pending'] and s['pending']['due']==s['slot'] else 'arrival'
            audit_state(r['state'],s)
        elif n=='response_commit':
            ck('actual due response prospective before arrivals',phase=='response_due')
            commit=r['response'];phase='response_receipt'
        elif n=='response_receipt':
            ck('native response receipt follows commit',phase=='response_receipt')
            ck('actual response content echoed exactly',r['response']==commit)
            response(s,eid,commit,r);audit_state(r['state'],s);phase='arrival';commit=None
        elif n=='arrival_commit':
            ck('actual external next arrival before receipt',phase=='arrival' and r['event_id']==s['arrivals']+1);pending_arrival=r;phase='observation'
        elif n=='observation_receipt':
            ck('actual observation after exact arrival commitment',phase=='observation' and r['event_id']==pending_arrival['event_id'] and r['form_id']==pending_arrival['form_id'] and r['phrase']==pending_arrival['phrase'] and r['form_id']==seq[eid][r['event_id']-1])
            arrive(s,eid,r['event_id'],r['phrase'],r);audit_state(r['state'],s);last_obs=r['state'];pending_arrival=None;phase='decision' if s['arrivals']%2==0 else 'arrival'
        elif n=='decision_commit':
            ck('one prospective activity after exactly2 observations',phase=='decision' and s['arrivals']==s['slot']*2)
            expected=audit_view(r['view'],s)
            both=expected['work_legal'] and expected['teach_legal']
            if both and forced is None:s['competition']+=1
            if side is None and k=='B4' and both and s['slot']<=20 and eid not in pre_model:
                pre_model[eid]=copy.deepcopy(s);pre_raw[eid]=r;pre_actor[eid]=last_obs
            expected_action,rot=choose(k,expected['work_legal'],expected['teach_legal'],expected['due_now'],expected['recent_count'],s['rotation'])
            if forced is not None:
                expected_action=forced;forced=None
                ck('forced branch actual first legal alternate',r['forced'] and both)
            else:ck('ordinary actual policy no forced choice',not r['forced'])
            ck('fixed same-info B0..4 actual chosen action',r['action']==expected_action);s['rotation']=rot;commit=r;phase='step'
        elif n=='step_receipt':
            ck('actual step follows committed activity',phase=='step' and r['action']==commit['action'])
            action(s,eid,k,commit['action'],expected,r,epoch)
            ck('actual after-step teacher pending matched only from paid receipt',external_pending_equal(r.get('external_pending'),s))
            ck('score only actual accepted timely work',r['valid_work']==(commit['action']=='WORK' and r['functional']['status']=='accepted'))
            ck('actual newly learned work score',r['newly_learned_work']==(commit['action']=='WORK' and r['phrase'] in s['learned']))
            audit_state(r['state'],s);phase='expiry';commit=None
        elif n=='expiry_receipt':
            ck('expiry only after one actual activity',phase=='expiry');expire(s,r['expired']);audit_state(r['state'],s);phase='end'
        elif n=='slot_end':
            ck('actual opportunity closed once',phase=='end');audit_state(r['state'],s);audit_counters(r['counters'],s)
            ck('actual external pending schedule at slot end',external_pending_equal(r.get('external_pending'),s));phase='await_slot'
        elif n=='session_end':
            ck('actual final complete horizon',phase=='await_slot' and s['slot']==24 and s['arrivals']==48 and not r['state']['slot_open'] and s['work_attempts']+s['spent']+s['waits']==24)
            audit_state(r['state'],s);audit_counters(r['counters'],s,True)
            ck('actual late pending and final uncompleted jobs',external_pending_equal(r.get('external_pending'),s) and {w['id']:w for w in r['uncompleted']}==s['queue'])
        else:ck('recognized actual native activity evidence kind',False)
    return final_counts(s),last['counters']
for line in (root/'activity.stdout').open(encoding='utf8'):
    r=json.loads(line);n=r['kind'];scope=r.get('scope');rawcounts[n]+=1
    if n=='configuration':config=r
    elif n=='intervention_start':starts[r['episode']]=r
    elif n=='intervention_none':iv_none.add(r['episode'])
    elif n=='intervention_end':iv_ends[r['episode']]=r
    elif scope=='formal':
        key=r['episode'],r['policy']
        if n=='session_start':ck('new session starts only once',key not in formal);formal[key]=[]
        formal[key].append(r)
        if n=='session_end':
            formal_stats[key]=process(formal.pop(key),*key)[1]
    elif scope=='intervention':
        key=r['episode'],r['side']
        if n=='intervention_branch_start':
            ck('fresh independent branch start',key not in branches);branches[key]=[]
        branches[key].append(r)
        if n=='session_end':
            branch_stats[key]=process(branches.pop(key),key[0],'B4',key[1])[1]
    elif n=='summary':summary=r
ck('actual input/config exact frozen caps',config is not None and config['forms_sha']==sha(Path('forms.tsv').read_bytes()) and config['events_sha']==sha(Path('events.tsv').read_bytes()) and all(config[k]==v for k,v in {'episodes':12,'strategies':5,'forms_per_episode':10,'events_per_episode':48,'slots_per_episode':24,'paid_cap':4,'own_cap':32768,'management_cap':8192,'intervention_max_slot':20,'intervention_cap':12,'diff_sign':'right TEACH minus left WORK'}.items()))
ck('all 60 independent native sessions complete',not formal and len(formal_stats)==60 and set(formal_stats)=={(eid,k) for eid in forms for k in K})
ck('exact first eligible B4 intervention selected once',set(starts)==set(pre_model) and len(starts)<=12 and iv_none==set(forms)-set(starts) and set(iv_ends)==set(starts) and not branches and set(branch_stats)=={(eid,side) for eid in starts for side in ('left','right')})
diffs=[]
for eid,start in starts.items():
    p=pre_raw[eid]
    ck('actual first native B4 opportunity source view frozen',start['slot']==pre_model[eid]['slot']<=20 and start['view']==p['view'] and start['left_first_action']=='WORK' and start['right_first_action']=='TEACH')
    audit_state(start['state'],pre_model[eid]);audit_counters(start['counters'],pre_model[eid]);ck('actual copied prestate matches prior native observation',semantic_state(start['state'])==semantic_state(pre_actor[eid]));ck('same actual native prestate/source pending schedule',external_pending_equal(start.get('external_pending'),pre_model[eid]))
    left=branch_stats[eid,'left'];right=branch_stats[eid,'right'];iv=iv_ends[eid]
    ck('actual paired native clone final counters',iv['left']==left and iv['right']==right)
    delta={k:right[k]-left[k] for k in ('valid_work','expired','newlearn_success','paid','max_wait','uncompleted')}
    ck('actual same initial-state causal deltas',all(iv[k+'_diff_right_minus_left']==v for k,v in delta.items()) and iv['nonzero_valid_or_expired']==bool(delta['valid_work'] or delta['expired']))
    diffs.append({'episode':eid,'slot':start['slot'],**delta})
def total(k,cohort=forms):return sum(formal_stats[e,k]['valid_work'] for e in cohort)
best=min(('B1','B2','B3'),key=lambda k:(-total(k),k))
delta=total('B4')-total(best);gain=delta/total(best) if total(best) else None
grouped={g:[e for e in forms if groups[e]==g] for g in ('stable','shift','interleaved')}
gmet={g:{'B4':total('B4',es),'baseline':total(best,es),'relative':(total('B4',es)-total(best,es))/total(best,es) if total(best,es) else None} for g,es in grouped.items()}
g_improved=sum(x['B4']>x['baseline'] for x in gmet.values())
g_safe=all(x['B4']>=.9*x['baseline'] for x in gmet.values())
comp=sum(formal_stats[e,'B4']['competition_slots']>0 for e in forms)
learn=sum(formal_stats[e,'B4']['newlearn_success']>0 for e in forms)
nz=sum(bool(x['valid_work'] or x['expired']) for x in diffs)
d=[formal_stats[e,'B4']['valid_work']-formal_stats[e,best]['valid_work'] for e in forms]
rng=random.Random(2901);boot=sorted(sum(rng.choices(d,k=12))/12 for _ in range(10000));ci=[boot[int((len(boot)-1)*.025)],boot[int((len(boot)-1)*.975)]]
ck('actual complete summary and no source effects',summary['formal_sessions']==60 and summary['formal_arrivals']==2880 and summary['formal_slots']==1440 and summary['formal_paid']==sum(v['paid'] for v in formal_stats.values()) and summary['interventions']==len(starts) and summary['intervention_nonzero']==nz and summary['B4_competition_episodes']==comp and summary['B4_learned_success_episodes']==learn and not summary['source_effects'] and not summary['retroactive_execution'] and not summary['extra_opportunities'])
gate=not fail and comp>=8 and learn>=6 and nz>=4 and gain is not None and gain>=.05 and g_improved>=2 and g_safe and ci[0]>0
numkeys=('valid_work','expired','newlearn_success','paid','work_slots','teach_slots','wait_slots','unknown_work','failed_work','teacher_answers','teacher_declines','uncompleted','learned_unused','learned_unattempted','competition_slots','unknown_arrivals','known_arrivals')
for k in K:
 vals=[formal_stats[e,k] for e in forms]
 print(json.dumps({'kind':'metrics','policy':k,'totals':{x:sum(v[x] for v in vals) for x in numkeys},'max_wait':max(v['max_wait'] for v in vals),'competing_episodes':sum(v['competition_slots']>0 for v in vals),'newlearn_success_episodes':sum(v['newlearn_success']>0 for v in vals),'groups':{g:total(k,ids) for g,ids in grouped.items()},'valid_by_op':{op:sum(v['valid_by_op'][op] for v in vals) for op in C},'learned_by_op':{op:sum(v['newlearn_valid_by_op'][op] for v in vals) for op in C}}))
print(json.dumps({'kind':'primary_gate','best_simple':best,'B4':total('B4'),'baseline':total(best),'relative_gain':gain,'group_metrics':gmet,'groups_improved':g_improved,'groups_no_gt10pct_regression':g_safe,'competing_episodes':comp,'learned_success_episodes':learn,'actual_intervention_nonzero':nz,'bootstrap95_paired_mean_diff':ci,'engineering_pass':not fail,'research_joint_gate':gate,'insufficient_competition':comp<8,'interventions':diffs}))
print(json.dumps({'kind':'summary','checks':sum(checks.values()),'passed':sum(checks.values())-len(fail),'failed':len(fail),'failure_types':collections.Counter(fail),'checks_by_type':checks,'raw_rows':sum(rawcounts.values()),'raw_kinds':rawcounts,'peak_own':peak_own,'peak_management':peak_mgmt,'formal_sessions':len(formal_stats),'actual_paired_interventions':len(starts)}))
if fail:sys.exit(1)
