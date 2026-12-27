"""E41 source-derived evaluator, actual T -> reward -> commit -> O only."""
from collections import Counter
from hashlib import sha256
import json
import math
from pathlib import Path
import random
import sys
import time

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
GUARD="research/i1_cloud_integration_review/run_passive_check.py"
GUARD_SHA="6a8d8a6bf6a42c7deb9d69deaea82438409aac2152654c51bcdf6b15374c82e1"
CAP=131072
META=16384
SEEDS=tuple(range(41001,41009))
ARMS=("N","L","V")
now=time.perf_counter_ns
COUNT_FIELDS=("moves","checks","local_checks","remote_checks","sample_good","sample_bad","sample_empty","exit","remote_followups","changed_move_sample")


def verify():
    seen={}
    for line in (HERE/"SOURCE_SHA256").read_text(encoding="ascii").splitlines():
        h,name=line.split("  ")
        assert len(h)==64 and all(ch in "0123456789abcdef" for ch in h)
        assert not Path(name).is_absolute() and ".." not in Path(name).parts and name not in seen
        assert sha256((ROOT/name).read_bytes()).hexdigest()==h
        seen[name]=h
    assert seen[GUARD]==GUARD_SHA
    assert not any(n.split(".")[0] in ("pomdp_py","numpy","scipy","pygame","torch","pybullet","cloudpickle") for n in sys.modules)


def wire(v):
    if type(v) is float:
        assert math.isfinite(v)
        return v.hex()
    if isinstance(v,(list,tuple)):
        return [wire(x) for x in v]
    if isinstance(v,dict):
        return {k:wire(x) for k,x in v.items()}
    return v


def fld(v):
    return "-" if v is None else v.hex() if type(v) is float else str(v)


class Trace:
    __slots__=("used","meta")
    def __init__(self):
        self.used=self.meta=0
    def line(self,line,limit,meta=False):
        size=len(line.encode("ascii"))+1
        assert size<=limit and self.used+size<=CAP-256
        if meta:
            assert self.meta+size<=META
            self.meta+=size
        print(line,flush=True)
        self.used+=size
    def json(self,kind,**fields):
        line=json.dumps(wire(dict(kind=kind,**fields)),sort_keys=True,separators=(",",":"),allow_nan=False)
        limit={"schema":1536,"root":128,"episode":96,"episode_end":320,"summary":3072,"incomplete":512}[kind]
        self.line(line,limit,True)
    def pre(self,p):
        x,y=p.source
        fields=("P",x,y,12-p.h,p.h,*p.beliefs,p.action,p.value,p.local_action,p.local_value,
                p.prior_next_local_action,p.prior_next_local_value)
        self.line(" ".join(map(fld,fields)),260)
    def ret(self,fresh,bits,posterior,draw):
        pos,obs,reward,terminal=fresh
        fields=("R",*pos,obs,reward,int(terminal),bits,
                *(posterior if posterior is not None else (None,None)),draw)
        self.line(" ".join(map(fld,fields)),130)


class SensorStream:
    """A thin facade, forwarding each actual source uniform exactly once."""
    __slots__=("rng","count","draw")
    def __init__(self,seed):
        self.rng=random.Random(seed)
        self.count=0
        self.draw=None
    def uniform(self,a,b):
        assert (a,b)==(0,1) and self.draw is None
        value=self.rng.uniform(a,b)
        self.count+=1
        self.draw=value
        return value


def truth_bits(state):
    assert type(state.rocktypes) is tuple and len(state.rocktypes)==2
    assert all(q in ("good","bad") for q in state.rocktypes)
    return "".join("G" if q=="good" else "B" for q in state.rocktypes)


def check_source(policy,rocks,old,new,u,reward,obs,draw):
    """Evaluator-only source audit of actual selected state and uniform, no replay."""
    old_bits,new_bits=truth_bits(old),truth_bits(new)
    assert type(old.position) is tuple and type(new.position) is tuple
    assert old.terminal is False and type(new.terminal) is bool
    assert u in policy.legal(old.position)
    if u<4:
        assert new.position==policy.move(old.position,u) and new.terminal==(new.position[0]==4)
        assert new_bits==old_bits and reward==(10 if new.terminal else 0) and obs=="-" and draw is None
    elif u==policy.SAMPLE:
        i=policy.location(rocks,old.position)
        assert new.position==old.position and not new.terminal and obs=="-" and draw is None
        if i is None:
            assert new_bits==old_bits and reward==0
        else:
            assert reward==(10 if old_bits[i]=="G" else -10)
            assert new_bits=="".join("B" if j==i else b for j,b in enumerate(old_bits))
    else:
        i=u-5
        assert new.position==old.position and not new.terminal and new_bits==old_bits and reward==0
        assert type(draw) is float and 0<=draw<=1
        q=policy.accuracy(old.position,rocks[i])
        expect=old_bits[i] if q>draw else ("B" if old_bits[i]=="G" else "G")
        assert obs==expect


def run_episode(ns,policy,trace,seed,arm,initial,rock_map,rocks,budget,c):
    state=ns["State"](initial.position,initial.rocktypes,False)
    # The selected source in_exit_area method retains original x==n behavior.
    owner=ns["RockSampleProblem"]()
    owner._n=4
    transition=ns["RSTransitionModel"](4,dict(rock_map),owner.in_exit_area)
    reward_model=ns["RSRewardModel"](dict(rock_map),owner.in_exit_area)
    observation=ns["RSObservationModel"](dict(rock_map))
    sensor=SensorStream(seed+100000)
    ns["random"]=sensor
    actions=(ns["MoveEast"],ns["MoveSouth"],ns["MoveNorth"],ns["MoveWest"],ns["SampleAction"](),
             ns["CheckAction"](0),ns["CheckAction"](1))
    actor=policy.Actor(arm,rocks,state.position,budget)
    trace.json("episode",seed=seed,arm=arm)
    c["episodes_started"]+=1
    start=now()
    misses_before=budget.misses
    counts=Counter()
    rewards=[]
    discounted=[]
    gamma=1.
    prior_remote=None
    for i in range(policy.H):
        p=actor.select(state.position)
        assert p.beliefs==actor.beliefs and p.h==policy.H-i
        trace.pre(p)
        c["P"]+=1
        u=p.action
        if prior_remote is not None:
            old_u=prior_remote
            counts["remote_followups"]+=1
            counts["changed_move_sample"]+=int(u<=policy.SAMPLE and u==p.local_action and u!=old_u)
        prior_remote=None
        old=state
        sensor.draw=None
        calls_before=sensor.count
        c["T_entered"]+=1
        new=transition.sample(old,actions[u])
        c["T_returned"]+=1
        c["reward_entered"]+=1
        reward=reward_model.sample(old,actions[u],new)
        c["reward_returned"]+=1
        state=new
        c["commits"]+=1
        c["O_entered"]+=1
        out=observation.sample(state,actions[u])
        c["O_returned"]+=1
        assert out.quality in ("good","bad",None)
        obs={"good":"G","bad":"B",None:"-"}[out.quality]
        fresh=(state.position,obs,reward,state.terminal)
        # Form public posterior only; preserve actual return if validation fails.
        posterior=None
        try:
            posterior=policy.receive(rocks,p.beliefs,p.source,u,fresh)
        finally:
            trace.ret(fresh,truth_bits(state),posterior,sensor.draw)
            c["R"]+=1
        check_source(policy,rocks,old,state,u,reward,obs,sensor.draw)
        assert sensor.count-calls_before==int(u>=5)
        got=actor.consume(p,fresh)
        assert got==posterior
        bits=truth_bits(state)
        assert all(not ((v==0 and b=="G") or (v==1 and b=="B")) for v,b in zip(got,bits))
        c["consumed"]+=1
        if u<4:
            counts["moves"]+=1
        elif u==policy.SAMPLE:
            counts[{-10:"sample_bad",0:"sample_empty",10:"sample_good"}[reward]]+=1
        else:
            counts["checks"]+=1
            if old.position==rocks[u-5]:
                counts["local_checks"]+=1
            else:
                counts["remote_checks"]+=1
                assert arm=="V" and p.prior_next_local_action is not None and p.prior_next_local_value is not None
                prior_remote=p.prior_next_local_action
        counts["exit"]+=int(state.terminal)
        rewards.append(reward)
        discounted.append(gamma*reward)
        gamma*=policy.GAMMA
        if state.terminal:
            break
    steps=len(rewards)
    assert 1<=steps==actor.counts["proposals"]==actor.counts["receipts"]<=policy.H
    assert counts["checks"]==counts["remote_checks"]+counts["local_checks"]==sensor.count
    assert steps==counts["moves"]+counts["checks"]+counts["sample_good"]+counts["sample_bad"]+counts["sample_empty"]
    assert counts["exit"]==int(state.terminal) and (state.terminal or steps==policy.H)
    out=dict(seed=seed,arm=arm,steps=steps,stop="EXIT" if state.terminal else "BUDGET_STOP",
             exit=state.terminal,raw_return=sum(rewards),discounted_return=math.fsum(discounted),counts=counts,
             final_pos=state.position,final_beliefs=actor.beliefs,final_truth=truth_bits(state),
             sensor_draws=sensor.count,cache_misses=budget.misses-misses_before,wall_ns=now()-start)
    receipt={k:v for k,v in out.items() if k not in ("counts","final_pos","final_beliefs","final_truth","sensor_draws")}
    trace.json("episode_end",**receipt,counts=[counts[k] for k in COUNT_FIELDS])
    c["episodes_finished"]+=1
    return out


def run():
    trace=Trace()
    c=Counter()
    start=now()
    phase="source_verification"
    key=None
    budget=None
    try:
        verify()
        import source_bridge
        import policy
        ns,projection_sha=source_bridge.load()
        budget=policy.Budget()
        trace.json("schema",source_sha=source_bridge.SOURCE_SHA,license_sha=source_bridge.LICENSE_SHA,
                   selected_ast_sha=projection_sha,source_adapter="EXACT_SELECTED_DEFINITIONS_INERT_BASES_NOT_POMDP_PY_API",
                   seeds=SEEDS,arms=ARMS,n=4,k=2,horizon=policy.H,gamma=policy.GAMMA,tie=policy.TOL,
                   actions=("E","S","N","W","SAMPLE","CHECK0","CHECK1"),
                   P="x y t h p0 p1 action value L_action L_value prior_next_L_action prior_next_L_value",
                   R="x y obs reward terminal truthbits posterior0 posterior1 uniform",
                   null="-",truth_and_uniform="EVALUATOR_ONLY",cache_miss_cap=policy.MISS_CAP,
                   count_fields=COUNT_FIELDS,sensor_seed="root_seed+100000")
        phase="actual"
        rows=[]
        aggregate={arm:Counter() for arm in ARMS}
        changed_roots=0
        deltas=[]
        for seed in SEEDS:
            key=(seed,"generate")
            ns["random"]=random.Random(seed)
            initial,rock_map=ns["RockSampleProblem"].generate_instance(4,2)
            c["roots_generated"]+=1
            assert type(initial.position) is tuple and initial.position[0]==0 and 0<=initial.position[1]<=3
            assert initial.terminal is False and len(rock_map)==2 and set(rock_map.values())=={0,1}
            rocks=tuple(next(p for p,i in rock_map.items() if i==j) for j in range(2))
            assert all(0<=x<=3 and 0<=y<=3 for x,y in rocks) and initial.position not in rocks
            trace.json("root",seed=seed,initial=initial.position,rocks=rocks,initial_truth=truth_bits(initial))
            pair=[]
            for arm in ARMS:
                key=(seed,arm)
                out=run_episode(ns,policy,trace,seed,arm,initial,rock_map,rocks,budget,c)
                pair.append(out)
                aggregate[arm]["exits"]+=int(out["exit"])
                aggregate[arm]["discounted_return"]+=out["discounted_return"]
                aggregate[arm]["raw_return"]+=out["raw_return"]
                aggregate[arm].update(out["counts"])
            N,L,V=pair
            delta=V["discounted_return"]-L["discounted_return"]
            deltas.append(delta)
            changed_roots+=int(V["counts"]["changed_move_sample"]>0)
            rows.append([seed,[a["discounted_return"] for a in pair],[a["raw_return"] for a in pair],
                         [a["exit"] for a in pair],[a["steps"] for a in pair],
                         V["counts"]["remote_checks"],V["counts"]["changed_move_sample"],delta])
        assert c["roots_generated"]==8 and c["episodes_started"]==c["episodes_finished"]==24
        assert c["P"]==c["T_entered"]==c["T_returned"]==c["reward_entered"]==c["reward_returned"]==c["commits"]==c["O_entered"]==c["O_returned"]==c["R"]==c["consumed"]<=288
        assert budget.misses<=policy.MISS_CAP
        mean_delta=math.fsum(deltas)/8
        minimum_delta=min(deltas)
        gate=(changed_roots>=2 and mean_delta>.5 and minimum_delta>=-2 and
              aggregate["V"]["exits"]>=max(aggregate["L"]["exits"],aggregate["N"]["exits"]) and
              aggregate["V"]["discounted_return"]>=aggregate["N"]["discounted_return"])
        trace.json("summary",result="E41_ACTIVE_CONTEXT_SENSING_COMPLETE_PENDING_EXTERNAL_AUDIT",counts=c,
                   roots=rows,root_fields=("seed","discounted","raw","exits","steps","V_remote","V_changed","V_minus_L"),aggregate={arm:[aggregate[arm][k] for k in ("exits","discounted_return","raw_return",*COUNT_FIELDS)] for arm in ARMS},
                   aggregate_fields=("exits","discounted_return","raw_return",*COUNT_FIELDS),changed_roots=changed_roots,mean_V_minus_L=mean_delta,min_V_minus_L=minimum_delta,
                   cache_misses=budget.misses,contexts=budget.contexts,decision_gate="NARROW_REMOTE_SENSING_REFERENCE" if gate else "NO_ADOPTION",
                   independent_roots=8,unchosen_source_calls="NOT_RUN",external_score_audit="PENDING",
                   meta_bytes_before_summary=trace.meta,raw_bytes_before_summary=trace.used,wall_ns=now()-start)
    except BaseException as error:
        try:
            trace.json("incomplete",phase=phase,episode=key,counts=c,error_type=type(error).__name__,
                       cache_misses=None if budget is None else budget.misses,
                       unmatched_P_unknown=c["P"]-c["R"],next="UNKNOWN")
        except Exception:
            pass
        raise
