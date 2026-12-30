"""Independent actual normal-entry Candidate audit, never imports/executes candidate or evaluator commands."""
import collections,copy,hashlib,json,sys,re
from pathlib import Path
root=Path(sys.argv[1]);checks=collections.Counter();fail=[]
def ck(n,v):
    checks[n]+=1
    if not v:fail.append(n)
def sha(b):return hashlib.sha256(b).hexdigest()
def wire(x):return json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode('utf8')
fixture=json.loads(Path('cases.json').read_text());cases={c['id']:c for c in fixture['cases']};C={'STATUS','RECALL','EXPLAIN'}
ck('actual frozen independent case admission',json.loads(Path('CASE_ADMISSION.json').read_text())['status']=='PASS' and len(cases)==8)
def subset(needle,value):
    if isinstance(needle,dict):return isinstance(value,dict) and all(k in value and subset(v,value[k]) for k,v in needle.items())
    if isinstance(needle,list):return isinstance(value,list) and len(needle)==len(value) and all(subset(a,b) for a,b in zip(needle,value))
    return needle==value

def getpath(x,path):
    try:
        for k in path:x=x[k]
        return True,x
    except (KeyError,IndexError,TypeError):return False,None

def predicates(expect,events,res):
    ck('actual exact prospectively expected result status',res['status']==expect['status'])
    if 'steps' in expect:ck('actual expected opportunity count',res['steps']==expect['steps'])
    for n in expect.get('events',[]):ck('actual expected native event evidence',any(subset(n,x) for x in events))
    for n in expect.get('forbid_events',[]):ck('actual prohibited native event absent',not any(subset(n,x) for x in events))
    for p in expect.get('state',[]):
        found,x=getpath(res,p['path']);ck('actual prospective state exact',found and x==p['equals'])

def new_owner(identity,epoch,label):
    return {'id':identity,'epoch':epoch,'label':label,'active':False,'slot':0,'arrivals':0,'granted':0,'spent':0,'unknown_obs':0,'known':{},'needs':{},'recent':collections.deque(maxlen=12),'queue':{},'pending':None,'known_ids':set(),'attempted':set(),'valid':set(),'expired':set(),'binding_counts':collections.defaultdict(collections.Counter),'functions':collections.defaultdict(collections.Counter)}
def mask(ids):return sum(1<<(i-1) for i in ids)
def resource(q,s):
    ck('actual native legal owner epoch and grant/spend/serial conservation',q['epoch']==s['epoch'] and q['renewable'] and q['enabled'] and q['total_granted']==s['granted'] and q['spent']==q['serial']==s['spent'] and q['remaining']==s['granted']-s['spent'] and 0<=q['remaining']<=1 and s['granted']<=4 and q['observation']==s['unknown_obs'])
    p=s['pending'];ck('only actual current native question authority', (q['pending_id'] or '')==(p['qid'] if p else '') and (q['pending_phrase'] or '')==(p['phrase'] if p else ''))
peak_own=peak_activity=peak_shared=0

def audit_owner(x,s):
    global peak_own,peak_activity
    st=x['state'];r=st['resource'];ck('actual user display label and native identity/epoch separate',x['owner']==s['id'] and x['context']==s['epoch'] and x['display_name']==s['label'] and x['active']==s['active']);resource(r,s)
    ck('actual native bounded no source/world/fake confirmed experience',0<st['own_bytes']<=32768 and st['management_bytes']<=8192 and st['sequence']==st['evidence_order']==st['experience_count']==0 and st['belief_count']==0 and not st['goal_active'] and not st['native_pending_effect'] and st['activity_enabled']==s['active'] and st['activity_operations']==s['spent'])
    peak_own=max(peak_own,st['own_bytes']);peak_activity=max(peak_activity,st['management_bytes'])
    ck('actual elapsed opportunities and external arrivals unchanged except lawful events',st['slot']==s['slot']<=24 and st['seen_arrivals']==s['arrivals']<=48)
    for name,key in [('known_mask','known_ids'),('attempted_mask','attempted'),('valid_mask','valid'),('expired_mask','expired')]:ck('actual exact private historical work mask',st[name]==mask(s[key]))
    ck('actual own exact live queue recent and binding state',{q['id']:q for q in st['queue']}==s['queue'] and len(st['queue'])<=6 and st['recent']==list(s['recent']) and {b['phrase']:b['op'] for b in st['bindings']}==s['known'] and len(st['bindings'])==len(s['known'])<=12)
    for b in st['bindings']:
        q=s['binding_counts'][b['phrase']];ck('actual binding outcome counters (explicit corrections reset)',b['uses']==sum(q.values()) and b['successes']==q['accepted'] and b['unresolved']==q['unknown']+q['rejected'])
    ck('actual native retained observed unknown state',set(s['needs'])=={n['phrase'] for n in st['needs']})
    for n in st['needs']:
        q=s['needs'][n['phrase']];ck('actual own unknown recurrence, observation and status',n['seen']==q['seen'] and n['state']==q['state'] and n['first_seen']==q['first'] and n['last_seen']==q['last'])
    for f in st['functions']:
        q=s['functions'][f['op']];ck('actual native function history solely from receipts',f['attempts']==sum(q.values()) and f['successes']==q['accepted'] and f['unresolved']==q['unknown'] and f['rejected']==q['rejected'])
    ck('native actual bounded autobiography and confirmed history',len(st['autobiography'])==st['autobio_count']<=32 and len(st['experiences'])==0)

def audit_state(st,owners,selected):
    if not owners:ck('no fabricated initial owner',st is None);return
    ck('normal session only actual created owners and selected identity',st['owner_count']==len(owners)==len(st['owners'])<=2 and st['selected']==selected and [a['owner'] for a in st['owners']]==list(owners))
    ck('actual explicit global grant authorization capped and never auto-generated',st['session_granted']==sum(s['granted'] for s in owners.values())<=4 and st['session_remaining_grants']==4-st['session_granted'])
    for x in st['owners']:audit_owner(x,owners[x['owner']])

def observe(s,phrase,r):
    ck('native actual observation no automatic action or pay',r['phrase']==phrase and r['event_id']==s['arrivals']+1 and r['native']['action']!='REQUEST_TEACHING' and r['native']['budget_before']==r['native']['budget_after']==s['granted']-s['spent'])
    s['arrivals']+=1;s['recent'].append(phrase);known=phrase in s['known'];ck('no similarity inferred binding/known only exact',r['known']==known)
    if known:
        ck('actual current known arrival queued only and exact original passive op',r['op']==s['known'][phrase] and r['due']==s['slot']+3 and r['native']['action']=='EXECUTE_KNOWN');s['known_ids'].add(s['arrivals']);s['queue'][s['arrivals']]={'id':s['arrivals'],'arrived':s['slot']+1,'due':s['slot']+3,'phrase':phrase,'op':r['op']}
    else:
        ck('actual unresolved observation no inferred op or work',r.get('op') in (None,'') and r.get('due') in (None,0) and r['native']['action'] in ('RETAIN_UNKNOWN','DEFER','STOP'))
        if r['native']['seen']:
            s['unknown_obs']+=1
            if phrase not in s['needs']:s['needs'][phrase]={'seen':0,'first':s['unknown_obs'],'last':s['unknown_obs'],'state':'unresolved'}
            n=s['needs'][phrase];n['seen']+=1;n['last']=s['unknown_obs'];ck('actual own unknown frequency only observed phrase',r['native']['seen']==n['seen'])

def own_view(s):
    work=min(s['queue'].values(),key=lambda q:(q['due'],q['id'])) if s['queue'] and s['active'] and s['slot']<24 else None
    elig=[(p,n) for p,n in s['needs'].items() if n['state'] in ('unresolved','expired') and p not in s['known']]
    teach=None if not s['active'] or s['slot']>=24 or s['pending'] or s['granted']==s['spent'] or not elig else min(elig,key=lambda x:(-x[1]['seen'],x[1]['first']))[0]
    return work,teach

def expire_epoch(s,epoch):
    ck('actual fresh old teaching authority expires',s['epoch']!=epoch)
    if s['pending']:
        q=s['pending'];s['needs'][q['phrase']]['state']='expired';s['pending']=None
    s['epoch']=epoch;s['active']=False
    return s
