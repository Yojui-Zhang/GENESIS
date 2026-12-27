"""E88 bounded actual cross-job local topology acquisition, not hidden-map access."""
from collections import deque
from hashlib import sha256
from typing import NamedTuple
import json

CAP,PRE,RET,FINAL,META=448976,160,144,8192,32768
LIMIT=72
DIRS=((1,0),(-1,0),(0,1),(0,-1))
LANDMARKS=(0,4,20,23)  # declared public task station coordinates, not obstacles
used=meta_used=0


def canon(v):
    return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode("ascii")


def h(v):
    return sha256(canon(v)).hexdigest()


def size(v):
    return len(canon(v))+1


def emit(v,limit=8192):
    global used
    raw=canon(v)
    n=len(raw)+1
    assert n<=limit and used+n<=CAP
    used+=n
    print(raw.decode("ascii"),flush=True)


def reserve(n):
    if used+n+FINAL>CAP:
        emit(["RESOURCE_CENSOR",used,n],FINAL)
        raise RuntimeError("RESOURCE_CENSOR")


def meta(v):
    global meta_used
    n=size(v)
    assert meta_used+n<=META
    reserve(n)
    emit(v)
    meta_used+=n


def stop(why,data):
    emit(["INVALID",why,data],FINAL)
    raise RuntimeError(why)


def decode(obs):
    """Public integer observation contract, not native env access."""
    assert type(obs) is int and 0<=obs<500
    d=obs%4
    p=(obs//4)%5
    c=(obs//20)%5
    r=obs//100
    return r,c,p,d


def encode(r,c,p,d):
    assert 0<=r<5 and 0<=c<5 and 0<=p<=4 and 0<=d<4
    return ((r*5+c)*5+p)*4+d


def node(obs):
    r,c,p,d=decode(obs)
    return 5*r+c


def neighbor(i,a):
    assert 0<=i<25 and 0<=a<4
    r,c=divmod(i,5)
    dr,dc=DIRS[a]
    r,c=r+dr,c+dc
    return 5*r+c if 0<=r<5 and 0<=c<5 else None


# Public possible lattice, independent of the actual hidden map. Index each
# reciprocal undirected edge once in row-major node and positive S/E order.
EDGES=tuple((i,j) for i in range(25) for a in (0,2) if (j:=neighbor(i,a)) is not None)
assert len(EDGES)==40 and len(set(EDGES))==40
EDGES_INDEX={edge:k for k,edge in enumerate(EDGES)}


def edge_index(i,j):
    return EDGES_INDEX[(min(i,j),max(i,j))]


def decode_map(state):
    assert type(state) is bytes and len(state)==10
    word=int.from_bytes(state,"little")
    statuses=tuple((word>>(2*i))&3 for i in range(40))
    assert all(s in (0,1,2) for s in statuses)
    return word,statuses


def map_bytes(word):
    assert type(word) is int and 0<=word<1<<80
    return word.to_bytes(10,"little")


def local_edges(obs,mask):
    """Exact own actual local move observations, reciprocal edge semantics."""
    assert type(mask) is int and 0<=mask<64
    pos=node(obs)
    out=[]
    for a in range(4):
        available=bool(mask&(1<<a))
        j=neighbor(pos,a)
        if j is None:
            assert not available
        else:
            out.append((edge_index(pos,j),1 if available else 2))
    return tuple(out)


def update(state,obs,mask):
    """Pure, only actual own fresh position and mask; contradictory source fails."""
    word,statuses=decode_map(state)
    for e,new in local_edges(obs,mask):
        existing=statuses[e]
        assert existing in (0,new)
        if existing==0:
            word|=new<<(2*e)
    result=map_bytes(word)
    decode_map(result)
    return result


def known_closed(state):
    _,s=decode_map(state)
    return sum(1<<i for i,v in enumerate(s) if v==2)


def coverage(state):
    _,s=decode_map(state)
    return sum(v!=0 for v in s)


def bfs(pos,goal,closed):
    """Temporary exact optimistic shortest route, FIFO/ascending native action."""
    assert 0<=pos<25 and 0<=goal<25 and type(closed) is int and 0<=closed<1<<40
    q=deque(((pos,()),))
    seen={pos}
    while q:
        i,route=q.popleft()
        if i==goal:return route
        for a in range(4):
            j=neighbor(i,a)
            if j is not None and j not in seen and not closed&(1<<edge_index(i,j)):
                seen.add(j)
                q.append((j,(*route,a)))
    raise RuntimeError("NO_OPTIMISTIC_ROUTE")


class Choice(NamedTuple):
    action:int
    route:tuple
    goal:int


def choose_from_closed(obs,mask,closed):
    """Closed-only analytical representation; no unobserved map or source."""
    r,c,p,d=decode(obs)
    pos=r*5+c
    goal=LANDMARKS[d] if p==4 else LANDMARKS[p]
    if pos==goal:
        a=5 if p==4 else 4
        assert mask&(1<<a)
        return Choice(a,(),goal)
    route=bfs(pos,goal,closed)
    assert route and mask&(1<<route[0])
    return Choice(route[0],route,goal)


def choose(obs,mask,state):
    """Pure actor: current native own packet + exact 10 private bytes only."""
    _,statuses=decode_map(state)
    # Confirm that the already-recorded fresh current local source is present;
    # this is validation, not a new sensing or history acquisition operation.
    assert all(statuses[e]==s for e,s in local_edges(obs,mask))
    return choose_from_closed(obs,mask,known_closed(state))


def route_edges(pos,route):
    out=[]
    for a in route:
        j=neighbor(pos,a)
        assert j is not None
        out.append(edge_index(pos,j))
        pos=j
    return tuple(out)


class Own(NamedTuple):
    tick:int
    obs:int
    mask:int
    prob:float
    previous:int|None
    reward:int|None
    terminated:bool
    truncated:bool


def bind(p,state):
    return h([p,state.hex()])


def info_values(info):
    """Actual native returned probability and six int8 bits, no other fields."""
    assert type(info) is dict and set(info)=={"prob","action_mask"}
    prob=info["prob"]
    a=info["action_mask"]
    assert type(prob) is float and prob==1.0
    assert a.shape==(6,) and a.dtype.str=="|i1" and a.flags.c_contiguous
    raw=a.tobytes(order="C")
    assert len(raw)==6 and all(x in (0,1) for x in raw)
    return prob,sum(x<<i for i,x in enumerate(raw))


def invalid_info(info):
    # Bounded lossless native mask bytes when available; preserve otherwise
    # returned probability and repr to make the failed admission diagnosable.
    if type(info) is dict:
        a=info.get("action_mask")
        raw=None
        if getattr(a,"nbytes",1000)<=64 and hasattr(a,"tobytes"):
            raw=a.tobytes().hex()
        prob=info.get("prob")
        return [repr(prob)[:80],raw,str(getattr(a,"dtype",None)),repr(getattr(a,"shape",None)),repr(info)[:256]]
    return repr(info)[:256]


# Evaluator only: independent source audit of official frozen dry graph.
# No policy, choose(), update(), map or private receipt reads this table.
# From the exact official source MAP (not any mounted native env.desc/P):
# row0 and1 have wall columns1–2; row3 and4 have walls0–1 and2–3.
EVAL_BLOCKED={(1,2),(6,7),(15,16),(17,18),(20,21),(22,23)}
EVAL_MASK=sum(1<<EDGES_INDEX[e] for e in EVAL_BLOCKED)


def validate_mask(obs,actual):
    r,c,p,d=decode(obs)
    pos=r*5+c
    mask=0
    for a in range(4):
        j=neighbor(pos,a)
        if j is not None and (min(pos,j),max(pos,j)) not in EVAL_BLOCKED:mask|=1<<a
    if p<4 and pos==LANDMARKS[p]:mask|=1<<4
    if p==4 and pos in LANDMARKS:mask|=1<<5
    assert actual==mask


def validate_return(prior,action,obs,mask,reward,term,trunc):
    r,c,p,d=decode(prior.obs)
    pos=r*5+c
    assert type(reward) is int and type(term) is bool and type(trunc) is bool and not trunc
    assert type(action) is int and 0<=action<=5 and prior.mask&(1<<action)
    if action<4:
        j=neighbor(pos,action)
        assert j is not None and (min(pos,j),max(pos,j)) not in EVAL_BLOCKED
        rr,cc=divmod(j,5)
        expected=(encode(rr,cc,p,d),-1,False)
    elif action==4:
        assert p<4 and pos==LANDMARKS[p]
        expected=(encode(r,c,4,d),-1,False)
    else:
        assert p==4 and pos==LANDMARKS[d]
        expected=(encode(r,c,d,d),20,True)
    assert (obs,reward,term)==expected
    validate_mask(obs,mask)


def record_origins(origins,job,p):
    """Evaluator-only source provenance, never passed to policy."""
    for edge,status in local_edges(p.obs,p.mask):
        if status==2 and edge not in origins:
            origins[edge]=(job,p.tick,p.obs,p.mask)


class Trial:
    """One fresh genuine native job, continuing only one ten-byte actor map."""
    def __init__(self,case,root,job,arm,carry,prior_origins,Env):
        self.case,self.root,self.job,self.arm=case,root,job,arm
        self.seed=3*root+job
        assert arm in ("F","R")
        decode_map(carry)
        self.carry=carry
        self.start_map=carry if arm=="F" else bytes(10)
        self.prior_origins=dict(prior_origins) if arm=="F" else {}
        assert set(self.prior_origins)=={i for i in range(40) if known_closed(self.start_map)&(1<<i)}
        self.origins=dict(self.prior_origins)
        self.env=Env(render_mode=None,is_rainy=False,fickle_passenger=False)
        assert self.env.render_mode is None and self.env.fickle_passenger is False
        assert self.env.observation_space.n==500 and self.env.action_space.n==6
        reserve(512)
        obs,info=self.env.reset(seed=self.seed)
        try:
            r,c,p,d=decode(obs)
            assert p<4 and p!=d
            prob,mask=info_values(info)
            validate_mask(obs,mask)
            self.p=Own(0,obs,mask,prob,None,None,False,False)
            self.state=update(self.start_map,obs,mask)
        except (AssertionError,ValueError,TypeError,IndexError,AttributeError,OverflowError) as exc:
            emit(["INVALID_ACTUAL_RESET",case,job,self.seed,repr(obs)[:100],invalid_info(info),
                  carry.hex(),self.start_map.hex(),type(exc).__name__,str(exc)[:160]],FINAL)
            raise
        record_origins(self.origins,job,self.p)
        self.initial=self.p
        self.initial_state=self.state
        self.steps=0
        self.reward=0
        self.shadow_matches=0
        self.decisions=[]  # evaluator-only audit tape, never enters actor
        self.first_choice=None
        self.seen=0
        for e,s in local_edges(obs,mask):self.seen|=1<<e
        meta(["M",case,root,job,arm,self.seed,self.p,self.carry.hex(),self.start_map.hex(),self.state.hex(),bind(self.p,self.state)])

    def step(self):
        p,state=self.p,self.state
        assert p.tick==self.steps<LIMIT and not p.terminated and not p.truncated
        choice=choose(p.obs,p.mask,state)
        if self.first_choice is None:self.first_choice=choice
        # Explicit 5-byte known-blocked-only analytical shadow, exactly
        # same observed blocked bits; no additional native action or payoff.
        closed=known_closed(state).to_bytes(5,"little")
        shadow=choose_from_closed(p.obs,p.mask,int.from_bytes(closed,"little"))
        assert shadow==choice
        self.shadow_matches+=1
        pre=["P",self.case,self.job,p.tick,bind(p,state),state.hex(),choice.action,len(choice.route)]
        assert size(pre)<=PRE
        reserve(PRE+RET)
        emit(pre,PRE)
        self.steps+=1
        obs,reward,term,trunc,info=self.env.step(choice.action)
        t=self.steps
        try:
            prob,mask=info_values(info)
            validate_return(p,choice.action,obs,mask,reward,term,trunc)
            new=update(state,obs,mask)
            fresh=Own(t,obs,mask,prob,choice.action,reward,term,trunc)
            row=["R",self.case,self.job,t,obs,mask,prob,reward,term,trunc,new.hex(),bind(fresh,new)]
            assert size(row)<=RET and size(pre)+size(row)<=PRE+RET
        except (AssertionError,ValueError,TypeError,IndexError,AttributeError,OverflowError) as exc:
            emit(["INVALID_ACTUAL",self.case,self.job,t,choice.action,repr(obs)[:100],repr(reward)[:100],
                  repr(term)[:40],repr(trunc)[:40],invalid_info(info),type(exc).__name__,str(exc)[:160]],FINAL)
            raise
        emit(row,RET)
        self.decisions.append((p,state,choice,self.seen,fresh,new))
        record_origins(self.origins,self.job,fresh)
        for edge,status in local_edges(obs,mask):self.seen|=1<<edge
        self.reward+=reward
        self.p,self.state=fresh,new

    def summary(self,duplicate_task,duplicate_reset):
        assert len(self.decisions)==self.steps==self.p.tick==self.shadow_matches
        assert not self.p.truncated
        censored=not self.p.terminated
        assert not censored or self.steps==LIMIT
        assert self.reward==(21-self.steps if self.p.terminated else -self.steps)
        assert self.first_choice is not None
        return ["JOB",self.case,self.root,self.job,self.arm,self.steps,self.reward,self.p.terminated,censored,
                duplicate_task,duplicate_reset,self.first_choice,tuple(d[2].action for d in self.decisions),
                self.shadow_matches,coverage(self.state),self.state.hex(),bind(self.p,self.state)]


def compare(f,r):
    """Actual paired prefix only, plus separately marked evaluator-only route diagnostic."""
    assert f.root==r.root and f.job==r.job and f.arm=="F" and r.arm=="R" and f.initial==r.initial
    divergence=None
    for i,(a,b) in enumerate(zip(f.decisions,r.decisions)):
        fp,fm,fc,fs,fr,fn=a
        rp,rm,rc,rs,rr,rn=b
        assert fp==rp and fs==rs
        f_closed,r_closed=known_closed(fm),known_closed(rm)
        assert f_closed&r_closed==r_closed
        if fc.action!=rc.action:
            extra=f_closed&~r_closed
            old_only=extra&known_closed(f.start_map)&~fs
            assert extra==old_only
            route_mask=sum(1<<e for e in route_edges(node(rp.obs),rc.route))
            witness=old_only&route_mask
            origins=[]
            for edge in range(40):
                if witness&(1<<edge):
                    prior=f.prior_origins[edge]
                    assert prior[0]<f.job and (edge,2) in local_edges(prior[2],prior[3])
                    origins.append((edge,*prior))
            # Hypothetical diagnostic route only; no source or outcome
            # obtained from a native action other than each actual F/R choice.
            diagnostic=choose_from_closed(rp.obs,rp.mask,r_closed|old_only)
            assert diagnostic==fc
            divergence=[i,fp,fm.hex(),rm.hex(),fc,rc,f"{old_only:010x}",tuple(origins),diagnostic,
                        fr.obs,rr.obs,fr.reward,rr.reward]
            break
        assert fr==rr
    if divergence is None:
        assert len(f.decisions)==len(r.decisions) and f.reward==r.reward and f.p==r.p
    benefit=(f.reward>r.reward and (not(f.p.terminated and r.p.terminated) or f.steps<r.steps))
    qualified=(divergence is not None and bool(divergence[7]) and benefit)
    if f.job==0:
        assert divergence is None and f.initial_state==r.initial_state and f.state==r.state
        assert f.decisions==r.decisions and f.reward==r.reward
    return ["PAIR",f.root,f.job,f.initial.obs,f.initial.mask,divergence,f.steps,r.steps,f.reward,r.reward,
            f.p.terminated,r.p.terminated,bool(benefit),bool(qualified)]


def run():
    from gymnasium.envs.toy_text.taxi import TaxiEnv
    meta(["LAW","E88","public own Taxi integer decode row=x//100,col=(x//20)%5,p=(x//4)%5,d=x%4",
          "station public nodes R0/G4/Y20/B23; action indices 0S,1N,2E,3W,4pickup,5correctdrop",
          "40 public undirected grid edges indexed row-major node then positive S/E, 10B little endian 2bits each unknown0/open1/blocked2",
          "actor current source int state and native six-bit local mask plus10B private map only; FIFO exact optimistic BFS ascending native action index; no hidden graph or learned routes",
          "own [local_tick,native_obs,mask_bits,actual_prob,prior_action_or_null,actual_reward_or_null,native_terminated,native_truncated]; bound SHA canonical JSON [own,map_hex]",
          "M [case,root,job,arm,seed_evaluator_only,actual_reset_own,old_map,pre_ingest_map,post_ingest_map,bound_sha]",
          "P [case,job,source_tick,bound_sha,exact_prior_map_hex,actual_selected_action,planned_movement_route_len]",
          "R [case,job,return_tick,actual_native_obs,actual_mask_bits,actual_prob,actual_reward,terminated,truncated,updated_map_hex,bound_sha]",
          "JOB [case,root,job,arm,actual_steps,actual_reward,actual_success,external_cap_censored,duplicate_task_in_root,duplicate_reset_in_root,first_choice,all_actual_actions,closed_only_shadow_matches,final_map_coverage,final_map_hex,final_bound_sha]",
          "Choice [action,temporary_BFS_route,goal_node]; PAIR [root,job,initial_obs,initial_mask,first_divergence_or_null,F_steps,R_steps,F_reward,R_reward,F_success,R_success,actual_benefit,older_edge_qualified]",
          "divergence [source_tick,identical_prior_own,F_map,R_map,F_choice,R_choice,older_blocked_extra_40bit_hex,older_R_route_edge_sources(edge,prior_job,prior_tick,actual_obs,actual_mask),R_plus_old_blocked_diagnostic_choice,actual_F_return_obs,actual_R_return_obs,F_return_reward,R_return_reward]",
          "true static source graph used ONLY by evaluator to audit actual native masks, transitions, and lower bound; no actor env.P, desc, remote mask, history log or seed; no off-policy reward.",
          "exact three root sequences, three jobs each, fresh paired direct default TaxiEnv per job seed3*root+job. Native trunc false; external72 cap explicitly censored."])
    results=[]
    job_rewards={"F":[[0]*3 for _ in range(3)],"R":[[0]*3 for _ in range(3)]}
    job_success={"F":[[False]*3 for _ in range(3)],"R":[[False]*3 for _ in range(3)]}
    total=0
    duplicate_tasks=[]
    duplicate_resets=[]
    for root in range(3):
        carry={"F":bytes(10),"R":bytes(10)}
        origins={"F":{},"R":{}}
        tasks=[];resets=[]
        for job in range(3):
            f=Trial(2*root,root,job,"F",carry["F"],origins["F"],TaxiEnv)
            r=Trial(2*root+1,root,job,"R",carry["R"],origins["R"],TaxiEnv)
            assert f.env is not r.env
            equal=f.initial==r.initial
            meta(["RESET_GATE",root,job,equal,f.initial.obs,f.initial.mask,r.initial.obs,r.initial.mask])
            if not equal:stop("ACTUAL_PAIRED_RESET_MISMATCH",[root,job])
            row,col,p,d=decode(f.initial.obs)
            dup_task=(p,d) in tasks;dup_reset=f.initial.obs in resets
            if dup_task:duplicate_tasks.append((root,job,p,d))
            if dup_reset:duplicate_resets.append((root,job,f.initial.obs))
            tasks.append((p,d));resets.append(f.initial.obs)
            # Paired resets have already happened, verified before either arm acts.
            for t in (f,r):
                while not t.p.terminated and t.steps<LIMIT:t.step()
                meta(t.summary(dup_task,dup_reset))
                carry[t.arm]=t.state
                origins[t.arm]=dict(t.origins)
                job_rewards[t.arm][root][job]=t.reward
                job_success[t.arm][root][job]=t.p.terminated
                total+=t.steps
            paired=compare(f,r)
            results.append(paired)
            meta(paired)
    later_F=[sum(x[1:]) for x in job_rewards["F"]]
    later_R=[sum(x[1:]) for x in job_rewards["R"]]
    success_F=sum(sum(x[1:]) for x in job_success["F"])
    success_R=sum(sum(x[1:]) for x in job_success["R"])
    witness=sum(row[-1] for row in results if row[2]>0)
    aggregate=sum(later_F)-sum(later_R)
    worst=min(later_F)>=min(later_R)
    # Exact true-graph shortest demand cost is a diagnostic source theorem,
    # not an actor or counterfactual actual outcome; no new native action.
    lower=[]
    for p in results:
        _,root,job,obs,mask,*_=p
        rr,cc,passenger,destination=decode(obs)
        pickup=LANDMARKS[passenger];drop=LANDMARKS[destination]
        bound=len(bfs(rr*5+cc,pickup,EVAL_MASK))+len(bfs(pickup,drop,EVAL_MASK))+2
        assert bound<=18
        assert (not p[10] or p[6]>=bound) and (not p[11] or p[7]>=bound)
        lower.append((root,job,bound))
    meta(dict(kind="summary",result="E88_CROSS_JOB_TOPOLOGY_COMPLETE_PENDING_EXTERNAL_AUDIT",
              actual_native_calls=total,actual_fresh_native_jobs=18,paired_first_job_parity=True,
              job_actual_rewards=job_rewards,job_actual_successes=job_success,
              actual_later_reward_per_root={"F":later_F,"R":later_R},aggregate_later_reward_delta=aggregate,
              actual_later_successes={"F":success_F,"R":success_R},worst_root_not_worse=worst,
              actual_older_blocked_edge_benefit_witnesses=witness,
              duplicate_tasks=duplicate_tasks,duplicate_resets=duplicate_resets,
              evaluator_only_true_graph_min_steps=lower,
              adoption_candidate=bool(witness>0 and aggregate>0 and success_F>=success_R and worst),
              no_general_learning_or_formal_world_authority_claim=True))
