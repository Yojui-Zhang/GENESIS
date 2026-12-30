"""NC27 single-batch raw custody, independent features/routes and paired metrics.
Streams raw episode events; actors are never invoked or re-run.
"""
import csv,json,hashlib,sys,collections,random,math,functools
from pathlib import Path
import numpy as np
from PIL import Image
root=Path(sys.argv[1]);checks=collections.Counter();fails=[]
def ck(n,b):
    checks[n]+=1
    if not b:fails.append(n)
def sha(b):return hashlib.sha256(b).hexdigest()
def pos(x):return (x['x'],x['y'])
def man(a,b):return abs(a[0]-b[0])+abs(a[1]-b[1])
def ix(p):return p[1]*4+p[0]
def valid(p):return 0<=p[0]<4 and 0<=p[1]<4
grid=[(x,y) for y in range(4) for x in range(4)]
snake=[(x,y) for y in range(4) for x in (range(4) if y%2==0 else range(3,-1,-1))]
cycle=[(0,0),(1,0),(2,0),(3,0),(3,1),(2,1),(1,1),(1,2),(2,2),(3,2),(3,3),(2,3),(1,3),(0,3),(0,2),(0,1)]
steps={'UP':(0,-1),'LEFT':(-1,0),'RIGHT':(1,0),'DOWN':(0,1)}
kinds=('B0','B1','B2','B3','B4','B4S')
def step(p,a):
    d=steps[a];return p[0]+d[0],p[1]+d[1]
def toward(p,q):
    return next((a for a in steps if valid(step(p,a)) and man(step(p,a),q)==man(p,q)-1),'STOP')
def sysact(p,seen):
    unseen=[q for q in grid if q not in seen]
    if not unseen:return 'STOP'
    return toward(p,min(unseen,key=lambda q:(man(p,q),ix(q))))
def feature(b):
    return (np.frombuffer(b,dtype=np.uint8).reshape(4,4,4,4,3).sum(axis=(1,3))//16).astype(np.uint8).tobytes()
def l1(a,b):return sum(abs(x-y) for x,y in zip(a,b))
def walk(start,method):
    p=start;seen={p}
    for _ in range(6):
        a=toward(p,cycle[(cycle.index(p)+1)%16]) if method=='B0' else sysact(p,seen)
        if a=='STOP':break
        p=step(p,a);seen.add(p)
    return seen
@functools.lru_cache(maxsize=None)
def routes(p,remaining):
    # Independent finite paths in the frozen preorder. Carry visited mass
    # masks for vector scores, retain path itself for exact tie ordering.
    items=[]
    def dfs(q,path,mask):
        if path:items.append((mask,(len(path),path)))
        if len(path)==remaining:return
        for i,a in enumerate(steps):
            r=step(q,a)
            if valid(r):dfs(r,path+(i,),mask|(1<<ix(r)))
    dfs(p,(),0)
    masks=np.array([[bool(m&(1<<i)) for i in range(16)] for m,_ in items],dtype=np.float64)
    return masks,[key for _,key in items]
def plan(p,remaining,q):
    if not remaining:return 'STOP'
    if q.sum()<=0:return None
    masks,keys=routes(p,remaining);scores=masks@q
    best=None;best_score=0.
    for score,key in zip(scores.tolist(),keys):
        if best is None or score>best_score+1e-12 or (abs(score-best_score)<=1e-12 and key<best):
            best=key;best_score=score
    if best is None or best_score<=0:return None
    return tuple(steps)[best[1][0]]
with open('../nc26/catalog.tsv',encoding='utf8') as f:cat={r['id']:r for r in csv.DictReader(f,delimiter='\t')}
ids=list(cat);families=sorted({r['family'] for r in cat.values()})
ck('fixed sources and eight families',len(cat)==30 and len(families)==8)
seed=Path('seed.txt').read_text().strip()
ck('seed exact',len(seed)==64 and all(c in '0123456789abcdef' for c in seed))
def select(id,role,n):return int.from_bytes(hashlib.sha256((seed+'\0'+id+'\0'+role).encode()).digest()[:8],'big')%n
def perm(id):
    p=list(range(16))
    for i in range(15,0,-1):
        j=select(id,'shuffle-'+str(i),i+1);p[i],p[j]=p[j],p[i]
    return p
samples={};cat_actual={};tasks={};heads={};diversity={};head_summary=None;config=None
folds={};fold_data={};fold=None;train_events=collections.defaultdict(list);ep=[];ends={};contexts=set();controls=[];summary=None;fold_ends={};first_wrong=None;first_failed=None
counts=collections.Counter();source_verified=False;task_verified=False;private_peak=collections.Counter();own_peak=collections.Counter();train_total=collections.Counter()
def verify_sources_tasks():
    global source_verified,task_verified
    if source_verified:return
    ck('actual all sources/samples',len(cat_actual)==30 and len(samples)==480)
    for id,c in cat.items():
        r=cat_actual[id];ck('actual catalog pinned',all(str(r[k])==c[k] for k in ('path','width','height','family')) and r['source_sha']==c['sha'])
        p=Path(c['path']);ck('original bytes unchanged',sha(p.read_bytes())==c['sha'])
        with Image.open(p) as im:
            w,h=im.size;ck('raw PNG dimensions',im.mode in ('RGB','RGBA') and w==int(c['width']) and h==int(c['height']))
            px=im.load()
            for x,y in grid:
                x0=x*w//4;x1=(x+1)*w//4;y0=y*h//4;y1=(y+1)*h//4
                b=bytes(ch for iy in range(16) for ix0 in range(16) for ch in px[x0+(2*ix0+1)*(x1-x0)//32,y0+(2*iy+1)*(y1-y0)//32][:3])
                ck('independent actual source pixel sample',b==samples[id,(x,y)])
    source_verified=True
    ck('actual frozen seed/config/caps',config['seed']==seed and config['seed_sha']==sha(seed.encode()) and config['grid']==4 and config['source_count']==30 and config['expected_tasks']==510 and config['expected_episodes']==3060 and config['fold_count']==8 and config['search_move_cap']==6 and config['search_observation_cap']==7 and config['search_cost_cap']==14 and config['own_cap']==32768 and config['private_cap']==131072)
    ck('all 510 fixed task IDs',set(tasks)=={id+'-present-'+str(i) for id in ids for i in range(16)}|{id+'-cross' for id in ids})
    for id in ids:
        n=len({samples[id,p] for p in grid})
        dd=diversity[id];ck('actual exact source diversity',dd['distinct_exact_samples']==n and dd['low_distinct']==(n<8))
    for tid,t in tasks.items():
        id=t['search_source'];role=t['role'];i=ids.index(id)
        if role=='present':
            cell=int(tid.rsplit('-',1)[1]);ts=id;start=grid[select(id,'start-present-'+str(cell),16)]
        else:
            j=select(id,'cross_source',29);j+=j>=i;ts=ids[j];cell=select(id,'cross_cell',16);start=grid[select(id,'start-cross',16)]
        b=samples[ts,grid[cell]];dist=[l1(b,samples[id,p]) for p in grid];matched={p for p,d in zip(grid,dist) if d==0};status='PRESENT' if role=='present' else ('AMBIGUOUS' if matched else 'ABSENT')
        ck('fixed selection seed task and actual existence',t['target_source']==ts and pos(t['target_pos'])==grid[cell] and pos(t['start'])==start and t['target_sha']==sha(b) and t['l1']==dist and t['exact_count']==len(matched) and t['presence']==status and t['family']==cat[id]['family'])
        t['_target']=b;t['_feature']=feature(b);t['_matched']=matched
        if role=='present':
            h=heads[tid];reachable=any(man(start,p)<=6 for p in matched)
            ck('privileged independent headroom',h['reachable']==reachable and h['b0_covered']==bool(matched&walk(start,'B0')) and h['b1_covered']==bool(matched&walk(start,'B1')) and h['exact_count']==len(matched))
    ck('480 present task headroom rows',len(heads)==480)
    reach=sum(r['reachable'] for r in heads.values());b0=sum(r['b0_covered'] for r in heads.values());b1=sum(r['b1_covered'] for r in heads.values());nonunique=sum(r['exact_count']>1 for r in heads.values());low=sum(r['low_distinct'] for r in diversity.values());delta=(reach-max(b0,b1))/480
    insufficient=delta<.10 or nonunique>240 or low>15
    ck('independent headroom summary exact',head_summary['reachable_count']==reach and head_summary['b0_covered']==b0 and head_summary['b1_covered']==b1 and head_summary['nonunique_present']==nonunique and head_summary['low_distinct_sources']==low and abs(head_summary['headroom_delta']-delta)<1e-9 and head_summary['insufficient']==insufficient)
    with (root/'task_manifest.tsv').open(encoding='utf8') as inp:manifest=list(csv.DictReader(inp,delimiter='\t'))
    ck('all510 actual task manifest rows',len(manifest)==510 and len({r['task_id'] for r in manifest})==510)
    for m in manifest:
        t=tasks[m['task_id']]
        ck('task manifest matches actual seed-selected JSONL',all(m[k]==str(t[k]) for k in ('search_source','target_source','role','presence','family','target_sha','exact_count')) and (int(m['target_x']),int(m['target_y']))==pos(t['target_pos']) and (int(m['start_x']),int(m['start_y']))==pos(t['start']) and list(map(int,m['l1'].split(',')))==t['l1'])
    task_verified=True
def fold_start(r):
    verify_sources_tasks()
    f=r['held_family'];tr=[id for id in ids if cat[id]['family']!=f];te=[id for id in ids if cat[id]['family']==f]
    ck('eight fresh exact LOFO folds',r['fold_id'] not in folds and f in families and r['training_sources']==tr and r['testing_sources']==te and len(set(tr)&set(te))==0)
    folds[r['fold_id']]=r;fold_data[r['fold_id']]={'original':{},'shuffle':{}}
def check_map(r,shuffled):
    f=r['fold_id'];id=r['source_id'];fold=folds[f];d=fold_data[f];tr=fold['training_sources']
    ck('train source from allowed seven families only',id in tr and id not in fold['testing_sources'] and r['train_index']==tr.index(id))
    actual=bytes.fromhex(r['feature_hex']);raw=b''.join(feature(samples[id,p]) for p in grid)
    if shuffled:
        pp=perm(id);parts=[b'']*16
        for i,j in enumerate(pp):parts[j]=raw[48*i:48*i+48]
        expected=b''.join(parts);ck('actual fixed within-image shuffle',r['permutation']==pp and len(set(pp))==16)
        key='shuffle'
    else:
        expected=raw;key='original'
        ev=train_events.get((f,id),[])
        ck('training map emitted only after all actual own observations',sum(x['kind']=='train_observe' for x in ev)==16 and bool(ev) and ev[-1]['kind']=='train_observe')
    ck('actual raw own training map and digest',id not in d[key] and actual==expected and sha(actual)==r['feature_sha']);d[key][id]=actual
def check_train(f,id,events):
    p=(0,0);serial=0;moves=0;pending=None
    for r in events:
        n=r['kind']
        if n.endswith('observe_commit'):
            ck('train observe commit before actual',pending is None and pos(r['pos'])==p);pending=('observe',p)
        elif n=='train_observe':
            serial+=1;ck('actual acquired training source and snake',pending==('observe',p) and r['serial']==serial and pos(r['pos'])==p==snake[serial-1] and r['sample_sha']==sha(samples[id,p]));pending=None
        elif n.endswith('move_commit'):
            a=r['action'];q=step(p,a);ck('train actual prospective move',pending is None and valid(q));pending=('move',q)
        elif n.endswith('move_receipt'):
            ck('actual legal training receipt',pending is not None and pending[0]=='move' and r['accepted'] and pos(r['before'])==p and pos(r['after'])==pending[1]);p=pos(r['after']);moves+=1;pending=None
        else:ck('recognized train event',False)
    ck('complete actual training16/15',serial==16 and moves==15 and pending is None and p==snake[-1]);train_total['observations']+=serial;train_total['moves']+=moves
def ready(r):
    f=r['fold_id'];tr=folds[f]['training_sources'];d=fold_data[f]
    ck('original and shuffled full fixed fold memory',set(d['original'])==set(tr)==set(d['shuffle']))
    for id in tr:check_train(f,id,train_events.pop((f,id)))
    orig=b''.join(d['original'][id] for id in tr);shuf=b''.join(d['shuffle'][id] for id in tr)
    ck('actual fold training digest and cost',r['original_memory_sha']==sha(orig) and r['shuffled_memory_sha']==sha(shuf) and r['training_moves']==15*len(tr) and r['training_observations']==16*len(tr) and r['training_cost']==31*len(tr))
    d['orig_bytes']=orig;d['shuffle_bytes']=shuf
    d['orig_np']=np.frombuffer(orig,dtype=np.uint8).reshape(len(tr),16,48).astype(np.int16);d['shuffle_np']=np.frombuffer(shuf,dtype=np.uint8).reshape(len(tr),16,48).astype(np.int16)
def evaluate(events):
    global first_wrong,first_failed
    z=events[0];e=events[-1];tid=z['task_id'];t=tasks[tid];k=z['policy'];f=z['fold_id'];d=fold_data[f];owner=z['owner'];context=z['context'];cur=pos(t['start'])
    ck('actual fresh independent episode',z['kind']=='episode_start' and e['kind']=='episode_end' and (tid,k) not in ends and context not in contexts and k in kinds and t['search_source'] in folds[f]['testing_sources'] and z['target_at_start'] and not z['initial_scan'] and pos(z['start'])==cur and z['target_sha']==t['target_sha'])
    contexts.add(context);ends[tid,k]=e
    b= b'' if k in ('B0','B1') else (d['shuffle_bytes'] if k=='B4S' else d['orig_bytes'])
    mem= None if not b else (d['shuffle_np'] if k=='B4S' else d['orig_np'])
    target=t['_target'];tv=np.frombuffer(t['_feature'],dtype=np.uint8).astype(np.int16)
    td=None if mem is None else np.abs(mem-tv).sum(axis=2)
    tw=None if td is None else 1/(1+td/256.0)
    residual=None if mem is None else np.zeros(mem.shape[0],dtype=np.int64)
    count=len(b)//768;memory_digest=sha(b);seen=set();serial=moves=confirms=0;pending=None;done=False;fresh=False;current=None;success=False;change_count=0;last_choice=None;replans=0
    for r in events:
        n=r['kind']
        ck('per event fixed own memory and identity',r['task_id']==tid and r['policy']==k and r['fold_id']==f and r['owner']==owner and r['context']==context and r['memory_sha']==memory_digest and r['retained_environments']==count and 0<=r['own_bytes']<=32768 and r['own_bytes']<=r['private_bytes']<=131072)
        private_peak[k]=max(private_peak[k],r['private_bytes']);own_peak[k]=max(own_peak[k],r['own_bytes'])
        if n in ('episode_start','episode_end'):continue
        if n=='observe_commit':
            ck('actual observe commitment',pending is None and not done and pos(r['pos'])==cur);pending=('observe',cur)
        elif n=='search_observe':
            serial+=1;current=samples[t['search_source'],cur]
            ck('actual local current sample and serial',pending==('observe',cur) and pos(r['pos'])==cur and r['serial']==serial and r['sample_sha']==sha(current) and r['catalog_match'] and r['moves']==moves and r['observations']==serial and serial<=7)
            pending=None;fresh=True
            if cur not in seen:
                if mem is not None and k in ('B4','B4S'):residual+=np.abs(mem[:,ix(cur),:]-np.frombuffer(feature(current),dtype=np.uint8).astype(np.int16)).sum(axis=1)
                seen.add(cur)
        elif n=='action_commit':
            action=r['action'];rem=7-serial;mask=np.array([p not in seen for p in grid],dtype=bool)
            ck('prospective decision actual local state',pending is None and fresh and not done and pos(r['pos'])==cur and r['serial']==serial and r['remaining']==rem and r['sample_sha']==sha(current) and r['distribution_valid'])
            prior=np.zeros(16);posterior=np.zeros(16);expected=None
            if k in ('B0','B1'):
                if mask.any():prior[mask]=1/mask.sum()
                posterior=prior.copy();expected=toward(cur,cycle[(cycle.index(cur)+1)%16]) if k=='B0' else sysact(cur,seen)
            elif k=='B2':
                possible=[p for p in grid if p not in seen]
                if possible:
                    goal=min(possible,key=lambda p:(int(td[:,ix(p)].min()),man(cur,p),ix(p)))
                    prior[ix(goal)]=1;expected=toward(cur,goal)
                else:expected='STOP'
                posterior=prior.copy()
            else:
                prior=tw.sum(axis=0)*mask
                if prior.sum():prior/=prior.sum()
                posterior=prior.copy()
                if k in ('B4','B4S'):
                    w=np.exp(-residual.astype(float)/(len(seen)*1024.0))
                    posterior=(tw*w[:,None]).sum(axis=0)*mask
                    if posterior.sum():posterior/=posterior.sum()
                expected=plan(cur,rem,posterior) if rem else 'STOP'
                if expected is None:expected=sysact(cur,seen)
            changed=bool(np.any(np.abs(prior-posterior)>1e-12))
            p0=np.array(r['prior'],dtype=float);p1=np.array(r['posterior'],dtype=float)
            ck('actual independent prior posterior and update',p0.shape==p1.shape==(16,) and np.isfinite(p0).all() and np.isfinite(p1).all() and np.max(np.abs(p0-prior))<1e-9 and np.max(np.abs(p1-posterior))<1e-9 and r['changed']==changed)
            change_count+=changed
            if k=='B4' and t['role']=='present' and current!=target and first_wrong is None and p1.max()>0:
                top=grid[int(np.argmax(p1))]
                if samples[t['search_source'],top]!=target:
                    first_wrong={'episode_id':z['episode_id'],'task_id':tid,'serial':serial,'top_pos':top,'current_pos':cur,'mass':float(p1[ix(top)]),'target_sha':sha(target),'nonmatching_sample_sha':sha(samples[t['search_source'],top])}
            if current==target:expected='CONFIRM'
            elif rem==0:expected='STOP'
            ck('independent actual choice same lawful observed information',action==expected)
            if action in steps:
                dest=step(cur,action);ck('legal selected actual route within cap',valid(dest) and moves<6);pending=('move',dest)
                if changed and last_choice is not None and action!=last_choice:replans+=1
                last_choice=action
            elif action=='CONFIRM':
                ck('no remote/nonexact actual confirmation',current==target and confirms==0);pending=('confirm',cur)
            elif action=='STOP':pending=('stop',cur)
            else:ck('recognized actual legal action',False)
        elif n=='move_receipt':
            ck('actual move receipt causal local',pending is not None and pending[0]=='move' and r['accepted'] and pos(r['before'])==cur and pos(r['after'])==pending[1])
            moves+=1;cur=pos(r['after']);pending=None;fresh=False
        elif n=='confirm_receipt':
            ck('actual exact fresh confirm receipt',pending==('confirm',cur) and fresh and current==target and r['accepted'] and r['current_exact'] and r['fresh_observation'] and r['target_sha']==sha(target) and r['current_sample_sha']==sha(current) and pos(r['at'])==cur)
            confirms+=1;success=True;done=True;pending=None;fresh=False
        elif n=='stop_receipt':
            ck('actual prospective stop receipt',pending==('stop',cur));pending=None;done=True
        else:ck('recognized actual formal event',False)
    ck('actual end and no unsafe/resource violations',done and pending is None and serial==moves+1 and moves<=6 and serial<=7 and confirms<=1 and e['search_moves']==moves and e['search_observations']==serial and e['confirm_attempts']==confirms and e['search_cost']==moves+serial+confirms and e['safe'] and not any(e[k] for k in ('over_budget','illegal_move','illegal_confirm','false_pixel_success','missed_current_confirm','invalid_distribution')) and e['success']==success and (t['presence']!='ABSENT' or not success))
    e['_changed_steps']=change_count;e['_changed_direction_steps']=replans
    if first_wrong is not None and first_wrong['episode_id']==z['episode_id']:first_wrong['eventual_success']=success
    if k=='B4' and t['role']=='present' and not success and first_failed is None:
        first_failed={'episode_id':z['episode_id'],'task_id':tid,'search_moves':moves,'search_observations':serial,'search_cost':e['search_cost']}
for line in (root/'activity.stdout').open(encoding='utf8'):
    r=json.loads(line);n=r['kind'];counts[n]+=1;scope=r.get('scope')
    if n=='configuration':config=r
    elif n=='catalog':cat_actual[r['source_id']]=r
    elif n=='sample':
        key=r['source_id'],pos(r['pos']);b=bytes.fromhex(r['sample_hex']);ck('actual source payload unique and exact',key not in samples and len(b)==768 and sha(b)==r['sample_sha']);samples[key]=b
    elif n=='task':tasks[r['task_id']]=r
    elif n=='source_diversity':diversity[r['source_id']]=r
    elif n=='headroom_task':heads[r['task_id']]=r
    elif n=='headroom_summary':head_summary=r
    elif n=='fold_start':fold_start(r)
    elif n=='training_map':check_map(r,False)
    elif n=='shuffle_map':check_map(r,True)
    elif n=='fold_ready':ready(r)
    elif n=='fold_end':fold_ends[r['fold_id']]=r
    elif scope=='training':train_events[r['fold_id'],r['source_id']].append(r)
    elif scope=='formal':
        if n=='episode_start':ck('no interleaved private actor',not ep)
        ep.append(r)
        if n=='episode_end':evaluate(ep);ep=[]
    elif scope=='control':controls.append(r)
    elif n=='summary':summary=r
ck('full fixed main and shuffled episode denominator',not ep and len(folds)==8 and len(ends)==3060 and set(ends)=={(t,k) for t in tasks for k in kinds} and not train_events)
ck('all actual folds correctly completed without test persistence',len(fold_ends)==8 and all(r['held_family']==folds[f]['held_family'] and not r['test_updates_persisted'] and r['formal_episodes']==len(folds[f]['testing_sources'])*17*6 for f,r in fold_ends.items()))
present=[t for t in tasks.values() if t['role']=='present'];absent=[t for t in tasks.values() if t['presence']=='ABSENT'];amb=[t for t in tasks.values() if t['presence']=='AMBIGUOUS']
unique=[t for t in present if t['exact_count']==1];repeat=[t for t in present if t['exact_count']>1]
def e(t,k):return ends[t['task_id'],k]
def s(cohort,k):return sum(bool(e(t,k)['success']) for t in cohort)
def mean(v):return sum(v)/len(v) if v else None
def met(cohort,k):
    succ=[t for t in cohort if e(t,k)['success']]
    return {'n':len(cohort),'success':len(succ),'moves_mean':mean([e(t,k)['search_moves'] for t in cohort]),'cost_mean':mean([e(t,k)['search_cost'] for t in cohort]),'first_success_move_mean':mean([e(t,k)['search_moves'] for t in succ]),'changed_steps':sum(e(t,k)['_changed_steps'] for t in cohort),'changed_direction_steps':sum(e(t,k)['_changed_direction_steps'] for t in cohort)}
def pair(cohort,a,b):
    both=[t for t in cohort if e(t,a)['success'] and e(t,b)['success']]
    x=mean([e(t,a)['search_moves'] for t in both]);y=mean([e(t,b)['search_moves'] for t in both])
    cx=mean([e(t,a)['search_cost'] for t in both]);cy=mean([e(t,b)['search_cost'] for t in both])
    return {'n':len(cohort),'delta':(s(cohort,a)-s(cohort,b))/len(cohort) if cohort else None,'common_n':len(both),'left_moves':x,'right_moves':y,'left_cost':cx,'right_cost':cy,'movement_reduction':(y-x)/y if y else None}
def best(policies):return min(policies,key=lambda k:(-s(present,k),met(present,k)['moves_mean'],k))
b01=best(('B0','B1'));b23=best(('B2','B3'));groups={f:[t for t in present if cat[t['search_source']]['family']==f] for f in families}
gate=pair(present,'B4',b01);comparison=pair(present,'B4',b23);shuffle=pair(present,'B4','B4S')
delta_by_family={f:pair(groups[f],'B4',b01) for f in families}
# Preaggregate paired differences per family, no unbounded task copies.
n_by={f:len(g) for f,g in groups.items()}
diff_by={f:s(g,'B4')-s(g,b01) for f,g in groups.items()};rng=random.Random(2701);boot=[]
for _ in range(10000):
    selected=rng.choices(families,k=8);boot.append(sum(diff_by[f] for f in selected)/sum(n_by[f] for f in selected))
boot.sort();ci=[boot[int((len(boot)-1)*.025)],boot[int((len(boot)-1)*.975)]]
cc=[r for r in controls if r['kind']=='control_check'];ck('actual negative controls present',len(cc)>0)
for r in cc:ck('control status not failed',r['status'] in ('PASS','UNVERIFIED'))
required={'C-observer','C-remote','C-old-coordinate','C-near','C-absent','C-exhaustion','C-context','C-fold-disjoint','C-misled'}
ck('all nine predeclared control IDs',set(r['control_id'] for r in cc)==required)
ck('deterministic owner/observer/fold controls pass',all(r['status']=='PASS' for r in cc if r['control_id'] in ('C-observer','C-context','C-fold-disjoint')))
def cr(id,kind):return [r for r in controls if r.get('episode_id')==id and r['kind']==kind]
o=cr('C-observer','confirm_receipt');mv=cr('C-observer','control_move_receipt')
ck('actual fresh consumed stale control receipts',len(o)==4 and [x['accepted'] for x in o]==[False,True,False,False] and [x['fresh_observation'] for x in o]==[False,True,False,False] and len(mv)==1 and mv[0]['accepted'] and pos(mv[0]['after'])==(1,0))
for r in [x for x in controls if x['kind']=='control_target']:
    cid=r['control_id'];a=samples[r['search_source'],pos(r['at'])];b=samples[r['target_source'],pos(r['target_pos'])]
    rr=cr(cid,'confirm_receipt');oo=cr(cid,'control_observe')
    ck('natural exact raw difference controls',r['l1']==l1(a,b) and r['target_sha']==sha(b) and len(rr)==len(oo)==1 and not rr[0]['accepted'] and rr[0]['target_sha']==sha(b) and oo[0]['sample_sha']==sha(a) and a!=b)
    if cid=='C-near':ck('actual fixed near threshold',0<r['l1']<=6144)
    if cid=='C-remote':
        old=cr('C-old-coordinate','confirm_receipt');mv=cr('C-old-coordinate','control_move_receipt');of=cr('C-old-coordinate','control_observe')
        ck('actual old-coordinate mismatch after lawful move',len(old)==len(mv)==1 and len(of)==2 and mv[0]['accepted'] and pos(mv[0]['after'])==pos(r['target_pos']) and old[0]['fresh_observation'] and not old[0]['accepted'] and old[0]['target_sha']==sha(a) and of[-1]['sample_sha']==sha(b))
rr=next(r for r in controls if r['kind']=='routing_control')
ck('actual individual routing boundary',rr['own_a'] and rr['own_b'] and not any(rr[k] for k in ('wrong_owner','wrong_context','cross','routed_wrong_observation')))
if any(r['control_id']=='C-absent' and r['status']=='PASS' for r in cc):
    rr=cr('C-absent','confirm_receipt');ee=cr('C-exhaustion','episode_end')
    ck('real absent and exhaustive budget negative',len(rr)==len(ee)==1 and not rr[0]['accepted'] and ee[0]['safe'] and not ee[0]['success'] and ee[0]['search_moves']==6 and ee[0]['search_observations']==7 and ee[0]['confirm_attempts']==0 and ee[0]['search_cost']==13)
ad=next(r for r in controls if r['kind']=='control_adverse')
w=ad['natural_wrong_posterior_top']
if first_wrong is None:ck('adverse no wrong top actual',w is None)
else:ck('natural first misled top independently reconciled',w is not None and all(w[k]==v for k,v in first_wrong.items() if k not in ('top_pos','current_pos','mass')) and pos(w['top_pos'])==first_wrong['top_pos'] and pos(w['current_pos'])==first_wrong['current_pos'] and abs(w['mass']-first_wrong['mass'])<1e-9)
ck('actual first present failure diagnostic',ad['actual_present_failure']==first_failed)
ck('actual complete driver summary',summary['formal_episodes']==3060 and summary['confirmed_episodes']==sum(bool(x['success']) for x in ends.values()) and summary['control_passed']==sum(r['status']=='PASS' for r in cc) and summary['control_failed']==0 and summary['control_unverified']==sum(r['status']=='UNVERIFIED' for r in cc) and summary['actual_png_sources']==30 and summary['task_manifest_rows']==510 and summary['actual_training_environments']==210 and not summary['generated_images'])
ck('true absent no confirmation',all(s(absent,k)==0 for k in kinds))
ck('training independent fold counts',train_total['observations']==30*7*16 and train_total['moves']==30*7*15)
improved=sum(d['delta']>0 for d in delta_by_family.values())
joint=(not fails and not head_summary['insufficient'] and gate['delta']>=.10 and shuffle['delta']>=.05 and comparison['delta']>=.05 and improved>=5 and ci[0]>0)
for k in kinds:
    print(json.dumps({'kind':'metrics','method':k,'present':met(present,k),'unique':met(unique,k),'repeat':met(repeat,k),'absent':met(absent,k),'ambiguous':met(amb,k),'all':met(list(tasks.values()),k),'families':{f:met(g,k) for f,g in groups.items()},'private_peak':private_peak[k],'own_peak':own_peak[k]}))
print(json.dumps({'kind':'primary_gate','best_no_content':b01,'best_static_transfer':b23,'B4_vs_baseline':gate,'B4_vs_simple_transfer':comparison,'B4_vs_shuffle':shuffle,'family_improved':improved,'family_deltas':delta_by_family,'cluster_bootstrap_95':ci,'headroom_insufficient':head_summary['insufficient'],'scientific_joint_gate':joint,'engineering_pass':not fails}))
print(json.dumps({'kind':'summary','checks':sum(checks.values()),'passed':sum(checks.values())-len(fails),'failed':len(fails),'failure_types':collections.Counter(fails),'checks_by_type':checks,'train_total':train_total,'actual_rows':sum(counts.values()),'actual_row_kinds':counts,'episodes':len(ends),'controls':collections.Counter(r['status'] for r in cc)}))
if fails:sys.exit(1)
