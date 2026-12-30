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
