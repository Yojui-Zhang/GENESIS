"""E74 actual ConcentrationHard private indexed memory; bounded research only."""
from hashlib import sha256
from typing import NamedTuple
import json

N=52
UNKNOWN=13
NONE=255
LIMIT=104
FULL=(1<<N)-1
CAP=448976
FINAL=8192
SIZES={"F":94,"R":94,"C":16}
PRE_LIMIT=256
RETURN_LIMIT=384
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

def nibble_pack(values):
    assert len(values)==N and all(type(v) is int and 0<=v<=UNKNOWN for v in values)
    return bytes(values[i]|(values[i+1]<<4) for i in range(0,N,2))

def nibble_unpack(data):
    assert type(data) is bytes and len(data)==26
    v=tuple(n for b in data for n in (b&15,b>>4))
    assert all(n<=UNKNOWN for n in v)
    return v

def native_obs(a):
    assert a.dtype.str=="<i8" and a.shape==(N,) and a.flags.c_contiguous
    values=tuple(int(v) for v in a)
    packed=nibble_pack(values)
    assert nibble_unpack(packed)==values
    return packed

class Packet(NamedTuple):
    tick:int
    obs:bytes
    reward_hex:str
    last_action:int | None

def packet_sha(p):
    return h(canon([p.tick,p.obs.hex(),p.reward_hex,p.last_action]))

def encode(arm,matched,visited,pending,cursor,records):
    assert 0<=matched<=FULL and 0<=visited<=FULL and matched&~visited==0
    assert pending==NONE or 0<=pending<N and not (matched>>pending)&1 and (visited>>pending)&1
    assert 0<=cursor<N
    assert all(0<=i<N and 0<=r<UNKNOWN and 1<=t<=LIMIT and not ((matched>>i)&1)
               and ((visited>>i)&1) for i,(r,t) in records.items())
    common=matched.to_bytes(7,"little")+visited.to_bytes(7,"little")+bytes((pending,cursor))
    if arm=="F":
        ranks=[UNKNOWN]*N
        ticks=[0]*N
        for i,(r,t) in records.items():
            ranks[i]=r
            ticks[i]=t
        payload=nibble_pack(ranks)+bytes(ticks)
    elif arm=="R":
        assert len(records)<=36
        packed=0
        for j,(i,(r,t)) in enumerate(sorted(records.items())):
            packed|=(i | (r<<6) | (t<<10))<<(17*j)
        payload=packed.to_bytes(77,"little")+bytes((len(records),))
    else:
        assert arm=="C" and not records
        payload=b""
    result=common+payload
    assert len(result)==SIZES[arm]
    return result

def decode(arm,state):
    assert type(state) is bytes and len(state)==SIZES[arm]
    matched=int.from_bytes(state[:7],"little")
    visited=int.from_bytes(state[7:14],"little")
    pending,cursor=state[14:16]
    records={}
    if arm=="F":
        ranks=nibble_unpack(state[16:42])
        for i,(r,t) in enumerate(zip(ranks,state[42:],strict=True)):
            if r==UNKNOWN:assert t==0
            else:
                assert t>0
                records[i]=(r,t)
    elif arm=="R":
        packed=int.from_bytes(state[16:93],"little")
        count=state[93]
        assert count<=36 and packed>>(17*count)==0
        previous=-1
        for j in range(count):
            value=(packed>>(17*j))&((1<<17)-1)
            i=value&63
            r=(value>>6)&15
            t=value>>10
            assert i>previous
            previous=i
            records[i]=(r,t)
    else:assert arm=="C"
    assert encode(arm,matched,visited,pending,cursor,records)==state
    return matched,visited,pending,cursor,records

def initial(arm):
    return encode(arm,0,0,NONE,0,{})

def evidence(arm,p,state):
    """Temporary bounded decoder; no prior packet log or evaluator access."""
    matched,visited,pending,cursor,records=decode(arm,state)
    obs=nibble_unpack(p.obs)
    known={}
    for i,r in enumerate(obs):
        if (matched>>i)&1:assert r<UNKNOWN
        if r<UNKNOWN:
            known[i]=(r,"V",p.tick)
    for i,(r,t) in records.items():
        assert t<=p.tick
        if i in known:assert known[i][0]==r
        else:known[i]=(r,"P",t)
    counts=[sum(r==j for r,k,t in known.values()) for j in range(UNKNOWN)]
    assert all(n<=4 for n in counts)
    unknown=[i for i in range(N) if i not in known]
    remaining=[j for j,n in enumerate(counts) if n<4]
    assert sum(4-n for n in counts)==len(unknown)
    # Only when every still unknown card must have the single remaining rank.
    if unknown and len(remaining)==1:
        for i in unknown:known[i]=(remaining[0],"E",p.tick)
    return matched,visited,pending,cursor,known

def choose(arm,p,state):
    """Pure actor: same deterministic rule for all three private byte budgets."""
    assert type(p) is Packet and 0<=p.tick<LIMIT
    matched,visited,pending,cursor,known=evidence(arm,p,state)
    order=tuple((cursor+j)%N for j in range(N))
    legal=[i for i in order if not (matched>>i)&1 and i!=pending]
    assert legal
    def fallback():
        return next((i for i in legal if not ((visited>>i)&1)),
                    next((i for i in legal if i not in known),legal[0]))
    if pending==NONE:
        chosen=next((i for i in legal if i in known and any(j!=i and j in known and
                    known[j][0]==known[i][0] for j in legal)),None)
        if chosen is None:chosen=fallback()
        return chosen,"NA",None
    assert pending in known and nibble_unpack(p.obs)[pending]<UNKNOWN
    chosen=next((i for i in legal if i in known and known[i][0]==known[pending][0]),None)
    if chosen is None:chosen=fallback()
    a=known[pending]
    b=known.get(chosen)
    forecast="UNKNOWN" if b is None else "MATCH" if a[0]==b[0] else "NO_MATCH"
    # Source descriptor includes index, evidence type, actual source tick/rank.
    support=((pending,a[1],a[2],a[0]),None if b is None else (chosen,b[1],b[2],b[0]))
    return chosen,forecast,support

def update(arm,state,p):
    """Only actual chosen index observed on returned receipt updates memory."""
    matched,visited,pending,cursor,records=decode(arm,state)
    i=p.last_action
    assert type(i) is int and 0<=i<N and not ((matched>>i)&1) and i!=pending
    assert 1<=p.tick<=LIMIT
    r=nibble_unpack(p.obs)[i]
    assert r<UNKNOWN
    reward=float.fromhex(p.reward_hex)
    visited|=1<<i
    cursor=(i+1)%N
    if arm!="C":
        # Chosen rank only, never refresh other transient/permanent visible cards.
        records[i]=(r,p.tick)
    if pending==NONE:
        assert reward==0
        pending=i
    else:
        assert reward in (1/26,-2/104)
        if reward==1/26:
            matched|=(1<<pending)|(1<<i)
            records.pop(pending,None)
            records.pop(i,None)
        pending=NONE
    if arm=="R" and len(records)>36:
        victim=min(records,key=lambda j:(records[j][1],j))
        del records[victim]
    return encode(arm,matched,visited,pending,cursor,records)

class Trial:
    """Trusted evaluator only; hidden deck never supplied to actor functions."""
    def __init__(self,case,seed,arm,Env):
        self.case,self.seed,self.arm=case,seed,arm
        self.env=Env()
        reserve(1024)
        obs,info=self.env.reset(seed=seed)
        packed=native_obs(obs)
        assert not info and nibble_unpack(packed)==(UNKNOWN,)*N
        assert self.env.episode_length==LIMIT and self.env.facedown_card==UNKNOWN
        assert self.env.success_reward_scale==1/26 and self.env.failure_reward_scale==-1/104
        hidden=self.env.state
        self.deck=nibble_unpack(native_obs(hidden))
        assert all(self.deck.count(r)==4 for r in range(UNKNOWN))
        self.state=initial(arm)
        self.p=Packet(0,packed,float(0).hex(),None)
        self.steps=0
        self.matched=0
        self.pending=NONE
        self.term=self.trunc=False
        self.pairs_good=self.pairs_bad=0
        self.forecasts_correct=self.forecasts_wrong=self.forecasts_unknown=0
        self.unknown_success=0
        self.prior_success=0
        self.prior_ages=[]
        self.reward_sum=0.
        bounded(["M",case,seed,arm,nibble_pack(self.deck).hex(),packed.hex(),packet_sha(self.p),
                 len(self.state),self.state.hex(),h(self.state)],1024)

    def step(self):
        assert not self.term and not self.trunc and self.steps==self.p.tick<LIMIT
        action,forecast,support=choose(self.arm,self.p,self.state)
        # Pre-decision actual actor state and own packet, not evaluator deck.
        pre=["P",self.case,self.steps,packet_sha(self.p),len(self.state),h(self.state),action,forecast,support]
        assert size(pre)<=PRE_LIMIT
        reserve(PRE_LIMIT+RETURN_LIMIT)
        emit(pre,PRE_LIMIT)
        assert not ((self.matched>>action)&1) and action!=self.pending
        self.steps+=1
        obs,reward,term,trunc,info=self.env.step(action)
        packed=None
        try:
            packed=native_obs(obs)
            reward=float(reward)
            assert type(term) is bool and type(trunc) is bool and info=={}
            assert self.env.curr_step==self.steps
            # Independent evaluator predicts exact actual native pre-clear
            # returned observation from old permanent matches plus actual flips.
            visible=self.matched | (1<<action)
            if self.pending!=NONE:visible|=1<<self.pending
            expected=tuple(self.deck[i] if (visible>>i)&1 else UNKNOWN for i in range(N))
            assert nibble_unpack(packed)==expected
            matched,pending=self.matched,self.pending
            if pending==NONE:
                assert reward==0 and forecast=="NA"
                pending=action
            else:
                success=self.deck[pending]==self.deck[action]
                assert reward==(1/26 if success else -2/104)
                if success:
                    matched|=(1<<pending)|(1<<action)
                pending=NONE
            assert term==(matched==FULL) and trunc==(self.steps==LIMIT)
            packet=Packet(self.steps,packed,reward.hex(),action)
            state=update(self.arm,self.state,packet)
            actor_matched,_,actor_pending,_,_=decode(self.arm,state)
            assert actor_matched==matched and actor_pending==pending
            row=["R",self.case,self.steps,packed.hex(),reward.hex(),term,trunc,len(state),state.hex()]
            assert size(row)<=RETURN_LIMIT
        except (AssertionError,ValueError,TypeError,IndexError) as e:
            if packed is None and hasattr(obs,"tobytes") and obs.nbytes<=416:
                raw=obs.tobytes().hex()
            else:raw=None if packed is None else packed.hex()
            emit(["INVALID_ACTUAL",self.case,self.steps,raw,str(reward),str(term),str(trunc),
                  type(e).__name__,str(e)[:160]],2048)
            stop("NATIVE_OR_ACTOR_RETURN_ADMISSION",self.case,self.steps)
        if self.pending!=NONE:
            if reward>0:self.pairs_good+=1
            else:self.pairs_bad+=1
            if forecast=="UNKNOWN":
                self.forecasts_unknown+=1
                self.unknown_success+=int(reward>0)
            elif (forecast=="MATCH")==bool(reward>0):
                self.forecasts_correct+=1
            else:self.forecasts_wrong+=1
            if reward>0 and support[1] is not None and support[1][1]=="P":
                prior_tick=support[1][2]
                assert nibble_unpack(self.p.obs)[action]==UNKNOWN and prior_tick<self.p.tick
                self.prior_success+=1
                self.prior_ages.append(self.p.tick-prior_tick)
        self.reward_sum+=reward
        self.matched,self.pending=matched,pending
        self.state,self.p=state,packet
        self.term,self.trunc=term,trunc
        emit(row,RETURN_LIMIT)

    def summary(self):
        return dict(case=self.case,seed=self.seed,arm=self.arm,actual_actions=self.steps,
                    matched=self.matched.bit_count(),success_pairs=self.pairs_good,failed_pairs=self.pairs_bad,
                    actual_reward_sum_hex=self.reward_sum.hex(),utility_numerator_104=4*self.pairs_good-2*self.pairs_bad,
                    forecast_correct=self.forecasts_correct,forecast_wrong=self.forecasts_wrong,
                    forecast_unknown=self.forecasts_unknown,unknown_actual_success=self.unknown_success,
                    actual_face_down_prior_success=self.prior_success,prior_source_age_steps=self.prior_ages,
                    terminated=self.term,truncated=self.trunc,final_state_sha256=h(self.state))

def run():
    from popgym.envs.concentration import ConcentrationHard
    bounded(["LAW","E74","nibble: even index low4/odd high4; native int64 exact 52 entries",
             "packet_sha: SHA256(canonical [source_tick,obshex,rewardhex,last_action])",
             "state_common: matched little7,visited little7,pending byte255 none,cursor byte",
             "F: 26 rank bytes then52 actual chosen source ticks, unknown=13/tick0",
             "R: 77 little packed bytes then count; entries sorted index; index6/rank4/tick7; evict min(tick,index)",
             "C: common16 only; temporary decoded evidence not persistent; no previous log",
             "P: case,source_tick,packet_sha,state_len,state_sha,action,forecast,support",
             "support: [index,V=current/P=prior/E=elimination,source_tick,rank] each selected pair card",
             "R: case,return_tick,actual_obs_hex,reward_f64_hex,terminated,truncated,state_len,post_state_hex",
             "M: case,seed,arm,evaluator_deck_ranks_hex,own_obs_hex,packet_sha,state_len,state_hex,state_sha"])
    trials=[Trial(i,seed,arm,ConcentrationHard) for i,(seed,arm) in enumerate(
        ( (0,"F"),(0,"R"),(0,"C"),(1,"F"),(1,"R"),(1,"C") ))]
    assert len({id(t.env) for t in trials})==6
    equal=[a.deck==b.deck==c.deck for a,b,c in (trials[:3],trials[3:])]
    bounded(["DECK_GATE",equal])
    if not all(equal):stop("ACTUAL_DECK_MISMATCH")
    for t in trials:
        while not t.term and not t.trunc:t.step()
    summaries=[t.summary() for t in trials]
    comparisons=[]
    for f,r,c in (summaries[:3],summaries[3:]):
        comparisons.append(dict(seed=f["seed"],F_minus_C=f["utility_numerator_104"]-c["utility_numerator_104"],
                                F_minus_R=f["utility_numerator_104"]-r["utility_numerator_104"]))
    prior=sum(t.prior_success for t in trials if t.arm=="F")
    practical=prior>0 and all(x["F_minus_C"]>=0 for x in comparisons) and any(x["F_minus_C"]>0 for x in comparisons)
    bounded(dict(kind="summary",result="E74_PRIVATE_MEMORY_COMPLETE_PENDING_EXTERNAL_AUDIT",
                 actual_steps=sum(t.steps for t in trials),actual_prior_success_F=prior,
                 practical_bounded_candidate=practical,comparisons=comparisons,arms=summaries,
                 equal_budget_shadow="NOT_EVALUATED_BY_ACTOR; reconstruct from actual F raw prefix independently",
                 full_map_equivalence="ANALYTIC SAME-INFO CONTROL; independent raw reconstruction required"))
