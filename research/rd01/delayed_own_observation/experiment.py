"""E43 actual native delayed own-observation evaluator, isolated one selected transition at a time."""
from base64 import b64encode
from collections import Counter
from hashlib import sha256
from importlib import metadata
import json
import math
import os
from pathlib import Path
import struct
import sys
import time
from zipfile import ZipFile

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
EXT=Path("/external")
WHEELS=(
    ("gymnasium-1.2.3-py3-none-any.whl","e6314bba8f549c7fdcc8677f7cd786b64908af6e79b57ddaa5ce1825bffb5373",952113,2081217,"gymnasium","1.2.3"),
    ("cloudpickle-3.1.2-py3-none-any.whl","9acb47f6afd73f60dc1df93bb801b472f05ff42fa6c84167d25cb206be1fbf4a",22228,68989,"cloudpickle","3.1.2"),
    ("Farama_Notifications-0.0.4-py3-none-any.whl","14de931035a41961f7c056361dc7f980762a143d05791ef5794a751a2caf05ae",2511,2651,"Farama-Notifications","0.0.4"),
)
NATIVE=(
    ("gymnasium/envs/classic_control/cartpole.py","b758e3286711a2c44b0817265412c9fab1dce8b1b385e2126bc710ceedd47378"),
    ("gymnasium/envs/classic_control/utils.py","5077e47a6ef0e49a9f65eced4032567be21a837270898f6066b08067d3aec962"),
    ("gymnasium/wrappers/stateful_observation.py","7fd46c116ea5aaf97b72ad6abf59258d58d570ea8861a9dd91d6e363eabc1b17"),
    ("gymnasium/wrappers/utils.py","d859d64e105b53b7dd6210ccca3db4e1504247ed914867ff8ab87bbcaad58c7d"),
    ("gymnasium/core.py","92226890db5bec675bce52b6b9ceba350baef86d86e6f279d02e96f1a39c2258"),
)
GUARD="research/i1_cloud_integration_review/run_passive_check.py"
ADMISSION="research/rd01/external_causal_source/source_admission.json"
now=time.perf_counter_ns
CAP=131072
META=8192
HORIZON=80
SEEDS=(43001,43002,43003)
ARMS=("F","S","L","P")


def no_forbidden_modules():
    assert not any(n.split(".")[0] in ("cloudpickle","pygame","torch","pybullet") for n in sys.modules)


def load_native():
    entries={}
    for line in (HERE/"SOURCE_SHA256").read_text(encoding="ascii").splitlines():
        h,name=line.split("  ")
        assert len(h)==64 and all(c in "0123456789abcdef" for c in h)
        assert not Path(name).is_absolute() and ".." not in Path(name).parts and name not in entries
        assert sha256((ROOT/name).read_bytes()).hexdigest()==h
        entries[name]=h
    assert entries[GUARD]=="6a8d8a6bf6a42c7deb9d69deaea82438409aac2152654c51bcdf6b15374c82e1"
    assert entries[ADMISSION]=="3c0dcc797336fc813c732a66afbe7867436dbd4689596a0348970ebd8550ecd8"
    assert sorted(p.name for p in EXT.iterdir())==sorted(w[0] for w in WHEELS)
    paths=[]
    for filename,h,size,expanded,dist,version in WHEELS:
        p=EXT/filename
        assert p.is_file() and not p.is_symlink() and p.stat().st_size==size
        assert os.statvfs(p).f_flag & os.ST_RDONLY
        with p.open("rb") as f:
            raw=f.read(size+1)
        assert len(raw)==size and sha256(raw).hexdigest()==h
        with ZipFile(p) as z:
            assert sum(x.file_size for x in z.infolist())==expanded
            if dist=="gymnasium":
                for name,d in NATIVE:
                    assert sha256(z.read(name)).hexdigest()==d
        paths.append(str(p))
    assert sum(w[2] for w in WHEELS)==976852<=1048576
    assert sum(w[3] for w in WHEELS)==2152857<=8*1048576
    sys.path[:0]=paths
    for _,_,_,_,dist,version in WHEELS:
        assert metadata.version(dist)==version
    import numpy as np
    import gymnasium
    from gymnasium.envs.classic_control.cartpole import CartPoleEnv
    from gymnasium.wrappers.stateful_observation import DelayObservation
    assert np.__version__=="2.3.5" and metadata.version("typing_extensions")=="4.16.0"
    assert gymnasium.__version__=="1.2.3" and gymnasium.__file__.startswith(paths[0]+"/")
    assert sys.modules[CartPoleEnv.__module__].__file__==paths[0]+"/"+NATIVE[0][0]
    assert sys.modules[DelayObservation.__module__].__file__==paths[0]+"/"+NATIVE[2][0]
    assert sys.modules["gymnasium.core"].__file__==paths[0]+"/"+NATIVE[4][0]
    no_forbidden_modules()
    return np,CartPoleEnv,DelayObservation


def wire(v):
    if type(v) is float:
        assert math.isfinite(v)
        return v.hex()
    if isinstance(v,(list,tuple)):
        return [wire(x) for x in v]
    if isinstance(v,dict):
        return {k:wire(x) for k,x in v.items()}
    return v


END_FIELDS=("seed","arm","steps","terminal","truncated","valid","stale_diff","linear_diff","mae","max","native_ns")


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
        limit={"schema":1024,"ep":64,"end":320,"summary":1280,"incomplete":256}[kind]
        self.line(line,limit,True)
    def pre(self,p,packed):
        source=255 if p.packet.source is None else p.packet.source
        line="P "+b64encode(struct.pack("<BBBB4d",p.packet.tick,source,p.action,packed,*p.forecast)).decode("ascii")
        assert len(line)+1==51
        self.line(line,51)
    def ret(self,tick,source,reward,terminal,truncated,true,own,reset=False):
        flag=int(terminal)|(int(truncated)<<1)
        line="R "+b64encode(struct.pack("<BBBB4d4f",tick,255 if source is None else source,reward,flag,*true,*own)).decode("ascii")
        assert len(line)+1==75
        self.line(line,75,reset)


def native_true(np,base):
    a=base.state
    assert type(a) is np.ndarray and a.shape==(4,) and a.dtype==np.dtype("float64")
    result=tuple(float(v) for v in a)
    assert all(math.isfinite(v) for v in result)
    return result


def delivered(np,obs):
    assert type(obs) is np.ndarray and obs.shape==(4,) and obs.dtype==np.dtype("float32")
    result=tuple(float(v) for v in obs)
    assert all(math.isfinite(v) for v in result)
    return result


def legal_packet(policy,tick,delay,own,truth,c):
    # Historical cast only on evaluator's independent copies, never wrapper queue.
    assert len(truth)==tick+1
    source=tick-delay if tick>=delay else None
    got=struct.pack("<4f",*own)
    if source is None:
        assert got==bytes(16)
        c["unavailable_checked"]+=1
        packet=policy.Packet(tick,None,None)
    else:
        assert got==struct.pack("<4f",*truth[source])
        c["source_matched"]+=1
        packet=policy.Packet(tick,source,own)
    assert policy.packet_ok(packet,delay)
    return packet


def run_episode(np,Native,Delay,policy,trace,seed,arm,c,paired):
    delay=0 if arm=="F" else 4
    base=Native(render_mode=None)
    assert type(base) is Native and base.render_mode is None and base._sutton_barto_reward is False
    assert (base.gravity,base.masscart,base.masspole,base.total_mass,base.length,base.polemass_length,
            base.force_mag,base.tau,base.kinematics_integrator)==(9.8,1.,.1,1.1,.5,.05,10.,.02,"euler")
    assert base.x_threshold==2.4 and base.theta_threshold_radians==12*2*math.pi/360
    env=Delay(base,delay=delay)
    assert type(env) is Delay and env.env is base and env.delay==delay
    obs,_=env.reset(seed=seed)
    c["resets"]+=1
    true=native_true(np,base)
    own=delivered(np,obs)
    init_bytes=struct.pack("<4d",*true)
    if seed in paired:
        assert paired[seed]==init_bytes
    else:
        paired[seed]=init_bytes
    assert all(-.05<=v<=.05 for v in true)
    truth=[true]
    accepted=[]
    trace.json("ep",seed=seed,arm=arm)
    c["episodes_started"]+=1
    trace.ret(0,0 if delay==0 else None,0,False,False,true,own,reset=True)
    c["reset_R"]+=1
    packet=legal_packet(policy,0,delay,own,truth,c)
    actor=policy.Actor(arm,packet)
    errors=[]
    stale_diff=linear_diff=0
    terminal=truncated=False
    native_ns=0
    for tick in range(HORIZON):
        assert packet.tick==tick and actor.current is packet
        proposal=actor.select(packet)
        assert proposal.history==tuple(accepted[-4:]) and proposal.packet is packet
        c["history_checked"]+=1
        if tick<4:
            assert proposal.action==policy.WARM[tick] and proposal.forecast==policy.ZERO
            assert proposal.stale_action is None and proposal.linear_action is None
            c["warmup_P"]+=1
        else:
            assert packet.source is not None and packet.own is not None
            # Only the evaluator compares predicted or measured/stale value to true current.
            errors.append(tuple(abs(v-tv) for v,tv in zip(proposal.forecast,truth[tick])))
            stale_diff+=int(proposal.stale_action is not None and proposal.action!=proposal.stale_action)
            linear_diff+=int(proposal.linear_action is not None and proposal.action!=proposal.linear_action)
        trace.pre(proposal,policy.packed(proposal))
        c["P"]+=1
        c["wrapper_entered"]+=1
        begin=now()
        obs,reward,terminal,truncated,info=env.step(proposal.action)
        native_ns+=now()-begin
        c["wrapper_returned"]+=1
        true=native_true(np,base)
        own=delivered(np,obs)
        # Never normalize an unrepresentable native result into a valid R.
        assert type(reward) is float and reward in (0.,1.) and type(terminal) is bool and type(truncated) is bool
        trace.ret(tick+1,policy.expected_source(tick+1,delay),int(reward),terminal,truncated,true,own)
        c["R"]+=1
        assert type(info) is dict
        assert reward==1.0 and not truncated
        x,_,theta,_=true
        assert terminal==(abs(x)>2.4 or abs(theta)>12*2*math.pi/360)
        c["native_reward_flags_checked"]+=1
        truth.append(true)
        new_packet=legal_packet(policy,tick+1,delay,own,truth,c)
        accepted.append((tick,proposal.action))
        actor.accept(proposal,new_packet)
        assert actor.history==tuple(accepted[-4:])
        c["accepted"]+=1
        packet=new_packet
        if terminal or truncated:
            break
    steps=len(accepted)
    assert 1<=steps==actor.proposals==actor.receipts<=HORIZON
    assert terminal or truncated or steps==HORIZON
    mae=tuple(math.fsum(e[i] for e in errors)/len(errors) for i in range(4)) if errors else None
    maxima=tuple(max(e[i] for e in errors) for i in range(4)) if errors else None
    out=dict(seed=seed,arm=arm,steps=steps,terminal=terminal,truncated=truncated,valid=len(errors),
             stale_diff=stale_diff,linear_diff=linear_diff,mae=mae,max=maxima,native_ns=native_ns)
    trace.json("end",v=tuple(out[k] for k in END_FIELDS))
    c["episodes_finished"]+=1
    return out


def alive(a):
    return a["steps"]==HORIZON and not a["terminal"] and not a["truncated"]


def compare(rows,arm,against,diffkey):
    deltas=[r[arm]["steps"]-r[against]["steps"] for r in rows]
    distinct=sum(r[arm][diffkey]>0 for r in rows)
    h_alive=sum(alive(r[arm]) for r in rows)
    ref_alive=sum(alive(r[against]) for r in rows)
    passes=distinct>=2 and sum(deltas)>=15 and min(deltas)>=-2 and h_alive>=ref_alive
    return [deltas,distinct,sum(deltas)/3,min(deltas),h_alive,ref_alive,passes]


def run():
    trace=Trace()
    c=Counter()
    start=now()
    phase="source_admission"
    key=None
    try:
        np,Native,Delay=load_native()
        import policy
        no_forbidden_modules()
        trace.json("schema",wheel_sha=WHEELS[0][1],seeds=SEEDS,arms=ARMS,horizon=HORIZON,warmup=policy.WARM,
                   P="<BBBB4d tick,source,action,bits,state",R="<BBBB4d4f tick,source,reward,flags,true,delivered",
                   source_unavailable=255,history="bits0..3 oldest first, min(t,4), unused0",
                   cmp="bit4 stale,bit5 linear,bit6 stale-valid,bit7 linear-valid",
                   flags="bit0 terminated,bit1 truncated",forecast="warmup zero sentinel; F current, S historical, L/P predicted",
                   end_fields=END_FIELDS,metadata_includes_reset_R=True)
        phase="native"
        paired={}
        rows=[]
        for seed in SEEDS:
            row={}
            for arm in ARMS:
                key=(seed,arm)
                row[arm]=run_episode(np,Native,Delay,policy,trace,seed,arm,c,paired)
                no_forbidden_modules()
            rows.append(row)
        assert c["episodes_started"]==c["episodes_finished"]==c["resets"]==c["reset_R"]==12
        assert c["P"]==c["wrapper_entered"]==c["wrapper_returned"]==c["R"]==c["accepted"]==c["native_reward_flags_checked"]==c["history_checked"]<=960
        assert c["source_matched"]+c["unavailable_checked"]==c["R"]+c["reset_R"]
        f_ok=all(alive(row["F"]) for row in rows)
        ls=compare(rows,"L","S","stale_diff")
        ps=compare(rows,"P","S","stale_diff")
        pl=compare(rows,"P","L","linear_diff")
        p_max_ok=all(row["P"]["max"] is not None and max(row["P"]["max"])<=5e-6 for row in rows)
        lp=f_ok and ls[-1]
        pp=f_ok and ps[-1] and p_max_ok
        choice=("NONLINEAR_REFERENCE" if pp and (not lp or pl[-1]) else
                "LINEAR_REFERENCE" if lp else "NO_ADOPTION")
        trace.json("summary",result="E43_DELAYED_OWN_OBSERVATION_COMPLETE_PENDING_EXTERNAL_AUDIT",counts=c,
                   cells=[[seed,[row[a]["steps"] for a in ARMS],[alive(row[a]) for a in ARMS]] for seed,row in zip(SEEDS,rows)],
                   compare_fields=("deltas","distinct_roots","mean","min","alive","ref_alive","passes"),
                   LS=ls,PS=ps,PL=pl,F_all_alive=f_ok,P_nominal_max_ok=p_max_ok,L_pass=lp,P_pass=pp,
                   decision_gate=choice,source_integrity=True,source="ONE_PRIMITIVE_PER_RETURNED_WRAPPER_BY_EXACT_SOURCE",
                   native_counterfactuals="NOT_RUN",raw_bytes_before_summary=trace.used,wall_ns=now()-start)
    except BaseException as error:
        try:
            trace.json("incomplete",phase=phase,episode=key,error_type=type(error).__name__,
                       P=c["P"],R=c["R"],calls_entered=c["wrapper_entered"],calls_returned=c["wrapper_returned"],
                       accepted=c["accepted"],unmatched_P_unknown=c["P"]-c["R"])
        except Exception:
            pass
        raise
