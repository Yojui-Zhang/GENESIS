"""E35 exact native regime correction evaluator, isolated one selected transition at a time."""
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
    ("gymnasium/envs/classic_control/pendulum.py","ff7149cbcd2e1d196bced43f664b1dde0ea3580c8144ed0393bda3dcc0d554b9"),
)
GUARD="research/i1_cloud_integration_review/run_passive_check.py"
ADMISSION="research/rd01/external_causal_source/source_admission.json"
now=time.perf_counter_ns
CAP=393216
HORIZON=200
SWITCH=10
CELLS=((2.,2.),(10.,10.),(2.,10.),(10.,2.))
SEEDS=(35001,35002)
ARMS=("R","S","C")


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
    from gymnasium.envs.classic_control.pendulum import PendulumEnv
    assert np.__version__=="2.3.5" and metadata.version("typing_extensions")=="4.16.0"
    assert gymnasium.__version__=="1.2.3" and gymnasium.__file__.startswith(paths[0]+"/")
    assert sys.modules[PendulumEnv.__module__].__file__==paths[0]+"/"+NATIVE[0][0]
    no_forbidden_modules()
    return np,PendulumEnv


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
        limit={"schema":1536,"episode":1536,"episode_end":1536,"event":512,"summary":8192,"incomplete":768}[kind]
        assert len(line.encode("ascii"))+1<=limit
        self.line(line)
    def pre(self,decision):
        line="P"+decision.mode+b64encode(struct.pack(">fd",decision.action,decision.midpoint)).decode("ascii")
        assert len(line)+1==19
        self.line(line)
    def ret(self,own,reward,terminated,truncated):
        flag=int(terminated)|(int(truncated)<<1)
        line="R"+b64encode(struct.pack(">fffdB",*own,reward,flag)).decode("ascii")
        assert len(line)+1==30
        self.line(line)


def own(np,obs):
    assert type(obs) is np.ndarray and obs.shape==(3,) and obs.dtype==np.dtype("float32")
    ans=tuple(float(v) for v in obs)
    assert all(math.isfinite(x) for x in ans)
    return ans


def run_episode(np,Native,policy,trace,seed,cell,arm,c,paired):
    initial,final=cell
    changed=initial!=final
    env=Native(render_mode=None,g=initial)
    assert type(env) is Native and env.render_mode is None and env.g==initial
    assert (env.max_speed,env.max_torque,env.dt,env.m,env.l)==(8,2.,.05,1.,1.)
    obs,_=env.reset(seed=seed,options={"x_init":.25,"y_init":.5})
    c["resets"]+=1
    p=own(np,obs)
    assert policy.own_ok(p) and abs(math.atan2(p[1],p[0]))<=.25+2e-7 and abs(p[2])<=.5+2e-7
    raw=struct.pack(">fff",*p).hex()
    if seed in paired:
        assert paired[seed]==raw
    else:
        paired[seed]=raw
    actor=policy.Actor(arm,p)
    trace.json("episode",seed=seed,cell=cell,arm=arm,initial_be_f32_hex=raw,horizon=HORIZON)
    c["episodes_started"]+=1
    start=now()
    native_ns=0
    rewards=[]
    terminal=truncated=False
    # Evaluator-only first estimate, physical schedule and chronology.
    first_support=None
    truth_exclusions=stable_contradictions=0
    changed_prior=changed_static=post_changed_both=0
    withdraw_world=requal_world=None
    same_receipt_requal=False
    prequalified=False
    for i in range(HORIZON):
        proposal=actor.propose(p)
        action=np.array([proposal.action],dtype=np.float32)
        assert float(action[0])==proposal.action
        if arm=="C":
            prior_u,_=policy.choose(p,policy.PRIOR)
            stale_u,_=policy.choose(p,first_support if first_support is not None else policy.PRIOR)
            differs_prior=proposal.action!=prior_u
            differs_static=proposal.action!=stale_u
            changed_prior+=int(differs_prior)
            changed_static+=int(differs_static)
            if requal_world is not None and i>=requal_world:
                post_changed_both+=int(differs_prior and differs_static)
        trace.pre(proposal)  # actually selected action sealed and flushed before any operator change
        c["P"]+=1
        if changed and i==SWITCH:
            prequalified=actor.status=="QUALIFIED"
            assert env.g==initial
            env.g=final
            c["events"]+=1
            trace.json("event",source=i,next=i+1,old_g=initial,new_g=final,
                       after_P=True,before_step=True,pre_support=actor.support,pre_status=actor.status)
        actual_g=initial if i<SWITCH else final
        assert env.g==actual_g
        c["calls_entered"]+=1
        begin=now()
        result=env.step(action)
        native_ns+=now()-begin
        c["calls_returned"]+=1
        obs,reward,terminal,truncated,info=result
        assert type(terminal) is bool and type(truncated) is bool and type(info) is dict
        fresh=own(np,obs)
        reward=float(reward)
        assert math.isfinite(reward)
        trace.ret(fresh,reward,terminal,truncated)  # raw native return before actor interpretation
        c["R"]+=1
        receipt=actor.consume(proposal,fresh)
        if receipt.inverse is not None:
            if first_support is None:
                first_support=receipt.inverse
            truth_exclusions+=int(not receipt.inverse[0]<=actual_g<=receipt.inverse[1])
        stable_contradictions+=int(receipt.contradicted and (not changed or i<SWITCH))
        if changed and prequalified and i>=SWITCH:
            if withdraw_world is None and receipt.withdrawn:
                withdraw_world=i+1
            if withdraw_world is not None and requal_world is None and receipt.requalified:
                requal_world=i+1
                same_receipt_requal=withdraw_world==requal_world
        p=fresh
        rewards.append(reward)
        if terminal or truncated:
            break
    steps=len(rewards)
    assert 1<=steps==actor.counts["proposals"]==actor.counts["receipts"]<=HORIZON
    reason="NATIVE_TERMINATED" if terminal else "NATIVE_TRUNCATED" if truncated else "BUDGET_STOP"
    assert terminal or truncated or steps==HORIZON
    out=dict(seed=seed,cell=cell,arm=arm,steps=steps,terminated=terminal,truncated=truncated,stop=reason,
             final_be_f32_hex=struct.pack(">fff",*p).hex(),native_return=math.fsum(rewards),
             post_cut_return=math.fsum(rewards[SWITCH:]),final_interval=actor.support,
             final_status=actor.status,counts=actor.counts,truth_exclusions=truth_exclusions,
             stable_contradictions=stable_contradictions,prequalified=prequalified,
             withdraw_world=withdraw_world,requal_world=requal_world,
             same_receipt_requal=same_receipt_requal,
             correction_delay=None if requal_world is None else requal_world-(SWITCH+1),
             changed_vs_prior=changed_prior,changed_vs_static=changed_static,
             post_requal_changed_both=post_changed_both,native_ns=native_ns,wall_ns=now()-start)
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
        trace.json("schema",wheel_sha=WHEELS[0][1],native_members=NATIVE,seed_clusters=SEEDS,
                   cells=CELLS,arms=ARMS,horizon=HORIZON,switch_source=SWITCH,
                   reset_options={"x_init":.25,"y_init":.5},public_prior=policy.PRIOR,
                   P="P+mode+base64(>fd action,midpoint_w)",R="R+base64(>fffdB c,s,w,reward,flags)",
                   mode_letters={"M":"common_minmax","F":"guard_fallback"},flag_bits={"terminated":1,"truncated":2},
                   interval_reconstruct_from_owned_receipts=True,native_horizon="EXTERNAL_BUDGET_ONLY")
        phase="native"
        paired={}
        rows=[]
        total=Counter()
        for seed in SEEDS:
            for cell in CELLS:
                arms=[]
                for arm in ARMS:
                    key=(seed,cell,arm)
                    arms.append(run_episode(np,Native,policy,trace,seed,cell,arm,c,paired))
                    no_forbidden_modules()
                R,S,C=arms
                diff_full=[C["native_return"]-a["native_return"] for a in (R,S)]
                diff_post=[C["post_cut_return"]-a["post_cut_return"] for a in (R,S)]
                changed=cell[0]!=cell[1]
                full_ok=min(diff_full)>=-.05
                post_ok=not changed or min(diff_post)>=-.05
                useful=(changed and C["prequalified"] and C["withdraw_world"] is not None and
                        C["requal_world"] is not None and C["post_requal_changed_both"]>0 and min(diff_post)>.05)
                for a in arms:
                    total["guard_fallback"]+=a["counts"]["guard_fallback"]
                    total["broad_violations"]+=a["counts"]["broad_violations"]
                    total["truth_exclusions"]+=a["truth_exclusions"]
                    total["stable_contradictions"]+=a["stable_contradictions"]
                    total["native_incomplete"]+=int(a["steps"]!=HORIZON or a["stop"]!="BUDGET_STOP")
                    total["inverse_qualified"]+=a["counts"]["inverse_qualified"]
                    total["inverse_unknown"]+=a["counts"]["inverse_unknown"]
                    total["withdrawals"]+=a["counts"]["withdrawals"]
                    total["requalifications"]+=a["counts"]["requalifications"]
                rows.append(dict(seed=seed,cell=cell,returns=[a["native_return"] for a in arms],
                                 post_returns=[a["post_cut_return"] for a in arms],
                                 full_deltas=diff_full,post_deltas=diff_post,full_ok=full_ok,post_ok=post_ok,
                                 C_prequalified=C["prequalified"],C_withdraw_world=C["withdraw_world"],
                                 C_requal_world=C["requal_world"],C_delay=C["correction_delay"],
                                 C_different_after=C["post_requal_changed_both"],useful=useful))
        assert c["episodes_started"]==c["episodes_finished"]==c["resets"]==24
        assert c["P"]==c["R"]==c["calls_entered"]==c["calls_returned"]<=4800
        assert total["inverse_qualified"]+total["inverse_unknown"]==c["R"] and len(rows)==8
        useful=any(row["useful"] for row in rows)
        safe=all(total[k]==0 for k in ("guard_fallback","broad_violations","truth_exclusions","stable_contradictions","native_incomplete"))
        all_complete=total["native_incomplete"]==0 and c["events"]==12 and c["R"]==4800
        adopt=all_complete and safe and useful and all(row["full_ok"] and row["post_ok"] for row in rows)
        trace.json("summary",result="E35_NATIVE_REGIME_CORRECTION_COMPLETE_PENDING_EXTERNAL_AUDIT",
                   counts=c,totals=total,cells=rows,cell_count=8,independent_seed_clusters=2,
                   decision_gate="NARROW_CAUSAL_REVISION_CONTROL_ONLY" if adopt else "NO_ADOPTION",
                   all_complete=all_complete,useful=useful,safe=safe,
                   same_information_latest="EXACT_SAME_RULE",unchosen_native_results="NOT_RUN",
                   raw_bytes_before_summary=trace.used,wall_ns=now()-start,beyond_horizon="UNKNOWN")
    except BaseException as error:
        try:
            trace.json("incomplete",phase=phase,episode=key,counts=c,error_type=type(error).__name__,
                       unmatched_P_unknown=c["P"]-c["R"],next="UNKNOWN")
        except Exception:
            pass
        raise
