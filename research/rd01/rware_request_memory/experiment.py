"""E66: native RWARE service and request-positive memory; research only."""
from base64 import b64encode
from collections import deque
from hashlib import sha256
import json
import struct

STORAGE=frozenset((x,y) for x in (1,2,7,8) for y in range(1,9))
GOALS=frozenset(((4,10),(5,10)))
DIRS=((0,-1),(0,1),(-1,0),(1,0))
TURN=(0,3,1,2)
OFFSETS=tuple((x,y) for y in (-1,0,1) for x in (-1,0,1))
CAP=448976
MAX_STEPS=120
FINAL=2048
used=0

def canon(x):
    return json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode("ascii")

def h(x):
    return sha256(x).hexdigest()

def b64(x):
    return b64encode(x).decode("ascii")

def size(row):
    return len(canon(row))+1

def emit(row,limit=8192):
    global used
    n=size(row)
    assert n<=limit and used+n<=CAP
    used+=n
    print(canon(row).decode("ascii"),flush=True)

def stop(reason,case=None,t=None,detail=None):
    emit(["INVALID",case,t,reason,detail],FINAL)
    raise RuntimeError(reason)

def reserve(n):
    if used+n+FINAL>CAP:
        emit(["RESOURCE_CENSOR",used,n],FINAL)
        raise RuntimeError("RESOURCE_CENSOR")

def bounded(row,limit=8192):
    assert size(row)<=limit
    reserve(size(row))
    emit(row,limit)

def inside(p):
    return 0<=p[0]<10 and 0<=p[1]<11

def add(p,d):
    return p[0]+d[0],p[1]+d[1]

def decode(raw):
    assert len(raw)==284
    v=struct.unpack("<71f",raw)
    x,y=int(v[0]),int(v[1])
    assert (x,y)==v[:2] and inside((x,y))
    assert all(z in (0,1) for z in v[2:]) and sum(v[3:7])==1
    assert bool(v[7])==((x,y) not in STORAGE)
    direction=v[3:7].index(1)
    seen={}
    for i,delta in enumerate(OFFSETS):
        p=add((x,y),delta)
        a=v[8+7*i:15+7*i]
        assert sum(a[1:5])==1 and a[0]==(i==4) and a[6]<=a[5]
        assert a[1:5].index(1)==(direction if i==4 else 0)
        if not inside(p):
            assert not a[5] and not a[6]
        else:
            seen[p]=(bool(a[5]),bool(a[6]))
    assert not v[2] or seen[(x,y)][0]
    return (x,y,direction,bool(v[2]),seen)

def observe(raw):
    # No casting of native values; verify exact f32 representation.
    a,=raw
    assert a.dtype.str=="<f4" and a.shape==(71,) and a.flags.c_contiguous
    b=a.tobytes()
    decode(b)
    return b

def bfs(pose,loaded,origin):
    """All oriented shortest paths with deterministic action order."""
    q=deque([pose])
    d={pose:(0,None)}
    while q:
        s=q.popleft()
        x,y,dir_=s
        t=TURN.index(dir_)
        p=add((x,y),DIRS[dir_])
        options=[]
        if inside(p) and (not loaded or p not in STORAGE or p==origin):
            options.append((1,(*p,dir_)))
        options.extend(((2,(x,y,TURN[(t-1)%4])),(3,(x,y,TURN[(t+1)%4]))))
        dist,first=d[s]
        for action,next_ in options:
            if next_ not in d:
                d[next_]=(dist+1,action if first is None else first)
                q.append(next_)
    return d

def route(d,p):
    return min((dist,s,act) for s,(dist,act) in d.items() if s[:2]==p)

class Policy:
    """Only native own observations, own reward, own history, public source law."""
    def __init__(self,raw):
        self.raw=raw
        self.tick=0
        self.phase="SEARCH"
        self.deliveries=0
        self.unloads=0
        self.origin=None
        self.target=None
        self.positive={}
        self.negative=set()
        self.first_delivery=None
        self.pivot=None
        self.sense()

    def state(self):
        return [self.tick,self.phase,self.deliveries,self.unloads,self.origin,self.target,
                [[p,*t] for p,t in sorted(self.positive.items())],sorted(self.negative),
                self.first_delivery,self.pivot]

    def own_digest(self):
        return h(self.raw+canon(self.state()))

    def sense(self):
        x,y,dir_,carry,seen=decode(self.raw)
        for p,(s,r) in seen.items():
            if p not in STORAGE:continue
            if p==self.origin and carry:
                # Own moving shelf no longer represents stationary request evidence.
                self.positive.pop(p,None)
                continue
            if r:
                first=self.positive.get(p,(self.tick,self.tick))[0]
                self.positive[p]=(first,self.tick)
                self.negative.discard(p)
            else:
                self.positive.pop(p,None)
                self.negative.add(p)
        assert len(self.positive)<=2
        if self.target in self.negative:
            self.target=None

    def decision(self):
        x,y,dir_,carry,seen=decode(self.raw)
        pos=(x,y)
        d=bfs((x,y,dir_),carry,self.origin)
        if self.phase=="DELIVER":
            assert carry and self.origin in STORAGE
            dist,s,act=min(route(d,p) for p in GOALS)
            assert dist>0
            return act,None
        if self.phase=="RETURN":
            assert carry and self.origin in STORAGE
            dist,s,act=route(d,self.origin)
            return (4 if dist==0 else act),None
        assert self.phase=="SEARCH" and not carry and self.origin is None
        # With all stationary shelves present, exactly two queue positives.
        possible=STORAGE-self.negative
        candidates=set(self.positive)
        if len(possible)==2:
            candidates.update(possible)
        if self.target not in candidates:
            self.target=None
        if self.target is None and candidates:
            self.target=min((route(d,p)[0],p) for p in candidates)[1]
        if self.target is not None:
            dist,s,act=route(d,self.target)
            if dist==0:
                assert seen[pos]==(True,True)
                return 4,self.target
            return act,self.target
        # Only new current-epoch negative coverage is useful. No hidden scan.
        best=None
        relevant=possible-set(self.positive)
        for s,(dist,act) in d.items():
            coverage=sum(add(s[:2],delta) in relevant for delta in OFFSETS)
            if coverage and dist>0:
                key=(dist,-coverage,s)
                if best is None or key<best[0]:
                    best=(key,act)
        if best is None:
            return None,None
        return best[1],None

    def advance(self,raw,action,reward,forget=False):
        old=decode(self.raw)
        new=decode(raw)
        self.tick+=1
        self.raw=raw
        x,y,dir_,carry,seen=new
        if action==4:
            assert old[:3]==new[:3] and old[3]!=carry
            if carry:
                assert self.phase=="SEARCH" and old[4][old[:2]]==(True,True)
                self.origin=old[:2]
                self.positive.pop(self.origin,None)
                self.target=None
                self.phase="DELIVER"
            else:
                assert self.phase=="RETURN" and self.origin==(x,y) and reward==0
                self.origin=None
                self.phase="SEARCH"
                self.unloads+=1
                self.target=None
                if self.unloads==1:
                    self.pivot=self.tick
                    if forget:self.positive.clear()
        else:
            assert old[3]==carry
            if action==1:
                assert (x,y)==add(old[:2],DIRS[old[2]]) and dir_==old[2]
            elif action in (2,3):
                assert (x,y)==old[:2] and dir_==TURN[(TURN.index(old[2])+(-1 if action==2 else 1))%4]
            else:
                assert False
        if reward:
            assert reward==1 and self.phase=="DELIVER" and carry and (x,y) in GOALS
            self.deliveries+=1
            if self.deliveries==1:self.first_delivery=self.tick
            self.phase="RETURN"
            self.negative.clear()
        self.sense()
        assert self.unloads<=self.deliveries<=2

    def probe(self,max_age=None):
        # Reader-only first-decision reconstruction; no native call or mutation.
        old_pos,old_target=self.positive,self.target
        try:
            self.positive={p:t for p,t in old_pos.items() if max_age is None or self.tick-t[1]<=max_age}
            return self.decision()
        finally:
            self.positive,self.target=old_pos,old_target

def native(env,raw,reward,terminated,truncated,np):
    """Evaluator-only exact reconstruction, never returned to Policy."""
    a,=env.agents
    assert a.id==1 and len(env.shelfs)==32 and env.grid.dtype.str=="<i4" and env.grid.shape==(2,11,10)
    assert env.renderer is None and env.grid_size==(11,10)
    assert tuple(env.goals)==((4,10),(5,10))
    assert all(bool(env.highways[y,x])==((x,y) not in STORAGE) for x in range(10) for y in range(11))
    shelves=tuple((int(s.x),int(s.y)) for s in env.shelfs)
    assert tuple(s.id for s in env.shelfs)==tuple(range(1,33))
    assert len(set(shelves))==32 and all(inside(p) for p in shelves)
    queue=tuple(int(s.id) for s in env.request_queue)
    assert len(queue)==len(set(queue))==2 and all(1<=i<=32 for i in queue)
    carry=0 if a.carrying_shelf is None else int(a.carrying_shelf.id)
    agent=[int(a.x),int(a.y),int(a.dir.value),carry,bool(a.has_delivered),
           None if a.req_action is None else int(a.req_action.value),
           None if a.prev_x is None else int(a.prev_x),None if a.prev_y is None else int(a.prev_y)]
    assert not agent[4]
    rebuilt=np.zeros((2,11,10),dtype="<i4")
    rebuilt[0,a.y,a.x]=1
    for i,(x,y) in enumerate(shelves,1):rebuilt[1,y,x]=i
    assert np.array_equal(rebuilt,env.grid)
    x,y,dir_,loaded,seen=decode(raw)
    assert (x,y,dir_,loaded)==(*agent[:3],bool(carry))
    assert not carry or shelves[carry-1]==(x,y)
    assert all((bool(rebuilt[1,p[1],p[0]]),int(rebuilt[1,p[1],p[0]]) in queue)==v
               for p,v in seen.items())
    cells=bytes(y*10+x for x,y in shelves)
    tick=int(env._cur_steps)
    inactive=int(env._cur_inactive_steps)
    context=[agent,queue,tick,inactive,float(reward).hex(),bool(terminated),bool(truncated)]
    digest=h(env.grid.tobytes(order="C")+canon(context))
    return [b64(raw),b64(cells),agent,queue,inactive,float(reward).hex(),bool(terminated),bool(truncated)],digest

class Trial:
    def __init__(self,case,seed,arm,Warehouse,RewardType,ObservationType,np):
        self.case,self.seed,self.arm=case,seed,arm
        self.np=np
        self.env=Warehouse(shelf_columns=3,column_height=8,shelf_rows=1,n_agents=1,msg_bits=0,
                           sensor_range=1,request_queue_size=2,max_inactivity_steps=None,max_steps=500,
                           reward_type=RewardType.INDIVIDUAL,observation_type=ObservationType.FLATTENED,
                           normalised_coordinates=False,render_mode=None)
        reserve(1024)
        obs,info=self.env.reset(seed=seed)
        raw=observe(obs)
        assert info=={}
        self.p=Policy(raw)
        self.steps=0
        self.status=None
        self.prefix=[]
        self.pivot_state=None
        self.pivot_probe=None
        self.r16=None
        self.witness=None
        self.actual_first_suffix=None
        fields,digest=native(self.env,raw,0,False,False,np)
        self.prefix.append((raw,digest,self.p.own_digest()))
        rng=self.env.np_random.bit_generator.state
        emit(["M",case,seed,arm,*fields,self.p.phase,digest,rng],1024)

    def step(self,prefix):
        p=self.p
        assert self.status is None and self.steps==p.tick and self.steps<MAX_STEPS
        prior=p.own_digest()
        action,target=p.decision()
        if action is None:
            self.status="NO_LEGAL_INFORMATION_ACTION"
            return
        pre=["P",self.case,self.steps+1,action,prior]
        assert size(pre)<=128
        reserve(size(pre)+768+1024)
        emit(pre,128)
        if not prefix and self.actual_first_suffix is None:
            self.actual_first_suffix=action
        self.steps+=1
        obs,rewards,term,trunc,info=self.env.step([action])
        # Preserve actual raw immediately if later native law admission fails.
        raw=None
        fields=None
        try:
            raw=observe(obs)
            reward,=rewards
            reward=float(reward)
            assert reward in (0,1) and info=={} and type(term) is bool and type(trunc) is bool
            assert self.env._cur_steps==self.steps
            fields,digest=native(self.env,raw,reward,term,trunc,self.np)
            assert fields[2][5]==action
            p.advance(raw,action,reward,forget=self.arm=="C")
            row=["R",self.case,self.steps,*fields,p.phase,digest]
            if size(row)>768:raise ValueError("RETURN_ROW_OVERFLOW")
        except Exception as e:
            if raw is None and len(obs)==1 and hasattr(obs[0],"tobytes") and obs[0].nbytes<=284:
                raw=obs[0].tobytes()
            emit(["INVALID_ACTUAL",self.case,self.steps,None if raw is None else b64(raw),
                  fields,type(e).__name__,str(e)[:160]],2048)
            stop("NATIVE_OR_OWN_RETURN_ADMISSION",self.case,self.steps)
        emit(row,768)
        if reward:
            bounded(["E",self.case,self.steps,"RENEWAL",self.env.np_random.bit_generator.state],1024)
        if prefix:
            # Exclude only boundary arm intervention; previous source digest
            # and exact raw actual return still part of paired prefix.
            self.prefix.append((raw,digest,prior,action))
        if term or trunc:self.status="NATIVE_TERMINATED" if term else "NATIVE_TRUNCATED"
        elif p.unloads==2:self.status="COMPLETE"
        elif self.steps==MAX_STEPS:self.status="EXTERNAL_CENSORED"

    def pivot_record(self):
        p=self.p
        if p.pivot is None:return None
        assert p.tick==p.pivot
        self.pivot_state=p.state()
        self.pivot_probe=p.probe()
        self.r16=p.probe(16)
        action,target=self.pivot_probe
        seen=decode(p.raw)[4]
        self.witness=None
        if target in p.positive:
            first,last=p.positive[target]
            # Evaluator-only source confirmation after read-only actor probe.
            current_requested=any((int(s.x),int(s.y))==target for s in self.env.request_queue)
            self.witness=[target,first,last,p.tick-last,target not in seen,
                          first<p.first_delivery,last<p.tick,current_requested]
        return [self.case,self.pivot_state,self.pivot_probe,self.r16,self.witness]

def run():
    from rware.warehouse import Warehouse,RewardType,ObservationType
    import numpy as np
    bounded(["LAW","E66", "P:case,t,action,sha256(prior_f32_bytes+canonical_predecision_state)",
             "R:case,t,raw_f32_b64,ordered_shelf_cells_b64,agent,queue,inactivity,reward_f64_hex,terminal,trunc,phase,world_digest",
             "M:case,seed,arm,return_fields,phase,digest,rng",
             "agent:x,y,dir,carryID_or0,has_delivered,accepted_action_or_null,prev_x,prev_y",
             "world_digest:sha256(native_le_i32_C_grid+canonical([agent,queue,tick,inactivity,rewardhex,terminal,trunc]))",
             "policy_state:tick,phase,deliveries,unloads,origin,target,sorted_positive_coord_first_last,sorted_negative,first_delivery,pivot"])
    trials=[Trial(i,seed,arm,Warehouse,RewardType,ObservationType,np)
            for i,(seed,arm) in enumerate(( (0,"F"),(0,"C"),(1,"F"),(1,"C") ))]
    for t in trials:
        while t.status is None and t.p.pivot is None:t.step(True)
    # Compare before any post-boundary decision or probe.
    matched=[]
    for f,c in zip(trials[::2],trials[1::2],strict=True):
        equal=f.prefix==c.prefix and f.p.pivot==c.p.pivot
        matched.append(equal)
    bounded(["PREFIX_GATE",matched,[t.steps for t in trials],[t.p.pivot for t in trials]])
    if not all(matched):stop("PREFIX_MISMATCH")
    pivots=[t.pivot_record() for t in trials]
    bounded(["PIVOTS",pivots])
    qualification=[]
    for f,c in zip(trials[::2],trials[1::2],strict=True):
        w=f.witness
        qualified=bool(w and w[3]>16 and w[4] and w[5] and w[6] and w[7] and f.pivot_probe[0] is not None
                       and c.pivot_probe[0] is not None and f.pivot_probe[0]!=c.pivot_probe[0]
                       and f.r16[0]!=f.pivot_probe[0])
        qualification.append(qualified)
    for t in trials:
        while t.status is None:t.step(False)
    qualification=[bool(q and f.actual_first_suffix is not None and c.actual_first_suffix is not None
                        and f.actual_first_suffix==f.pivot_probe[0] and c.actual_first_suffix==c.pivot_probe[0]
                        and f.actual_first_suffix!=c.actual_first_suffix)
                   for q,f,c in zip(qualification,trials[::2],trials[1::2],strict=True)]
    ends=[[t.case,t.status,t.steps,t.p.deliveries,t.p.unloads,t.p.pivot,
           None if t.p.pivot is None else t.steps-t.p.pivot] for t in trials]
    gains=[]
    for f,c in zip(trials[::2],trials[1::2],strict=True):
        gains.append(bool(f.p.pivot is not None and c.p.pivot is not None and f.status=="COMPLETE"
                          and c.status in ("COMPLETE","EXTERNAL_CENSORED")
                          and f.steps-f.p.pivot<c.steps-c.p.pivot))
    bounded(dict(result="E66_RWARE_REQUEST_MEMORY_COMPLETE_PENDING_EXTERNAL_AUDIT",
                 actual_steps=sum(t.steps for t in trials),ends=ends,qualified=qualification,gains=gains,
                 actual_first_suffix=[t.actual_first_suffix for t in trials],
                 verdict="BOUNDED_EVENT_CACHE_USEFUL" if all(qualification) and all(gains) else "NO_ADOPTION"))
