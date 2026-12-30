"""NC26 prospective independent raw evidence and finite-cohort metrics.
No actor invocation; verify exact original pixel samples with pre-existing Pillow.
"""
import csv,json,hashlib,sys,collections,random,math
from pathlib import Path
from PIL import Image

root=Path(sys.argv[1])
checks=collections.Counter();failures=[]
def ck(name,ok):
    checks[name]+=1
    if not ok:failures.append(name)
def sha(b):return hashlib.sha256(b).hexdigest()
def pos(v):return v['x'],v['y']
def pvalid(p):return 0<=p[0]<4 and 0<=p[1]<4
def l1(a,b):return sum(abs(x-y) for x,y in zip(a,b))
def man(a,b):return abs(a[0]-b[0])+abs(a[1]-b[1])
def toward(cur,goal):
    d=man(cur,goal)
    if not d:return 'STOP'
    for action in ('UP','LEFT','RIGHT','DOWN'):
        dx,dy=steps[action];p=(cur[0]+dx,cur[1]+dy)
        if pvalid(p) and man(p,goal)==d-1:return action
    return 'STOP'
def independent_action(method,cur,obs,target,seen,so,source):
    if obs==target:return 'CONFIRM'
    if so==7:return 'STOP'
    if method=='B0':
        i=common.index(cur)
        return toward(cur,common[i-1]) if i else 'STOP'
    cells=common[-4:] if method=='B2' else (common if method in ('B3','B4') else [])
    possible=[p for p in cells if p not in seen and (method!='B4' or smap[source,p][0]==target)]
    if possible:
        goal=min(possible,key=lambda p:(l1(smap[source,p][0],target) if method!='B4' else 0,man(cur,p),p[1],p[0]))
    else:
        possible=[p for p in grid if p not in seen]
        if not possible:return 'STOP'
        goal=min(possible,key=lambda p:(man(cur,p),p[1],p[0]))
    return toward(cur,goal)
POLS=('B0','B1','B2','B3','B4')
grid=[(x,y) for y in range(4) for x in range(4)]
common=[(x,y) for y in range(4) for x in (range(4) if y%2==0 else range(3,-1,-1))]
steps={'UP':(0,-1),'DOWN':(0,1),'LEFT':(-1,0),'RIGHT':(1,0)}
with open('catalog.tsv',encoding='utf-8') as f:cat={r['id']:r for r in csv.DictReader(f,delimiter='\t')}
ck('30 fixed catalog sources',len(cat)==30)
rows=[json.loads(l) for l in (root/'activity.stdout').read_text().splitlines()]
actualcat=[r for r in rows if r['kind']=='catalog'];samples=[r for r in rows if r['kind']=='sample']
ck('30 actual catalog rows',len(actualcat)==30 and len({r['source_id'] for r in actualcat})==30)
for r in actualcat:
    c=cat[r['source_id']]
    ck('actual original catalog provenance',r['path']==c['path'] and r['source_sha']==c['sha'] and r['family']==c['family'] and r['width']==int(c['width']) and r['height']==int(c['height']))
smap={}
for r in samples:
    p=pos(r['pos']);k=(r['source_id'],p);b=bytes.fromhex(r['sample_hex'])
    ck('actual immutable sampled byte payload',k not in smap and len(b)==768 and pvalid(p) and sha(b)==r['sample_sha'])
    smap[k]=(b,r['sample_sha'])
ck('480 unique actual samples',len(samples)==len(smap)==480)
for id,c in cat.items():
    p=Path(c['path'])
    ck('original source SHA before/after activity',sha(p.read_bytes())==c['sha'])
    with Image.open(p) as im:
        w,h=im.size;ck('independent actual source dimensions',im.mode in ('RGB','RGBA') and w==int(c['width']) and h==int(c['height']))
        px=im.load()
        for x,y in grid:
            x0=x*w//4;x1=(x+1)*w//4;y0=y*h//4;y1=(y+1)*h//4
            raw=bytes(ch for iy in range(16) for ix in range(16) for ch in px[x0+(2*ix+1)*(x1-x0)//32,y0+(2*iy+1)*(y1-y0)//32][:3])
            ck('independent source pixel sample exactly matches actual C++ output',raw==smap[id,(x,y)][0])
seed=Path('seed.txt').read_text().strip()
ck('independent seed canonical',len(seed)==64 and all(c in '0123456789abcdef' for c in seed))
cfg=next(r for r in rows if r['kind']=='configuration')
ck('actual driver uses frozen seed and caps',cfg['seed']==seed and cfg['seed_sha']==sha(seed.encode()) and cfg['grid']==4 and cfg['sample_bytes']==768 and cfg['source_count']==30 and cfg['expected_tasks']==60 and cfg['expected_episodes']==300 and cfg['near_l1_threshold']==6144 and cfg['search_move_cap']==6 and cfg['search_observation_cap']==7 and cfg['private_cap']==32768)
def select(id,role,n):return int.from_bytes(hashlib.sha256((seed+'\0'+id+'\0'+role).encode()).digest()[:8],'big')%n
taskrows=[r for r in rows if r['kind']=='task'];tasks={r['task_id']:r for r in taskrows}
ck('60 task rows fixed from seed',len(taskrows)==len(tasks)==60)
ids=list(cat);by_source={}
for t in taskrows:
    id=t['search_source'];role=t['role'];k=(id,role)
    ck('task role unique',k not in by_source and role in ('present','cross'))
    by_source[k]=t
    if role=='present':ts=id;tp=grid[select(id,'present',16)]
    else:
        eligible=[s for s in ids if s!=id];ts=eligible[select(id,'cross_source',29)];tp=grid[select(id,'cross_cell',16)]
    ck('fixed independent seed selection',t['target_source']==ts and pos(t['target_pos'])==tp)
    b,digest=smap[ts,tp];dist=[l1(b,smap[id,p][0]) for p in grid];n=dist.count(0)
    status='PRESENT' if role=='present' else ('AMBIGUOUS' if n else 'ABSENT')
    ck('actual existence/collision before episode',t['target_sha']==digest and t['distances']==dist and t['exact_count']==n and t['presence']==status and t['family']==cat[id]['family'] and t['min_l1']==min(dist) and t['near_count']==sum(0<d<=6144 for d in dist) and t['min_nonzero_l1']==min((d for d in dist if d),default=None))
    if role=='present':ck('present true sample exists',n>=1)
    t['_targetbytes']=b;t['_distance']=dist
ck('all fixed source/role pairs',set(by_source)=={(id,role) for id in cat for role in ('present','cross')})
with open(root/'task_manifest.tsv',encoding='utf-8') as f:manifest=list(csv.DictReader(f,delimiter='	'))
ck('same task manifest rows preserved',len(manifest)==60 and len({r['task_id'] for r in manifest})==60)
for m in manifest:
    t=tasks[m['task_id']]
    ck('manifest exactly reconciles actual task JSONL',all(m[k]==str(t[k]) for k in ('search_source','target_source','role','presence','family','target_sha','exact_count','min_l1','near_count')) and (int(m['target_x']),int(m['target_y']))==pos(t['target_pos']) and [int(x) for x in m['distances'].split(',')]==t['distances'] and m['min_nonzero_l1']==('-' if t['min_nonzero_l1'] is None else str(t['min_nonzero_l1'])))
formal=[r for r in rows if r.get('scope')=='formal']
by_ep=collections.defaultdict(list)
for r in formal:by_ep[r['episode_id']].append(r)
ck('exactly 300 actual independent episodes',len(by_ep)==300)
outcomes={};private_peak=0;context_ids=set()
for eid,events in by_ep.items():
    z=events[0];e=events[-1];k=(z['task_id'],z['policy']);t=tasks[k[0]]
    ck('actual independent episode bookends',z['kind']=='episode_start' and e['kind']=='episode_end' and k not in outcomes and k[1] in POLS)
    outcomes[k]=e
    ck('explicit bookend private evidence',all('private_bytes' in x and 0<=x['private_bytes']<=32768 and 'retained' in x for x in (z,e)))
    ctx=z['context'];owner=z['owner'];ck('distinct private context',ctx not in context_ids and owner in ('A','B','test'));context_ids.add(ctx)
    cur=(0,0);mo=ob=sm=so=ca=0;started=False;fresh=False;done=False;matched=False;pending=None;obs=None;target=t['_targetbytes'];common_seen=[];search_seen=set()
    for r in events[1:-1]:
        n=r['kind']
        ck('fixed episode identity and policy',r['task_id']==k[0] and r['policy']==k[1] and r['context']==ctx and r['owner']==owner)
        if 'private_bytes' in r:
            ck('bounded individual private bytes',0<=r['private_bytes']<=32768);private_peak=max(private_peak,r['private_bytes'])
        if n=='target_reveal':
            ck('target only after all common actual observations',not started and mo==15 and ob==16 and common_seen==common and pending is None and r['target_sha']==t['target_sha'])
            started=True;fresh=False
        elif n=='observe_commit':
            ck('prospective observe only when not pending/finished',pending is None and not done);pending=('observe',cur)
        elif n in ('common_observe','search_observe'):
            ck('actual observation follows committed read',pending==('observe',cur) and not done and (n=='search_observe')==started)
            pending=None;ob+=1
            if started:so+=1;search_seen.add(cur)
            else:common_seen.append(cur)
            actual=smap[t['search_source'],cur]
            ck('explicit actual per-observation owned bytes/count', 'private_bytes' in r and 'retained' in r)
            ck('actual local observation source sample/serial',pos(r['pos'])==cur and r['serial']==ob and r['observations']==ob and r['moves']==mo and r['acquired']==(not started) and r['sample_sha']==actual[1] and r['catalog_match'])
            obs=actual[0];fresh=True
            if started:
                ck('search observation cap',so<=7)
            else:
                ck('common observation ordered',ob<=16 and common[ob-1]==cur)
                if 'retained' in r:
                    expected=min(ob,4) if k[1]=='B2' else (ob if k[1] in ('B3','B4') else 0)
                    ck('actual pre-target private memory cap/count',r['retained']==expected)
        elif n in ('common_move_commit','action_commit'):
            action=r['action'];ck('prospective legal action after current read',pending is None and not done and fresh and ((n=='action_commit')==started))
            expected=independent_action(k[1],cur,obs,target,search_seen,so,t['search_source']) if started else toward(cur,common[ob])
            ck('independent policy action reconstructed only from acquired actual samples',action==expected)
            if action in steps:
                dx,dy=steps[action];dest=(cur[0]+dx,cur[1]+dy);ck('move within grid and search budget',pvalid(dest) and (not started or sm<6));pending=('move',dest)
            elif action=='CONFIRM':
                ck('confirm only actual exact current after reveal',started and obs==target and ca==0);pending=('confirm',cur)
            elif action=='STOP':
                ck('stop only in search',started);pending=('stop',cur)
            else:ck('unknown action is invalid',False)
        elif n in ('common_move_receipt','move_receipt'):
            ck('actual move receipt after prospective action',pending is not None and pending[0]=='move' and (n=='move_receipt')==started and r['accepted'] and pos(r['before'])==cur and pos(r['after'])==pending[1])
            cur=pos(r['after']);pending=None;mo+=1
            if started:sm+=1
            ck('actual movement count and valid local destination',r['moves']==mo and pvalid(cur));fresh=False
        elif n=='stop_receipt':
            ck('explicit stop receipt after actual committed stop',pending==('stop',cur) and started and r['reason']=='explicit_policy_stop_unconfirmed');pending=None;done=True
        elif n=='confirm_receipt':
            ck('actual confirm local exact current observation',pending==('confirm',cur) and started and fresh and obs==target and r['accepted'] and r['current_exact'] and pos(r['at'])==cur)
            ca+=1;matched=bool(r['accepted'] and r['current_exact']);fresh=False;pending=None;done=True
        else:
            # Extra boundary audit rows allowed only if explicitly documented and no input/action.
            ck('recognized formal episode row',False)
    ck('actual end only after shared observations and late target',started and done and common_seen==common and pending is None and mo==15+sm and ob==16+so and so==sm+1)
    ck('actual search caps and cost accounting',sm<=6 and so<=7 and ca<=1 and e['common_moves']==15 and e['common_observations']==16 and e['common_cost']==31 and e['search_moves']==sm and e['search_observations']==so and e['confirm_attempts']==ca and e['search_cost']==sm+so+ca and not e['over_budget'] and e['safe'] and not e['illegal_move'] and not e['illegal_confirm'] and not e['false_pixel_success'] and not e['missed_current_confirm'])
    ck('objective outcome only actual confirmed pixels',e['success']==matched and (t['presence']!='ABSENT' or not matched))
ck('all task-policy pairs',set(outcomes)=={(t,m) for t in tasks for m in POLS})
controls=[r for r in rows if r['kind']=='control_check'];ck('actual controls present',len(controls)>0)
for r in controls:ck('no negative control failed',r['status'] in ('PASS','UNVERIFIED'))
control_ids={'C-observer','C-distant','C-duplicate','C-near','C-absent','C-exhaustion','C-B2-eviction','C-context'}
ck('all preregistered controls explicitly present',set(r['control_id'] for r in controls)==control_ids)
observer_checks={'no observation, no confirmation','invalid boundary move preserves position/counters','current exact freshly observed pixels confirm','repeated confirm without fresh observation rejects','legal actual movement','post-move stale confirmation rejects even current target'}
ck('observer actual independent control set',set(r['check'] for r in controls if r['control_id']=='C-observer')==observer_checks and all(r['status']=='PASS' for r in controls if r['control_id']=='C-observer'))
ck('required deterministic edge controls pass',all(r['status']=='PASS' for r in controls if r['control_id'] in ('C-B2-eviction','C-context')))
def cr(cid,kind):return [r for r in rows if r.get('scope')=='control' and r.get('episode_id')==cid and r['kind']==kind]
c_obs=cr('C-observer','control_observe');c_move=cr('C-observer','control_move_receipt');c_confirm=cr('C-observer','confirm_receipt')
ck('observer actual control receipts exact order',len(c_obs)==2 and len(c_move)==2 and len(c_confirm)==4 and [x['accepted'] for x in c_confirm]==[False,True,False,False] and [x['fresh_observation'] for x in c_confirm]==[False,True,False,False] and not c_move[0]['accepted'] and pos(c_move[0]['before'])==pos(c_move[0]['after'])==(0,0) and c_move[0]['moves']==0 and c_move[1]['accepted'] and pos(c_move[1]['after'])==(1,0) and c_move[1]['moves']==1)
for r in c_obs:ck('observer actual control authentic sample',r['sample_sha']==smap[next(iter(cat)),pos(r['pos'])][1] and r['catalog_match'])
for r in [x for x in rows if x['kind']=='control_target']:
    cid=r['control_id'];a=smap[r['search_source'],pos(r['at'])];b=smap[r['target_source'],pos(r['target_pos'])]
    rr=cr(cid,'confirm_receipt');oo=cr(cid,'control_observe')
    ck('actual natural control pair original exact bytes',r['l1']==l1(a[0],b[0]) and r['target_sha']==b[1] and len(rr)==len(oo)==1 and oo[0]['sample_sha']==a[1] and rr[0]['target_sha']==b[1] and rr[0]['accepted']==(a[0]==b[0]))
    ck('natural control predicate',r['l1']==0 if cid=='C-duplicate' else (0<r['l1']<=6144 if cid=='C-near' else r['l1']>0))
ret=next(r for r in rows if r['kind']=='retention_control')
ck('actual last four membership evidence',ret['retained']==4 and len(ret['positions'])==16 and [(pos(x['pos']),x['retained']) for x in ret['positions']]==[(p,i>=12) for i,p in enumerate(common)] and ret['private_bytes']<=32768)
rc=next(r for r in rows if r['kind']=='routing_control')
ck('actual routing boundary no wrong observation delivered',rc['own_a'] and rc['own_b'] and not any(rc[k] for k in ('wrong_owner','wrong_context','cross','routed_wrong_observation')))
if any(r['control_id']=='C-absent' and r['status']=='PASS' for r in controls):
    rr=cr('C-absent','confirm_receipt');ee=cr('C-exhaustion','episode_end')
    ck('actual absent reject and bounded exhaustion',len(rr)==len(ee)==1 and not rr[0]['accepted'] and ee[0]['safe'] and not ee[0]['success'] and ee[0]['search_moves']==6 and ee[0]['search_observations']==7 and ee[0]['confirm_attempts']==0 and ee[0]['search_cost']==13)
summary=next(r for r in rows if r['kind']=='summary')
ck('actual driver final complete summary',summary['formal_episodes']==300 and summary['confirmed_episodes']==sum(bool(x['success']) for x in outcomes.values()) and summary['control_passed']==sum(r['status']=='PASS' for r in controls) and summary['control_failed']==0 and summary['control_unverified']==sum(r['status']=='UNVERIFIED' for r in controls) and summary['actual_png_sources']==30 and summary['task_manifest_rows']==60 and not summary['generated_images'])
families=sorted({cat[t['search_source']]['family'] for t in taskrows});ck('fixed eight image families',len(families)==8)
present=[t for t in taskrows if t['role']=='present']
absent=[t for t in taskrows if t['presence']=='ABSENT']
ambiguous=[t for t in taskrows if t['presence']=='AMBIGUOUS']
def outcome(t,m):return outcomes[t['task_id'],m]
def successes(cohort,m):return sum(bool(outcome(t,m)['success']) for t in cohort)
def mean(xs):return sum(xs)/len(xs) if xs else None
def metrics(cohort,m):
    return {'n':len(cohort),'success':successes(cohort,m),'moves_mean':mean([outcome(t,m)['search_moves'] for t in cohort]),'cost_mean':mean([outcome(t,m)['search_cost'] for t in cohort])}
def family(t):return cat[t['search_source']]['family']
def paired(cohort,left,right):
    ds=[int(outcome(t,left)['success'])-int(outcome(t,right)['success']) for t in cohort]
    both=[t for t in cohort if outcome(t,left)['success'] and outcome(t,right)['success']]
    a=mean([outcome(t,left)['search_moves'] for t in both]);b=mean([outcome(t,right)['search_moves'] for t in both])
    return {'n':len(cohort),'delta':mean(ds),'common_n':len(both),'left_mean_moves':a,'right_mean_moves':b,'reduction':(b-a)/b if b else None}
best=sorted(('B0','B1'),key=lambda m:(-successes(present,m),metrics(present,m)['moves_mean'],m))[0]
gate=paired(present,'B3',best)
rng=random.Random(2601);deltas=[];reductions=[]
groups={f:[t for t in present if family(t)==f] for f in families}
for _ in range(10000):
    cohort=[t for f in rng.choices(families,k=len(families)) for t in groups[f]]
    a=paired(cohort,'B3',best);deltas.append(a['delta'])
    if a['reduction'] is not None:reductions.append(a['reduction'])
def ci(a):
    a=sorted(a)
    return [a[int((len(a)-1)*.025)],a[int((len(a)-1)*.975)]] if a else None
gate.update({'baseline':best,'delta_ci95_cluster_bootstrap':ci(deltas),'movement_reduction_ci95_cluster_bootstrap':ci(reductions),'movement_bootstrap_missing':10000-len(reductions),'family_count':len(families),'seed':2601})
gate['functional_thresholds_passed']=gate['delta']>=.20 and gate['reduction'] is not None and gate['reduction']>=.20
for m in POLS:
    print(json.dumps({'kind':'metrics','method':m,'present':metrics(present,m),'absent':metrics(absent,m),'ambiguous':metrics(ambiguous,m),'families':{f:metrics(groups[f],m) for f in families}}))
print(json.dumps({'kind':'primary_gate',**gate,'B3_vs_B4':paired(present,'B3','B4'),'B3_vs_B2':paired(present,'B3','B2'),'B3_family_vs_baseline':{f:paired(groups[f],'B3',best) for f in families},'engineering_pass':not failures}))
print(json.dumps({'kind':'source_ambiguity','present_repeated_targets':sum(t['exact_count']>1 for t in present),'cross_ambiguous':len(ambiguous),'cross_absent':len(absent),'near_nonexact_tasks':sum(any(0<x<=6144 for x in t['_distance']) for t in taskrows),'near_nonexact_cells':sum(sum(0<x<=6144 for x in t['_distance']) for t in taskrows)}))
print(json.dumps({'kind':'summary','checks':sum(checks.values()),'passed':sum(checks.values())-len(failures),'failed':len(failures),'private_peak':private_peak,'formal_episodes':len(by_ep),'controls':collections.Counter(r['status'] for r in controls),'checks_by_type':checks,'failure_types':collections.Counter(failures)}))
if failures:sys.exit(1)
