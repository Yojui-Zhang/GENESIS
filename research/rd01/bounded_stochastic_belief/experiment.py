"""E75 bounded selected-action stochastic belief, unmodified POPGym native task."""
from hashlib import sha256
from typing import NamedTuple
import json
import math
import struct

ARMS=10
LIMIT=200
WINDOW=48
SIZES={"B":32,"R":32,"C":2}
CAP=448976
FINAL=8192
PRE_LIMIT=192
RETURN_LIMIT=128
used=0

def canon(x):
    return json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode("ascii")

def h(b):
    return sha256(b).hexdigest()

def size(row):
    return len(canon(row))+1

def emit(row,limit=8192):
    global used
    n=size(row)
    assert n<=limit and used+n<=CAP
    used+=n
    print(canon(row).decode("ascii"),flush=True)

def reserve(n):
    if used+n+FINAL>CAP:
        emit(["RESOURCE_CENSOR",used,n],FINAL)
        raise RuntimeError("RESOURCE_CENSOR")

def bounded(row,limit=8192):
    assert size(row)<=limit
    reserve(size(row))
    emit(row,limit)

def stop(reason,case=None,tick=None,detail=None):
    emit(["INVALID",case,tick,reason,detail],FINAL)
    raise RuntimeError(reason)

class Packet(NamedTuple):
    tick:int
    last_arm:int | None
    obs:int
    reward_hex:str

def own_sha(p):
    return h(canon(list(p)))

def visited_mask(state):
    word=int.from_bytes(state[:2],"little")
    assert 0<=word<(1<<ARMS)
    return word

def encode_b(visited,counts,last,tick):
    assert len(counts)==len(last)==ARMS
    assert 0<=visited<(1<<ARMS)
    assert sum(s+f for s,f in counts)==tick
    for i,((s,f),t) in enumerate(zip(counts,last,strict=True)):
        assert all(type(v) is int and 0<=v<=LIMIT for v in (s,f,t))
        assert (s+f>0)==bool((visited>>i)&1)==(t>0)
        assert t<=tick
    return visited.to_bytes(2,"little")+bytes(v for r in counts for v in r)+bytes(last)

def encode_r(visited,events,tick):
    assert 0<=visited<(1<<ARMS) and len(events)==min(tick,WINDOW)
    bits=0
    for i,(a,b) in enumerate(events):
        assert type(a) is int and 0<=a<ARMS and type(b) is int and b in (0,1)
        assert (visited>>a)&1
        bits|=(a | (b<<4))<<(5*i)
    return visited.to_bytes(2,"little")+bits.to_bytes(30,"little")

def decode(arm,state,tick):
    """Only bounded ephemeral arrays derived from actual private bytes."""
    assert type(state) is bytes and len(state)==SIZES[arm] and 0<=tick<=LIMIT
    visited=visited_mask(state)
    counts=[[0,0] for _ in range(ARMS)]
    last=[0]*ARMS
    events=[]
    if arm=="B":
        counts=[list(state[2+2*i:4+2*i]) for i in range(ARMS)]
        last=list(state[22:32])
        assert encode_b(visited,counts,last,tick)==state
    elif arm=="R":
        bits=int.from_bytes(state[2:],"little")
        n=min(tick,WINDOW)
        assert bits>>(5*n)==0
        for j in range(n):
            e=(bits>>(5*j))&31
            a,b=e&15,e>>4
            assert a<ARMS
            events.append((a,b))
            counts[a][0 if b else 1]+=1
            last[a]=tick-n+j+1
        assert encode_r(visited,events,tick)==state
    else:assert arm=="C"
    return visited,counts,last,events

def initial(arm):
    return bytes(SIZES[arm])

def choose(arm,p,state):
    """Pure selected-arm policy; actor sees only current own packet and bytes."""
    assert type(p) is Packet and 0<=p.tick<LIMIT
    visited,counts,last,_=decode(arm,state,p.tick)
    if p.tick==0:
        assert p.last_arm is None and p.obs==0 and float.fromhex(p.reward_hex)==0 and visited==0
    else:
        assert p.last_arm is not None and 0<=p.last_arm<ARMS and p.obs in (0,1)
        assert float.fromhex(p.reward_hex)==(1/LIMIT if p.obs else -1/LIMIT)
        assert (visited>>p.last_arm)&1
    if arm in ("B","R"):
        unobserved=[i for i,(s,f) in enumerate(counts) if s+f==0]
        if unobserved:
            action=unobserved[0]
        else:
            action=max(range(ARMS),key=lambda i:(
                counts[i][0]/sum(counts[i])+math.sqrt(2*math.log(p.tick)/sum(counts[i])),-i))
        s,f=counts[action]
        source=last[action]
    else:
        unseen=[i for i in range(ARMS) if not ((visited>>i)&1)]
        if unseen:action=unseen[0]
        else:action=p.last_arm if p.obs else (p.last_arm+1)%ARMS
        # Reset is INIT, never a failed sample. C retains only actual current sample.
        if p.tick and action==p.last_arm:
            s,f=p.obs,1-p.obs
            source=p.tick
        else:
            s=f=0
            source=0
    return action,1+s,1+f,source

def update(arm,old,p):
    """Exact one new selected native bit, no hidden vector or prior audit log."""
    assert type(p) is Packet and 1<=p.tick<=LIMIT and 0<=p.last_arm<ARMS and p.obs in (0,1)
    assert float.fromhex(p.reward_hex)==(1/LIMIT if p.obs else -1/LIMIT)
    visited,counts,last,events=decode(arm,old,p.tick-1)
    visited|=1<<p.last_arm
    if arm=="B":
        counts[p.last_arm][0 if p.obs else 1]+=1
        last[p.last_arm]=p.tick
        return encode_b(visited,counts,last,p.tick)
    if arm=="R":
        events.append((p.last_arm,p.obs))
        return encode_r(visited,events[-WINDOW:],p.tick)
    assert arm=="C"
    return visited.to_bytes(2,"little")

def vector_bytes(info):
    # Trusted evaluator only. Input exact native float32 probabilities,
    # no casting, no random replay or actor access.
    assert type(info) is dict and set(info)=={"bandits"}
    a=info["bandits"]
    assert a.dtype.str=="<f4" and a.shape==(ARMS,) and a.flags.c_contiguous
    raw=a.tobytes(order="C")
    assert len(raw)==40
    assert all(math.isfinite(v) and 0<=v<1 for v in struct.unpack("<10f",raw))
    return raw

class Trial:
    """Evaluator owns native environment, hidden vector and metrics only."""
    def __init__(self,case,seed,arm,Env):
        self.case,self.seed,self.arm=case,seed,arm
        self.env=Env()
        reserve(1024)
        obs,info=self.env.reset(seed=seed)
        assert type(obs) is int and obs==0 and self.env.num_steps==0
        assert self.env.num_bandits==ARMS and self.env.max_episode_length==LIMIT
        self.hidden=vector_bytes(info)
        self.state=initial(arm)
        self.p=Packet(0,None,obs,float(0).hex())
        self.steps=0
        self.term=self.trunc=False
        self.success=self.failure=0
        self.action_counts=[0]*ARMS
        self.prior_choices=self.new_arm_choices=self.reexplore=0
        self.brier_sum=0.
        # Fixed bins [0,.2),[.2,.4),... incl endpoint1; evaluator only.
        self.reliability=[[0,0,0.,0.] for _ in range(5)]
        # Exact known-support histogram is raw; compact fixed descriptive groups.
        self.support_counts=[0]*5
        bounded(["M",case,seed,arm,self.hidden.hex(),list(self.p),own_sha(self.p),
                 len(self.state),self.state.hex(),h(self.state)],1024)

    def step(self):
        assert not self.term and not self.trunc and self.steps==self.p.tick<LIMIT
        action,alpha,beta,last=choose(self.arm,self.p,self.state)
        n=alpha+beta-2
        assert (n==0)==(last==0) and 0<=last<=self.p.tick and n>=0
        pre=["P",self.case,self.steps,own_sha(self.p),len(self.state),h(self.state),action,alpha,beta,last]
        assert size(pre)<=PRE_LIMIT
        reserve(PRE_LIMIT+RETURN_LIMIT)
        emit(pre,PRE_LIMIT)
        self.steps+=1
        obs,reward,term,trunc,info=self.env.step(action)
        hidden=None
        try:
            hidden=vector_bytes(info)
            assert hidden==self.hidden
            assert type(obs) is int and obs in (0,1)
            reward=float(reward)
            assert reward==(1/LIMIT if obs else -1/LIMIT)
            assert type(term) is bool and type(trunc) is bool and not term and trunc==(self.steps==LIMIT)
            assert self.env.num_steps==self.steps
            packet=Packet(self.steps,action,obs,reward.hex())
            state=update(self.arm,self.state,packet)
            row=["R",self.case,self.steps,obs,reward.hex(),term,trunc,len(state),state.hex()]
            assert size(row)<=RETURN_LIMIT
        except (AssertionError,TypeError,ValueError,IndexError) as e:
            emit(["INVALID_ACTUAL",self.case,self.steps,str(obs),str(reward),str(term),str(trunc),
                  None if hidden is None else hidden.hex(),type(e).__name__,str(e)[:160]],2048)
            stop("NATIVE_OR_ACTOR_RETURN_ADMISSION",self.case,self.steps)
        mean=alpha/(alpha+beta)
        brier=(mean-obs)**2
        self.brier_sum+=brier
        bin_index=min(4,int(mean*5))
        group=self.reliability[bin_index]
        group[0]+=1
        group[1]+=obs
        group[2]+=mean
        group[3]+=brier
        support_group=0 if n==0 else 1 if n==1 else 2 if n<=4 else 3 if n<=15 else 4
        self.support_counts[support_group]+=1
        unseen=self.action_counts[action]==0
        self.new_arm_choices+=int(unseen)
        self.prior_choices+=int(n==0)
        self.reexplore+=int(n==0 and not unseen)
        self.action_counts[action]+=1
        self.success+=obs
        self.failure+=1-obs
        self.p,self.state=packet,state
        self.term,self.trunc=term,trunc
        emit(row,RETURN_LIMIT)

    def summary(self):
        assert self.steps==self.success+self.failure==sum(self.action_counts)
        return dict(case=self.case,seed=self.seed,arm=self.arm,actual_actions=self.steps,
                    successes=self.success,failures=self.failure,reward_numerator_200=self.success-self.failure,
                    brier_sum_hex=self.brier_sum.hex(),mean_brier_hex=(self.brier_sum/self.steps).hex(),
                    reliability=[[n,success,mean.hex(),brier.hex()] for n,success,mean,brier in self.reliability],
                    support_counts=self.support_counts,prior_choices=self.prior_choices,
                    actual_first_visits=self.new_arm_choices,prior_reexploration=self.reexplore,
                    actual_action_counts=self.action_counts,recency_evictions=max(0,self.steps-WINDOW) if self.arm=="R" else 0,
                    terminated=self.term,truncated=self.trunc,final_state_sha256=h(self.state))

def run():
    from popgym.envs.multiarmed_bandit import MultiarmedBanditEasy
    bounded(["LAW","E75","current packet [source_tick,last_arm_or_null,obs,reward_hex]; SHA256 canonical packet",
             "state: visited 2 little bytes; B interleaved ten success/failure uint8 pairs+ten last actual tick bytes",
             "R 30 little bytes, oldest to newest 5bit index4/bit1, count=min(t,48), unused high bits zero",
             "C visited only; reset obs0 INIT, no update",
             "P: case,source_tick,own_sha,state_len,state_sha,chosen_arm,alpha,beta,last_source_tick_or0",
             "R: case,return_tick,actual_bit,reward_hex,terminated,truncated,post_state_len,post_state_hex",
             "M: case,seed,arm,actual hidden f32 bytes hex evaluator-only,own packet,own_sha,state_len,state_hex,state_sha",
             "forecast mean=alpha/(alpha+beta); variance=alpha*beta/((alpha+beta)^2*(alpha+beta+1)); n=alpha+beta-2",
             "reliability bins floor(mean*5) capped4: n,actual successes,sum mean hex,sum Brier hex",
             "support n groups [0,1,2..4,5..15,16+]; no hidden oracle counterfactual"])
    trials=[Trial(i,seed,arm,MultiarmedBanditEasy) for i,(seed,arm) in enumerate(
        ((0,"B"),(0,"R"),(0,"C"),(1,"B"),(1,"R"),(1,"C")))]
    assert len({id(t.env) for t in trials})==6
    equal=[a.hidden==b.hidden==c.hidden for a,b,c in (trials[:3],trials[3:])]
    bounded(["HIDDEN_GATE",equal])
    if not all(equal):stop("ACTUAL_PAIRED_NATIVE_VECTOR_MISMATCH")
    for t in trials:
        while not t.term and not t.trunc:t.step()
    summaries=[t.summary() for t in trials]
    comparisons=[]
    for b,r,c in (summaries[:3],summaries[3:]):
        comparisons.append(dict(seed=b["seed"],B_minus_C=b["reward_numerator_200"]-c["reward_numerator_200"],
                                B_minus_R=b["reward_numerator_200"]-r["reward_numerator_200"]))
    practical=all(x["B_minus_C"]>=0 for x in comparisons) and any(x["B_minus_C"]>0 for x in comparisons)
    bounded(dict(kind="summary",result="E75_BOUNDED_BELIEF_COMPLETE_PENDING_EXTERNAL_AUDIT",
                 actual_steps=sum(t.steps for t in trials),practical_bounded_candidate=practical,
                 comparisons=comparisons,arms=summaries,
                 same_information_baseline="EXACT COUNT/UCB1 ANALYTIC; independent raw reconstruction required"))
