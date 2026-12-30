"""NC28 independent actual byte/custody, policy and causal pair audit.
Read sealed source data and receipts; no native actor/workspace replay.
"""
import csv,json,hashlib,collections,sys
from pathlib import Path
root=Path(sys.argv[1]);A=Path('admission_originals');checks=collections.Counter();fail=[]
def ck(n,v):
    checks[n]+=1
    if not v:fail.append(n)
def sha(b):return hashlib.sha256(b).hexdigest()
def tab(p):
    with p.open(encoding='utf8') as f:return list(csv.DictReader(f,delimiter='\t'))
objs={r['object_id']:r for r in tab(A/'objects.tsv')};units={r['unit_id']:r for r in tab(A/'units.tsv')};requests=tab(A/'requests.tsv')
ad=json.loads((A/'ADMISSION.json').read_text());m=ad['metrics'];ck('static A exact PASS',ad['status']=='PASS' and all(ad['gates'].values()))
for id,o in objs.items():
    b=(A/'source_data'/(id+'.bin')).read_bytes()
    ck('actual immutable source blob SHA/size and opaque ID',sha(b)==o['sha'] and len(b)==int(o['size']) and sha(o['path'].encode())[:16]==id)
size={id:int(o['size']) for id,o in objs.items()};digest={id:o['sha'] for id,o in objs.items()}
count=collections.Counter(r['object_id'] for r in requests);seq=[r['object_id'] for r in requests];storable={id for id,b in size.items() if 0<b<=262144};prev={};gaps=0;gaps4=0;repbytes=0;later=0
for i,r in enumerate(requests):
    id=r['object_id'];ck('fixed structured request id and sequential index',int(r['seq'])==i+1 and id in objs and r['unit_id'] in units)
    if id in prev:
        n=len(set(seq[prev[id]+1:i]));gaps+=n>4;gaps4+=n>=4;later+=1
        if id in storable:repbytes+=size[id]
    prev[id]=i
total=sum(size[id] for id in seq)
ck('independent source density gate from immutable manifests',len(units)>=40 and len(storable)>=12 and len(requests)>=100 and sum(n>1 for n in count.values())>=8 and later>=30 and len({x['family'] for x in units.values()})>=3 and gaps>=10 and repbytes/total>=.2)
ck('actual A metrics exact from requests',m['qualified_tus']==len(units) and m['unique_storable_headers']==len(storable) and m['requests']==len(requests) and m['repeated_objects']==sum(n>1 for n in count.values()) and m['later_tu_reuse_requests']==later and m['groups']==len({x['family'] for x in units.values()}) and m['reuse_gap_gt4']==gaps and m['reuse_gap_ge4']==gaps4 and m['total_requested_bytes']==total and m['already_seen_storable_repeated_bytes']==repbytes and abs(m['already_seen_storable_repeated_byte_share']-repbytes/total)<1e-12)
seed=Path('seed.txt').read_text().strip();ck('independent seed exact',len(seed)==64 and all(c in '0123456789abcdef' for c in seed))
ordered=list(units);shuffled=sorted(ordered,key=lambda x:(sha((seed+'\0'+x).encode()),x))
byunit=collections.defaultdict(list)
for r in requests:byunit[r['unit_id']].append(r)
expected={'structured':requests,'shuffle':[r for u in shuffled for r in byunit[u]]}
K=('B0','B1','B2','B3','B4')
def norm(st):
    resident={r['id']:(int(r['bytes']),r['sha']) for r in st['slots']}
    return resident,list(st['lru'])
def snapshot(res,lru):
    return tuple(sorted(res.items())),tuple(lru)
def fit(res):return len(res)<=4 and sum(v[0] for v in res.values())<=262144
def check_state(st,res,lru):
    a,b=norm(st)
    return a==res and b==lru and len(st['slots'])==len(res)==st['count'] and st['bytes']==sum(v[0] for v in res.values()) and fit(res) and set(lru)==set(res) and len(lru)==len(res)
def touch(lru,id):
    if id in lru:lru.remove(id)
    lru.append(id)
class AuditPolicy:
    def __init__(self,k):
        self.k=k;self.freq=collections.Counter();self.recency={};self.freq_local={};self.h={};self.L=0;self.recent=collections.deque(maxlen=32);self.n=0
    def choose(self,id,n,hit,res,lru):
        self.n+=1;self.freq[id]+=1;self.recency[id]=self.n;self.recent.append(id)
        if hit:
            if self.k=='B3':
                self.freq_local[id]+=1;self.h[id]=self.L+self.freq_local[id]
            return 'HIT',[]
        if self.k=='B0' or n==0 or n>262144:return 'BYPASS',[]
        if self.k=='B4':
            c=collections.Counter(self.recent)
            candidates=sorted(list(res)+[id],key=lambda j:(-c[j]*size[j],-self.recency[j],j))
            chosen=[];b=0
            for j in candidates:
                if len(chosen)<4 and b+size[j]<=262144:chosen.append(j);b+=size[j]
            if id not in chosen:return 'BYPASS',[]
            victims=[j for j in res if j not in chosen]
            return ('REPLACE' if victims else 'KEEP'),victims
        if self.k=='B1':order=sorted(res,key=lambda j:(self.recency[j],j))
        elif self.k=='B2':order=sorted(res,key=lambda j:(self.freq[j],self.recency[j],j))
        else:order=sorted(res,key=lambda j:(self.h[j],self.recency[j],j))
        ev=[];b=sum(v[0] for v in res.values());slots=len(res)
        for j in order:
            if slots<4 and b+n<=262144:break
            ev.append(j);slots-=1;b-=size[j]
        return ('REPLACE' if ev else 'KEEP'),ev
    def accept(self,id,choice,ev):
        if self.k=='B3' and choice in ('KEEP','REPLACE'):
            for j in ev:
                self.L=self.h.pop(j);self.freq_local.pop(j)
            self.freq_local[id]=1;self.h[id]=self.L+1
pol={(o,k):AuditPolicy(k) for o in expected for k in K};states={(o,k):({},[]) for o in expected for k in K};totals=collections.defaultdict(collections.Counter);seen=collections.defaultdict(set);contexts={};all_events={};demands={};ends={};controls=[];interventions=[];iv_events=[];iv_ends=[];summary=None;config=None;catalog_actual={};qualified=None;seen_order=collections.defaultdict(set);counts=collections.Counter();evt=[]
def state_apply(res,lru,id,choice,victims):
    if choice=='BYPASS':return 0
    for j in victims:
        res.pop(j);lru.remove(j)
    res[id]=(size[id],digest[id]);touch(lru,id);return size[id]
def verify_event(e,expected_state=None,policy=None):
    pre=e[0];end=e[-1];id=pre['object_id'];n=size[id];context=pre.get('context');owner=pre.get('owner')
    ck('event prospective read then completion',pre['kind']=='read_commit' and end['kind']=='event_end')
    res,lru=norm(pre['state'])
    if expected_state is not None:ck('actual continuous prior workspace',snapshot(res,lru)==snapshot(*expected_state))
    ck('actual prestate capacity/content sanity',check_state(pre['state'],res,lru) and all(size[j]==a and digest[j]==b for j,(a,b) in res.items()))
    hit=id in res;read=e[1];dec=e[2];choice=dec['choice'];victims=dec['victims']
    ck('actual current read from resident or source bytes',read['kind']=='read_receipt' and read['accepted'] and read['hit']==hit and read['bytes']==n and read['reacquired']==(0 if hit else n) and read['sha']==digest[id])
    if hit:touch(lru,id)
    ck('committed actual retention choice after read',dec['kind']=='decision_commit' and choice in ('HIT','KEEP','REPLACE','BYPASS'))
    if policy is not None:
        ec,ev=policy.choose(id,n,hit,res,lru)
        ck('independent same-information B policy actual choice',ec==choice and set(ev)==set(victims))
        if choice=='REPLACE':ck('independent victim choice count/order',len(ev)==len(victims) and (policy.k=='B4' or ev==victims))
    if hit:
        ck('hit cannot fake write/replace',choice=='HIT' and not victims and len(e)==4);written=0
    else:
        apply=e[3]
        ck('actual apply receipt follows committed miss',len(e)==5 and apply['kind']=='apply_receipt' and apply['accepted'] and apply['choice']==choice and set(apply['evicted'])==set(victims))
        ck('legal retained decision',choice in ('KEEP','REPLACE','BYPASS') and len(set(victims))==len(victims) and all(j in res for j in victims) and (choice=='REPLACE')==bool(victims) and (choice=='BYPASS' or 0<n<=262144))
        written=state_apply(res,lru,id,choice,victims)
        ck('actual content write accounted',apply['written']==written)
        if policy is not None:policy.accept(id,choice,victims)
    ck('actual new state exact content/hash/recency',check_state(end['state'],res,lru) and not end['pending'] and end['hit']==hit and end['reacquired']==read['reacquired'] and end['written']==written and end['choice']==choice)
    if pre.get('scope')=='formal':
        ck('actual private native state within cap',all(0<=x['own_bytes']<=x['private_bytes']<=32768 for x in (pre,end)))
        ck('all formal event identity and context stable',all(x.get('owner')==owner and x.get('context')==context and x['object_id']==id for x in e))
    return res,lru,read,dec,written
def formal_event(e):
    pre=e[0];end=e[-1];o=pre['order'];k=pre['policy'];q=int(pre['seq']);id=pre['object_id'];key=o,k
    ck('fixed paired demand sequence',q==totals[key]['demands']+1 and id==expected[o][q-1]['object_id'] and k in K)
    ctx=pre['context']
    if key not in contexts:ck('fresh distinct individual context',ctx not in contexts.values());contexts[key]=ctx
    ck('actual actor context retained',ctx==contexts[key] and pre['owner']=='A' and ctx=='N28C'+str((0 if o=='structured' else 5)+K.index(k)+1))
    old=snapshot(*states[key])
    res,lru,read,dec,written=verify_event(e,states[key],pol[key]);states[key]=(res,lru)
    t=totals[key];first=id not in seen[key];seen[key].add(id)
    t['demands']+=1;t['hits']+=read['hit'];t['misses']+=not read['hit'];t['reacquired']+=read['reacquired'];t['first_unique_bytes']+=read['reacquired'] if first else 0;t['repeated_bytes']+=read['reacquired'] if not first else 0;t['written']+=written
    t['private_peak']=max(t['private_peak'],pre['private_bytes'],end['private_bytes'])
    t['workspace_peak']=max(t['workspace_peak'],pre['state']['bytes'],end['state']['bytes'])
    t['own_peak']=max(t['own_peak'],pre['own_bytes'],end['own_bytes']);t['slot_peak']=max(t['slot_peak'],pre['state']['count'],end['state']['count'])
    all_events[o,q,k]={'pre':old,'decision':(dec['choice'],tuple(sorted(dec['victims']))),'hit':read['hit'],'id':id}
for line in (root/'activity.stdout').open(encoding='utf8'):
    r=json.loads(line);n=r['kind'];counts[n]+=1;scope=r.get('scope')
    if n=='configuration':config=r
    elif n=='source_catalog':catalog_actual[r['object_id']]=r
    elif n=='qualified_input':qualified=r
    elif n=='demand':
        o=r['order'];q=int(r['seq']);exp=expected[o][q-1]
        ck('actual demand order exact same TU sequence/seed',r['unit_id']==exp['unit_id'] and r['object_id']==exp['object_id'] and int(r['original_seq'])==int(exp['seq']) and (o,q) not in demands)
        ck('actual order first unique flag',r['first_unique']==(r['object_id'] not in seen_order[o]));seen_order[o].add(r['object_id']);demands[o,q]=r
    elif n=='policy_end':ends[r['order'],r['policy']]=r
    elif n=='intervention_start':interventions.append(r)
    elif n=='intervention_end':iv_ends.append(r)
    elif scope=='formal':
        if n=='read_commit':ck('no interleaved actual event',not evt)
        evt.append(r)
        if n=='event_end':formal_event(evt);evt=[]
    elif scope=='intervention':iv_events.append(r)
    elif scope=='control':controls.append(r)
    elif n=='summary':summary=r
ck('actual qualified source metadata',len(catalog_actual)==len(objs) and all(r['size']==size[id] and r['sha']==digest[id] for id,r in catalog_actual.items()) and qualified['objects']==len(objs) and qualified['units']==len(units) and qualified['requests']==len(requests))
ck('all fixed ten policy streams actual',not evt and set(ends)==set(totals)=={(o,k) for o in expected for k in K} and len(all_events)==10*len(requests) and len(demands)==2*len(requests))
for key,t in totals.items():
    r=ends[key];ck('actual aggregate byte/count/cost exact',all(r[k]==t[k] for k in ('demands','hits','misses','reacquired','first_unique_bytes','repeated_bytes','written')) and t['reacquired']==t['first_unique_bytes']+t['repeated_bytes'] and t['demands']==len(requests) and r['private_peak']==t['private_peak'] and r['workspace_peak']==t['workspace_peak'] and r['own_peak']==t['own_peak'] and r['slot_peak']==t['slot_peak'] and check_state(r['state'],*states[key]))
# Deterministically identify the first actual paired decisions from frozen
# pre-read real state; never use eventual cost to select a pair.
selected=[];quota={'A':0,'B':0}
for o in ('structured','shuffle'):
    for q in range(1,len(requests)+1):
        found=set()
        for i,k in enumerate(K):
            for j in K[i+1:]:
                a=all_events[o,q,k];b=all_events[o,q,j]
                if a['hit'] or b['hit'] or a['pre']!=b['pre']:continue
                ac,av=a['decision'];bc,bv=b['decision']
                admits=('KEEP','REPLACE')
                cat='A' if ac in admits and bc in admits and av!=bv else ('B' if (ac=='BYPASS' and bc in admits) or (bc=='BYPASS' and ac in admits) else None)
                if cat is None or cat in found or quota[cat]>=8:continue
                quota[cat]+=1;found.add(cat);selected.append((cat,o,q,k,j,a,b))
ck('all earliest intervention choices selected without cost',len(interventions)==len(selected)<=16 and len(iv_ends)==len(selected))
ivs={r['intervention_id']:r for r in iv_ends}
rawgroups=collections.defaultdict(list)
for r in iv_events:rawgroups[(r['intervention_id'],r['side'],r['phase'],int(r['seq']))].append(r)
def evdec(r):return (r['choice'],tuple(sorted(r['victims'])))
def lru_decision(id,res,lru):
    if id in res:return 'HIT',[]
    n=size[id]
    if n==0 or n>262144:return 'BYPASS',[]
    victims=[];b=sum(v[0] for v in res.values());c=len(res)
    for j in lru:
        if c<4 and b+n<=262144:break
        victims.append(j);c-=1;b-=size[j]
    return ('REPLACE' if victims else 'KEEP'),victims
diffs=[]
for start,expected_iv in zip(interventions,selected):
    cat,o,q,k,j,a,b=expected_iv;id=start['intervention_id'];pre=snapshot(*norm(start['state']))
    ck('intervention exact earliest shared actual prestate and decisions',start['category']==cat and start['order']==o and int(start['seq'])==q and start['object_id']==a['id'] and start['left_policy']==k and start['right_policy']==j and start['same_prestate'] and pre==a['pre']==b['pre'] and evdec(start['left_decision'])==a['decision'] and evdec(start['right_decision'])==b['decision'])
    last=ivs[id];future=int(last['future_requests']);ck('intervention fixed horizon',0<=future<=32 and q+future<=len(requests))
    pos_states={};sums={}
    for side,d in (('left',a),('right',b)):
        initial=(dict(pre[0]),list(pre[1]));g=rawgroups.pop((id,side,'current',q))
        ck('actual clone current same request and chosen legal alternative',g[0]['object_id']==a['id'] and evdec(g[2])==d['decision'])
        res,lru,rr,dd,w=verify_event(g,initial);sums[side]={'current_reacquired':rr['reacquired'],'current_written':w,'future_reacquired':0,'future_hits':0,'future_written':0}
        pos_states[side]=[snapshot(res,lru)]
        for rseq in range(q+1,q+future+1):
            g=rawgroups.pop((id,side,'future',rseq));obj=expected[o][rseq-1]['object_id']
            c,v=lru_decision(obj,res,lru)
            ck('actual intervention shared future workload and identical fixed LRU policy',g[0]['object_id']==obj and g[0]['policy']=='LRU' and evdec(g[2])==(c,tuple(sorted(v))))
            res,lru,rr,dd,w=verify_event(g,(res,lru));sums[side]['future_reacquired']+=rr['reacquired'];sums[side]['future_hits']+=rr['hit'];sums[side]['future_written']+=w
            pos_states[side].append(snapshot(res,lru))
        ck('actual intervention final retained bytes and recency',snapshot(*norm(last[side+'_final_state']))==pos_states[side][-1])
        ck('actual intervention content/cost fields',all(last[side+'_'+k]==v for k,v in sums[side].items()))
    eq=[i for i,(x,y) in enumerate(zip(pos_states['left'],pos_states['right'])) if x==y]
    stop='converged' if eq else ('horizon' if future==32 else 'stream_end')
    diff=sums['right']['future_reacquired']-sums['left']['future_reacquired'];diffs.append(diff)
    ck('actual paired causal difference and stop',last['left_current_reacquired']==last['right_current_reacquired'] and last['future_diff_right_minus_left']==diff and last['stop']==stop and last['converged']==bool(eq) and (not eq or eq[0]==future))
ck('all actual intervention event groups accounted',not rawgroups)
cc=[r for r in controls if r['kind']=='control_check']
ck('six fixed native boundary checks',set(r['control_id'] for r in cc)=={'C-unknown','C-hit','C-invalid-replace','C-bypass','C-oversize','C-isolation'})
ck('deterministic native edge controls pass',all(r['status']=='PASS' for r in cc if r['control_id']!='C-oversize'))
def cr(cid,kind):return [r for r in controls if r.get('control_id')==cid and r['kind']==kind]
u=cr('C-unknown','read_receipt');us=cr('C-unknown','control_state')
ck('actual unknown read rejected without mutation',len(u)==len(us)==1 and not u[0]['accepted'] and u[0]['object_id'] not in objs and not us[0]['pending'] and check_state(us[0]['state'],{},[]))
h=[r for r in controls if r.get('control_id')=='C-hit'];h1=[r for r in h if r.get('seq')==1];h2=[r for r in h if r.get('seq')==2]
r1,l1,rr1,d1,w1=verify_event(h1,({},[]));r2,l2,rr2,d2,w2=verify_event(h2,(r1,l1))
ck('actual hit no new bytes and same content',not rr1['hit'] and rr2['hit'] and rr2['reacquired']==0 and rr2['sha']==rr1['sha'] and w2==0)
ir=cr('C-invalid-replace','read_receipt');ia=cr('C-invalid-replace','apply_receipt');ist=cr('C-invalid-replace','control_state')
ck('invalid victim atomic actual state',len(ir)==len(ia)==len(ist)==1 and ir[0]['accepted'] and not ir[0]['hit'] and not ia[0]['accepted'] and not ia[0]['evicted'] and ia[0]['written']==0 and ist[0]['pending'] and snapshot(*norm(ist[0]['state']))==snapshot(r2,l2))
br=cr('C-bypass','read_receipt');ba=cr('C-bypass','apply_receipt');bs=cr('C-bypass','control_state')
ck('actual existing pending bypass no re-read or effect',not br and len(ba)==len(bs)==1 and ba[0]['accepted'] and ba[0]['written']==0 and not bs[0]['pending'] and snapshot(*norm(bs[0]['state']))==snapshot(r2,l2))
route=next(r for r in controls if r['kind']=='routing_control')
ck('actual two private workspace content/routing',route['own_contexts'] and not route['wrong_owner_or_context'] and route['before_b_empty'] and not route['routed_foreign_read'] and route['left_state']['count']==route['right_state']['count']==1 and snapshot(*norm(route['left_state']))!=snapshot(*norm(route['right_state'])))
ck('oversize control absent only if no actual oversize object',next(r for r in cc if r['control_id']=='C-oversize')['status']==('PASS' if any(n>262144 for n in size.values()) else 'UNVERIFIED'))
ck('actual frozen admission/seed/config/caps',config['base']=='892a4a1f1f98229acfd422ce8432944138fcebc6' and config['admission_status']=='PASS' and config['admission_sha']==sha((A/'ADMISSION.json').read_bytes()) and config['seed']==seed and config['seed_sha']==sha(seed.encode()) and config['slot_cap']==4 and config['byte_cap']==262144 and config['actor_cap']==32768 and config['intervention_category_cap']==8 and config['intervention_future_cap']==32)
ck('actual driver final summary complete',summary['orders']==2 and summary['policies_per_order']==5 and summary['formal_demands']==10*len(requests) and summary['admitted_unique_objects']==len(objs) and summary['admitted_units']==len(units) and summary['intervention_a']==quota['A'] and summary['intervention_b']==quota['B'] and summary['intervention_nonzero']==sum(x!=0 for x in diffs) and summary['intervention_positive']==sum(x>0 for x in diffs) and summary['intervention_negative']==sum(x<0 for x in diffs) and summary['intervention_zero']==sum(x==0 for x in diffs) and summary['control_passed']==sum(r['status']=='PASS' for r in cc) and summary['control_failed']==0 and summary['control_unverified']==sum(r['status']=='UNVERIFIED' for r in cc) and not summary['simulated_byte_receipts'] and not summary['model_received_source_payload_or_trace'])
for r in cc:ck('native actual control status',r['status'] in ('PASS','UNVERIFIED'))
# Fixed main comparison; total across both ordered work streams for
# retention mechanism, each separately disclosed.
def cost(o,k):return totals[o,k]['reacquired']
def best(o,ks):return min(ks,key=lambda k:(cost(o,k),k))
best_all=min(K[1:],key=lambda k:(sum(cost(o,k) for o in expected),k))
combined_base=sum(cost(o,'B0') for o in expected);combined_ret=sum(cost(o,best_all) for o in expected)
ret_gain=1-combined_ret/combined_base
bases={o:best(o,('B1','B2','B3')) for o in expected}
gain=1-cost('structured','B4')/cost('structured',bases['structured'])
regress=cost('shuffle','B4')/cost('shuffle',bases['shuffle'])-1
nonzero=sum(x!=0 for x in diffs)
joint=not fail and ret_gain>=.15 and nonzero>=3 and gain>=.10 and regress<=.05
for o in expected:
 for k in K:print(json.dumps({'kind':'metrics','order':o,'policy':k,**totals[o,k]}))
print(json.dumps({'kind':'primary_gate','retention_best_combined':best_all,'combined_retention_gain':ret_gain,'per_order_retention':{o:{'best':best(o,K[1:]),'gain':1-cost(o,best(o,K[1:]))/cost(o,'B0')} for o in expected},'best_simple':bases,'structured_B4_gain':gain,'shuffled_B4_regression':regress,'causal_nonzero':nonzero,'intervention_diffs_right_minus_left':diffs,'category_counts':quota,'engineering_pass':not fail,'scientific_joint_gate':joint}))
print(json.dumps({'kind':'summary','checks':sum(checks.values()),'passed':sum(checks.values())-len(fail),'failed':len(fail),'failure_types':collections.Counter(fail),'checks_by_type':checks,'raw_rows':sum(counts.values()),'raw_kinds':counts,'actual_formal_demands':len(all_events),'controls':collections.Counter(r['status'] for r in cc)}))
if fail:sys.exit(1)
