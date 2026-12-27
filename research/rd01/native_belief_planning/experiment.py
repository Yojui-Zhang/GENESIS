"""E36 exact native belief planning evaluator, isolated one selected transition at a time."""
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
    ("gymnasium/envs/toy_text/cliffwalking.py","b7c142b924c2d18fa08ae1aa8a2dc495a884d295af3e8b89d62e7c62f35b83fe"),
    ("gymnasium/envs/toy_text/__init__.py","cbb33af955903c26c764c73ed2911884592e49eb6cf25929394f7ae42f41cfd2"),
    ("gymnasium/envs/toy_text/utils.py","3739667fe0ded69624599a9e6b8d3305de70a8f3675e47c6a5a8b8bc1aafcf22"),
)
GUARD="research/i1_cloud_integration_review/run_passive_check.py"
ADMISSION="research/rd01/external_causal_source/source_admission.json"
now=time.perf_counter_ns
CAP=131072
HORIZON=64
CELLS=((False,36001),(True,36001),(True,36002),(True,36003),(True,36004))
ARMS=("R","Q","C")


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
    from gymnasium.envs.toy_text.cliffwalking import CliffWalkingEnv
    assert np.__version__=="2.3.5" and metadata.version("typing_extensions")=="4.16.0"
    assert gymnasium.__version__=="1.2.3" and gymnasium.__file__.startswith(paths[0]+"/")
    assert sys.modules[CliffWalkingEnv.__module__].__file__==paths[0]+"/"+NATIVE[0][0]
    no_forbidden_modules()
    return np,CliffWalkingEnv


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
        limit={"schema":1536,"episode":1536,"episode_end":1536,"planner":4096,"summary":8192,"incomplete":768}[kind]
        assert len(line.encode("ascii"))+1<=limit
        self.line(line)
    def pre(self,decision):
        line="P"+b64encode(struct.pack(">BBdd",*decision)).decode("ascii")
        assert len(line)+1==26
        self.line(line)
    def ret(self,fresh,terminated,truncated):
        flag=int(terminated)|(int(truncated)<<1)
        line="R"+b64encode(struct.pack(">BhB",fresh[0],fresh[1],flag)).decode("ascii")
        assert len(line)+1==10
        self.line(line)


def run_episode(Native,policy,plan,trace,slippery,seed,arm,c):
    env=Native(render_mode=None,is_slippery=slippery)
    assert type(env) is Native and env.render_mode is None and env.is_slippery is slippery
    assert env.shape==(4,12) and env.nA==4 and env.nS==48 and env.start_state_index==36
    s,_=env.reset(seed=seed)
    c["resets"]+=1
    assert type(s) is int and s==policy.START
    actor=policy.Actor(arm,plan,s)
    trace.json("episode",slippery=slippery,seed=seed,arm=arm,initial=s,horizon=HORIZON)
    c["episodes_started"]+=1
    start=now()
    native_ns=0
    rewards=[]
    terminal=truncated=False
    cliff_count=0
    differing_r=differing_q=graded_both=removed_both=0
    source_support_errors=0
    for i in range(HORIZON):
        proposal=actor.propose(s)
        if arm=="C":
            args=(actor.h,s,actor.a,actor.b,actor.only_s)
            r_u,_,_=plan.select("R",*args)
            q_u,_,_=plan.select("Q",*args)
            differs_r=proposal.action!=r_u
            differs_q=proposal.action!=q_u
            differing_r+=int(differs_r)
            differing_q+=int(differs_q)
            graded_both+=int(not actor.only_s and actor.a+actor.b>0 and differs_r and differs_q)
            removed_both+=int(actor.only_s and differs_r and differs_q)
        trace.pre(proposal)
        c["P"]+=1
        c["calls_entered"]+=1
        begin=now()
        result=env.step(proposal.action)
        native_ns+=now()-begin
        c["calls_returned"]+=1
        nxt,reward,terminal,truncated,info=result
        assert type(nxt) is int and type(reward) is int and type(terminal) is bool and type(truncated) is bool
        fresh=(nxt,reward,terminal)
        trace.ret(fresh,terminal,truncated)
        c["R"]+=1
        # Native info deliberately discarded, not actor input or probability witness.
        d,slip=policy.LAWS[s][proposal.action]
        source_support_errors+=int(fresh not in dict(slip) or (not slippery and fresh!=d))
        actor.consume(proposal,fresh)
        source_support_errors+=int(not slippery and actor.only_s)
        s=nxt
        rewards.append(reward)
        cliff_count+=int(reward==-100)
        if terminal or truncated:
            break
    steps=len(rewards)
    assert 1<=steps==HORIZON-actor.h==actor.counts["proposals"]==actor.counts["receipts"]<=HORIZON
    assert actor.counts["dry_matches"]+actor.counts["off_d"]==steps
    reason="NATIVE_TERMINATED" if terminal else "NATIVE_TRUNCATED" if truncated else "BUDGET_STOP"
    assert terminal or truncated or steps==HORIZON
    out=dict(slippery=slippery,seed=seed,arm=arm,steps=steps,goal=terminal,truncated=truncated,stop=reason,
             final_state=s,cliffs=cliff_count,native_return=sum(rewards),counts=actor.counts,
             a=actor.a,b=actor.b,only_s=actor.only_s,first_off_d=actor.first_off_d,
             final_slip_weight=1. if actor.only_s else float(policy.weights(actor.a,actor.b)[1]),
             source_support_errors=source_support_errors,changed_vs_R=differing_r,changed_vs_Q=differing_q,
             graded_changed_both=graded_both,removed_changed_both=removed_both,native_ns=native_ns,wall_ns=now()-start)
    assert out["native_return"]==-steps-99*cliff_count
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
        _,Native=load_native()
        import policy
        no_forbidden_modules()
        trace.json("schema",wheel_sha=WHEELS[0][1],native_members=NATIVE,cells=CELLS,arms=ARMS,horizon=HORIZON,
                   P="P+base64(>BBdd source,action,goal_probability,planned_return)",R="R+base64(>BhB next,reward,flags)",
                   flag_bits={"terminated":1,"truncated":2},lex_goal_tolerance=policy.TOL,
                   prior_odds="2^b/3^(a+b)",support="BOTH_UNTIL_REAL_OFF_D",native_horizon="EXTERNAL_BUDGET_ONLY")
        phase="public_planning"
        begin=now()
        plan=policy.Plan()
        rec=plan.record()
        trace.json("planner",**rec,wall_ns=now()-begin,byteorder=sys.byteorder,
                   array_hash_order="D,S,R,DA,SA,V[h0..64];DP,SP,RP,P[h0..64]",
                   native_actions_during_plan=0)
        no_forbidden_modules()
        phase="native"
        rows=[]
        aggregate={arm:Counter() for arm in ARMS}
        dry_ok=True
        individual_cliff_ok=True
        all_valid=True
        distinct=0
        support_errors=0
        for slippery,seed in CELLS:
            outcomes=[]
            for arm in ARMS:
                key=(slippery,seed,arm)
                out=run_episode(Native,policy,plan,trace,slippery,seed,arm,c)
                outcomes.append(out)
                support_errors+=out["source_support_errors"]
                all_valid=all_valid and out["source_support_errors"]==0 and not out["truncated"] and (
                    out["goal"] or out["steps"]==HORIZON)
                if slippery:
                    aggregate[arm]["goals"]+=int(out["goal"])
                    aggregate[arm]["native_return"]+=out["native_return"]
                    aggregate[arm]["cliffs"]+=out["cliffs"]
            R,Q,C=outcomes
            distinct+=C["graded_changed_both"]+C["removed_changed_both"]
            if slippery:
                individual_cliff_ok=individual_cliff_ok and C["cliffs"]<=min(R["cliffs"],Q["cliffs"])+1
            else:
                dry_ok=(C["goal"] and C["native_return"]>=max(R["native_return"],Q["native_return"])-3
                        and C["cliffs"]<=min(R["cliffs"],Q["cliffs"]))
            rows.append(dict(slippery=slippery,seed=seed,goals=[a["goal"] for a in outcomes],
                             steps=[a["steps"] for a in outcomes],returns=[a["native_return"] for a in outcomes],
                             cliffs=[a["cliffs"] for a in outcomes],only_s=[a["only_s"] for a in outcomes],
                             first_off_d=[a["first_off_d"] for a in outcomes],
                             C_graded_distinct=C["graded_changed_both"],C_removed_distinct=C["removed_changed_both"]))
        assert c["episodes_started"]==c["episodes_finished"]==c["resets"]==15
        assert c["P"]==c["R"]==c["calls_entered"]==c["calls_returned"]<=960
        slip_goals_ok=aggregate["C"]["goals"]>=max(aggregate["R"]["goals"],aggregate["Q"]["goals"])
        slip_return_ok=aggregate["C"]["native_return"]>=max(aggregate["R"]["native_return"],aggregate["Q"]["native_return"])+1
        slip_cliffs_ok=aggregate["C"]["cliffs"]<=min(aggregate["R"]["cliffs"],aggregate["Q"]["cliffs"])
        gate=all_valid and dry_ok and slip_goals_ok and slip_return_ok and slip_cliffs_ok and individual_cliff_ok and distinct>0
        trace.json("summary",result="E36_NATIVE_BELIEF_PLANNING_COMPLETE_PENDING_EXTERNAL_AUDIT",counts=c,
                   cells=rows,slip_aggregate=aggregate,dry_ok=dry_ok,slip_goals_ok=slip_goals_ok,
                   slip_return_ok=slip_return_ok,slip_cliffs_ok=slip_cliffs_ok,individual_cliff_ok=individual_cliff_ok,
                   all_valid=all_valid,source_support_errors=support_errors,C_distinct_after_evidence=distinct,
                   decision_gate="NARROW_NATIVE_BELIEF_CONTROL_ONLY" if gate else "NO_ADOPTION",
                   independent_slip_seed_clusters=4,dry_deterministic_roots=1,unchosen_native_results="NOT_RUN",
                   same_information_Bayes="EXACT_SAME_RECURRENCE",raw_bytes_before_summary=trace.used,wall_ns=now()-start)
    except BaseException as error:
        try:
            trace.json("incomplete",phase=phase,episode=key,counts=c,error_type=type(error).__name__,
                       unmatched_P_unknown=c["P"]-c["R"],next="UNKNOWN")
        except Exception:
            pass
        raise
