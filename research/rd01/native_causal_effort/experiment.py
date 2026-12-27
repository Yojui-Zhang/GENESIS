"""E33 exact native continuous effort evaluator, isolated one selected transition at a time."""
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
    ("gymnasium/envs/classic_control/continuous_mountain_car.py","ba9d0a5795afaf30bb32e0131bfe42a9b90141d99fab6509f647f56e221369e9"),
    ("gymnasium/envs/classic_control/mountain_car.py","f97a9b162f329b6c8a1234b25d3df620fd45186fa333b7a789c1568265866309"),
)
GUARD="research/i1_cloud_integration_review/run_passive_check.py"
ADMISSION="research/rd01/external_causal_source/source_admission.json"
now=time.perf_counter_ns
CAP=393216
HORIZON=999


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
    from gymnasium.envs.classic_control.continuous_mountain_car import Continuous_MountainCarEnv
    assert np.__version__=="2.3.5" and metadata.version("typing_extensions")=="4.16.0"
    assert gymnasium.__version__=="1.2.3" and gymnasium.__file__.startswith(paths[0]+"/")
    assert sys.modules[Continuous_MountainCarEnv.__module__].__file__==paths[0]+"/"+NATIVE[0][0]
    no_forbidden_modules()
    return np,Continuous_MountainCarEnv


def wire(v):
    if type(v) is float:
        assert math.isfinite(v)
        return v.hex()
    if isinstance(v,(list,tuple)):
        return [wire(x) for x in v]
    if isinstance(v,dict):
        return {k:wire(x) for k,x in v.items()}
    return v


class Trace:
    __slots__=("used",)
    def __init__(self):
        self.used=0
    def line(self,line):
        size=len(line.encode("ascii"))+1
        assert size<=8192 and self.used+size<=CAP-256
        print(line,flush=True)
        self.used+=size
    def json(self,kind,**fields):
        line=json.dumps(wire(dict(kind=kind,**fields)),sort_keys=True,separators=(",",":"),allow_nan=False)
        limit={"schema":1536,"episode":1536,"episode_end":1536,"summary":4096,"incomplete":768}[kind]
        assert len(line.encode("ascii"))+1<=limit
        self.line(line)
    def pre(self,decision):
        line="P"+decision.mode+b64encode(struct.pack(">fd",decision.action,decision.midpoint)).decode("ascii")
        assert len(line)+1==19
        self.line(line)
    def ret(self,own,reward,terminated,truncated):
        flag=int(terminated)|(int(truncated)<<1)
        line="R"+b64encode(struct.pack(">ffdB",*own,reward,flag)).decode("ascii")
        assert len(line)+1==26
        self.line(line)


def own(np,obs):
    assert type(obs) is np.ndarray and obs.shape==(2,) and obs.dtype==np.dtype("float32")
    ans=tuple(float(v) for v in obs)
    assert all(math.isfinite(x) for x in ans)
    return ans


def run_episode(np,Native,policy,trace,seed,power,arm,c,paired):
    env=Native(render_mode=None)
    assert type(env) is Native and env.render_mode is None and env.power==.0015
    assert (env.min_action,env.max_action,env.min_position,env.max_position,env.max_speed,env.goal_position,env.goal_velocity)==(-1.,1.,-1.2,.6,.07,.45,0)
    env.power=power  # only declared scalar setting before ordinary native default reset
    obs,_=env.reset(seed=seed)
    c["resets"]+=1
    p=own(np,obs)
    assert -.6-2e-7<=p[0]<=-.4+2e-7 and p[1]==0 and policy.own_ok(p)
    raw=struct.pack(">ff",*p).hex()
    if seed in paired:
        assert paired[seed]==raw
    else:
        paired[seed]=raw
    actor=policy.Actor(arm=="C",p)
    trace.json("episode",seed=seed,power=power,arm=arm,initial_be_f32_hex=raw,horizon=HORIZON)
    c["episodes_started"]+=1
    start=now()
    solver_ns=0
    efforts=[]
    rewards=[]
    terminal=False
    truncated=False
    truth_support_exclusions=0
    for i in range(HORIZON):
        dec=actor.propose(p)
        action=np.array([dec.action],dtype=np.float32)
        assert float(action[0])==dec.action
        trace.pre(dec)
        c["P"]+=1
        c["calls_entered"]+=1
        begin=now()
        result=env.step(action)  # only actually chosen action, no extra reset/counterfactual
        solver_ns+=now()-begin
        c["calls_returned"]+=1
        raw,reward,terminal,truncated,info=result
        assert type(terminal) is bool and type(truncated) is bool and type(info) is dict
        fresh=own(np,raw)
        reward=float(reward)
        assert math.isfinite(reward)
        trace.ret(fresh,reward,terminal,truncated)  # actual return before receipt/estimator checks
        c["R"]+=1
        actor.consume(dec.action,fresh)
        if actor.status=="QUALIFIED":
            truth_support_exclusions+=int(not actor.support[0]<=power<=actor.support[1])
        p=fresh
        efforts.append(dec.action**2)
        rewards.append(reward)
        if terminal or truncated:
            break
    steps=len(efforts)
    assert 1<=steps==actor.tick==len(rewards)==actor.counts["proposals"]==actor.counts["receipts"]<=HORIZON
    reason="TERMINATED" if terminal else "NATIVE_TRUNCATED" if truncated else "BUDGET_STOP"
    assert terminal or truncated or steps==HORIZON
    effort=math.fsum(efforts)
    reward_sum=math.fsum(rewards)
    out=dict(seed=seed,power=power,arm=arm,steps=steps,terminated=terminal,truncated=truncated,stop=reason,
             final_be_f32_hex=struct.pack(">ff",*p).hex(),effort=effort,native_return=reward_sum,
             final_interval=actor.support,final_support_status=actor.status,counts=actor.counts,
             external_truth_support_exclusions=truth_support_exclusions,
             native_ns=solver_ns,episode_wall_ns=now()-start)
    trace.json("episode_end",**out)
    c["episodes_finished"]+=1
    return out


def run():
    trace=Trace()
    c=Counter()
    start=now()
    phase="source_admission"
    key=None
    try:
        np,Native=load_native()
        import policy
        no_forbidden_modules()
        trace.json("schema",wheel_sha=WHEELS[0][1],native_members=NATIVE,seed_clusters=(33001,33002),
                   powers=(.001,.0015),arms=("R","C"),horizon=HORIZON,
                   P="P+mode+base64(>fd action,midpoint_v)",R="R+base64(>ffdB p,v,reward,flags)",
                   mode_letters={"G":"goal","C":"cap","F":"full"},flag_bits={"terminated":1,"truncated":2},
                   public_prior=policy.PRIOR,first_forecast_approximate=True,
                   interval_reconstruct_from_owned_receipts=True,effort="ACTUAL_SUM_ACTION_SQUARED_NOT_ENERGY")
        phase="native"
        paired={}
        pairs=[]
        for seed in (33001,33002):
            for power in (.001,.0015):
                pair=[]
                for arm in ("R","C"):
                    key=(seed,power,arm)
                    pair.append(run_episode(np,Native,policy,trace,seed,power,arm,c,paired))
                    no_forbidden_modules()
                R,C=pair
                both=R["terminated"] and C["terminated"]
                goal_ok=(not R["terminated"]) or C["terminated"]
                step_ok=(not both) or C["steps"]<=R["steps"]
                reward_delta=C["native_return"]-R["native_return"]
                reward_ok=reward_delta>= -1e-6
                effort_delta=R["effort"]-C["effort"]
                new_effort=C["counts"]["changed_lower_effort_cap_goal"]
                useful=(power==.0015 and both and effort_delta>.05 and reward_delta>.005 and new_effort>0)
                pairs.append(dict(seed=seed,power=power,R_goal=R["terminated"],C_goal=C["terminated"],
                                  R_steps=R["steps"],C_steps=C["steps"],effort_saved=effort_delta,return_gain=reward_delta,
                                  goal_ok=goal_ok,step_ok=step_ok,reward_ok=reward_ok,useful=useful,
                                  changed_cap_goal=new_effort,C_support_violations=C["counts"]["forecast_violations"],
                                  C_external_truth_support_exclusions=C["external_truth_support_exclusions"],
                                  R_stop=R["stop"],C_stop=C["stop"]))
        assert c["episodes_started"]==c["episodes_finished"]==c["resets"]==8
        assert c["P"]==c["R"]==c["calls_entered"]==c["calls_returned"]<=7992
        assert len(pairs)==4
        useful=any(p["useful"] for p in pairs)
        adopt=(useful and all(p["goal_ok"] and p["step_ok"] and p["reward_ok"] and p["C_support_violations"]==0 and p["C_external_truth_support_exclusions"]==0 and
                             p["R_stop"]=="TERMINATED" and p["C_stop"]=="TERMINATED" for p in pairs))
        trace.json("summary",result="E33_NATIVE_CAUSAL_EFFORT_COMPLETE_PENDING_EXTERNAL_AUDIT",
                   counts=c,pair_count=4,pairs=pairs,independent_seed_clusters=2,decision_gate="NARROW_NATIVE_EFFORT_ONLY" if adopt else "NO_ADOPTION",
                   high_power_useful=useful,budget_stop_count=sum(p[k]=="BUDGET_STOP" for p in pairs for k in ("R_stop","C_stop")),
                   native_truncation_count=sum(p[k]=="NATIVE_TRUNCATED" for p in pairs for k in ("R_stop","C_stop")),
                   forecast_support_violations=sum(p["C_support_violations"] for p in pairs),
                   external_truth_support_exclusions=sum(p["C_external_truth_support_exclusions"] for p in pairs),
                   same_information_latest="EXACT_SAME_RULE",unchosen_native_results="NOT_RUN",
                   raw_bytes_before_summary=trace.used,wall_ns=now()-start,beyond_horizon="UNKNOWN")
    except BaseException as error:
        try:
            trace.json("incomplete",phase=phase,episode=key,counts=c,error_type=type(error).__name__,
                       unmatched_P_unknown=c["P"]-c["R"],next="UNKNOWN")
        except Exception:
            pass
        raise
