"""E24 isolated evaluator. No installation, old experiment, environment access by policy."""
from collections import Counter
from hashlib import sha256
from importlib import metadata
import json
import math
from pathlib import Path
import os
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
    ("gymnasium/envs/classic_control/cartpole.py","b758e3286711a2c44b0817265412c9fab1dce8b1b385e2126bc710ceedd47378"),
)
GUARD="research/i1_cloud_integration_review/run_passive_check.py"
GUARD_SHA="6a8d8a6bf6a42c7deb9d69deaea82438409aac2152654c51bcdf6b15374c82e1"
ARM_NAMES=("matched","mismatch","robust","nominal")
now=time.perf_counter_ns


def external_source():
    # Entire wheel bytes are pinned and checked after guard, before any package or policy import.
    entries={}
    for line in (HERE/"SOURCE_SHA256").read_text(encoding="ascii").splitlines():
        h,n=line.split("  ")
        assert len(h)==64 and all(v in "0123456789abcdef" for v in h)
        assert not Path(n).is_absolute() and ".." not in Path(n).parts and n not in entries
        assert sha256((ROOT/n).read_bytes()).hexdigest()==h
        entries[n]=h
    assert entries[GUARD]==GUARD_SHA
    assert entries[str((HERE/"source_admission.json").relative_to(ROOT))]=="3c0dcc797336fc813c732a66afbe7867436dbd4689596a0348970ebd8550ecd8"
    assert sorted(x.name for x in EXT.iterdir())==sorted(w[0] for w in WHEELS)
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
                for name,expected in NATIVE:
                    assert sha256(z.read(name)).hexdigest()==expected
        paths.append(str(p))
    assert sum(w[2] for w in WHEELS)==976852<=1048576
    assert sum(w[3] for w in WHEELS)==2152857<=8*1048576
    sys.path[:0]=paths
    for _,_,_,_,dist,version in WHEELS:
        assert metadata.version(dist)==version
    import numpy as np
    import gymnasium
    from gymnasium.envs.classic_control.pendulum import PendulumEnv
    from gymnasium.envs.classic_control.cartpole import CartPoleEnv
    assert np.__version__=="2.3.5" and metadata.version("typing_extensions")=="4.16.0"
    assert gymnasium.__version__=="1.2.3" and gymnasium.__file__.startswith(paths[0]+"/")
    for name,cls in ((NATIVE[0][0],PendulumEnv),(NATIVE[1][0],CartPoleEnv)):
        assert sys.modules[cls.__module__].__file__==paths[0]+"/"+name
    no_forbidden_modules()
    return np,PendulumEnv,CartPoleEnv


def no_forbidden_modules():
    assert not any(k.split(".")[0] in ("cloudpickle","pygame","torch","pybullet") for k in sys.modules)


def wire(v):
    if type(v) is float:
        assert math.isfinite(v)
        return v.hex()
    if isinstance(v,(tuple,list)):
        return [wire(x) for x in v]
    if isinstance(v,dict):
        return {k:wire(x) for k,x in v.items()}
    return v


def emitter():
    rows,used=0,0
    def emit(kind,**fields):
        nonlocal rows,used
        line=json.dumps(wire(dict(kind=kind,**fields)),sort_keys=True,separators=(",",":"),allow_nan=False)
        size=len(line.encode("ascii"))+1
        assert rows+1<=100 and size<=8192 and used+size<=131072-256
        print(line,flush=True)
        rows+=1
        used+=size
    return emit


def own(np,obs,n):
    assert type(obs) is np.ndarray and obs.shape==(n,) and obs.dtype==np.dtype("float32")
    ans=tuple(float(v) for v in obs)
    assert all(math.isfinite(v) for v in ans)
    return ans


def reward_row(np,result,n):
    obs,reward,terminated,truncated,info=result
    assert type(terminated) is bool and type(truncated) is bool and type(info) is dict
    return own(np,obs,n),float(reward),terminated,truncated  # info never furnished to policy


def new_target(CartPole,g,seed,np,c):
    env=CartPole(render_mode=None)
    assert type(env) is CartPole and env.render_mode is None
    assert env.gravity==9.8
    env.gravity=float(g)  # only declared scalar intervention
    assert (env.masscart,env.masspole,env.total_mass,env.length,env.polemass_length,env.force_mag,env.tau,env.kinematics_integrator)==(1.,.1,1.1,.5,.05,10.,.02,"euler")
    obs,_=env.reset(seed=seed)  # ordinary default reset, no chosen bounds
    c["target_resets"]+=1
    return env,own(np,obs,4),obs.tobytes()


def proposal_wire(p):
    # Both forecasts sealed before any target outcome; actor current is logged once externally.
    return (p.action,p.status,p.support,p.forecasts)


def preference(p,kind):
    f0,f1=p.forecasts
    if kind in ("matched","mismatch") and p.status=="CONDITIONAL":
        mid=(f0.point+f1.point)/2
        lo=(f0.lower+f1.lower)/2
        hi=(f0.upper+f1.upper)/2
        return "INDETERMINATE" if abs(mid)<=2e-7 or lo<=0<=hi else "DETERMINATE"
    if kind=="robust" or p.status=="UNKNOWN":
        losses=tuple(max(abs(f.lower),abs(f.upper)) for f in p.forecasts)
    else:
        losses=tuple(abs(f.point) for f in p.forecasts)
    return "TIE" if losses[0]==losses[1] else "DETERMINATE"


def run():
    emit=emitter()
    c=Counter()
    tm=Counter()
    wall=now()
    pending={}
    phase="source_admission"
    try:
        np,Pendulum,CartPole=external_source()
        import policy
        no_forbidden_modules()
        emit("e24_schema",wheels=[(w[0],w[1],w[2],w[3],w[5]) for w in WHEELS],
             native_members=NATIVE,source_seed_range=(22000,22004),target_seed_range=(23000,23019),
             arms=ARM_NAMES,proposal_fields=("action","status","source_support","forecasts_action0_1"),
             forecast_fields=("point","lower","upper"),source_own_fields=("cos","sin","omega"),
             target_own_fields=("x","v","theta","omega"),result_fields=("action","fresh","reward","terminated","truncated"),
             loss_fields=("selected_loss","point_residual","withdrawn","future_support"),
             robust_point_g=11.,loss="ABS_NEXT_OMEGA_NOT_LONG_TASK_REWARD",exact_float_encoding="HEX")

        phase="source"
        evidence={}
        controls=[]
        source_estimates={}
        for g in (2,20):
            samples=[]
            for seed in range(22000,22005):
                zero=seed==22004
                env=Pendulum(render_mode=None,g=float(g))
                assert type(env) is Pendulum and env.render_mode is None and (env.g,env.m,env.l,env.dt,env.max_torque,env.max_speed)==(g,1.,1.,.05,2.,8)
                before,_=env.reset(seed=seed,options={"x_init":0,"y_init":1} if zero else None)
                c["source_resets"]+=1
                p=own(np,before,3)
                u=policy.source_torque(p)
                assert type(u) is int and u in (-1,1)
                c["source_choices"]+=1
                pending=dict(scope="source",seed=seed,g=g,zero_excitation=zero,own=p,action=u)
                start=now()
                c["source_calls"]+=1
                raw=env.step(np.array([u],dtype=np.float32))
                elapsed=now()-start
                tm["source_step_ns"]+=elapsed
                c["source_steps"]+=1
                after,reward,terminated,truncated=reward_row(np,raw,3)
                estimate=policy.estimate_one(p,u,after)
                pending.update(fresh=after,reward=reward,terminated=terminated,truncated=truncated,estimate=estimate)
                emit("e24_source",**{k:v for k,v in pending.items() if k!="scope"},elapsed_ns=elapsed)
                pending={}
                if zero:
                    c["zero_controls"]+=1
                    assert p[1]==0. and estimate is None
                    controls.append((g,seed,"UNKNOWN"))
                else:
                    c["source_acquisition_steps"]+=1
                    samples.append((p,u,after))
            full=policy.estimate_source(tuple(samples))
            source_estimates[g]=full
            # Only the derived compact scalar interval, never the four historical receipts/estimates,
            # crosses into a target proposal. The evaluator retains complete evidence for audit.
            evidence[g]=policy.SourceEstimate(full.status,(),full.value,full.lower,full.upper)
            no_forbidden_modules()
        assert c["source_steps"]==c["source_calls"]==10 and c["source_acquisition_steps"]==8 and c["zero_controls"]==2
        emit("e24_source_aggregate",evidence=source_estimates,zero_controls=controls,source_denominator=8,
             actual_source_steps=10,unknown_controls=2,source_truth_used_by_policy=False)

        phase="target"
        loss_total={n:[] for n in ARM_NAMES}
        selected_residuals={n:[] for n in ARM_NAMES}
        common_residuals={n:[] for n in ARM_NAMES}
        conditional_selected={n:[] for n in ("matched","mismatch")}
        conditional_common={n:[] for n in ("matched","mismatch")}
        fallback_selected={n:[] for n in ("matched","mismatch")}
        fallback_common={n:[] for n in ("matched","mismatch")}
        withdrawn=Counter()
        unknown=Counter()
        ties=Counter()
        same=Counter()
        changed_improvement=0
        changed_harm=0
        qualified_error_count=0
        qualified_error_failure=0
        for seed in range(23000,23020):
            paired_bytes=None
            for g in (2,20):
                env,p,initial_bytes=new_target(CartPole,g,seed,np,c)
                if paired_bytes is None:
                    paired_bytes=initial_bytes
                else:
                    assert initial_bytes==paired_bytes
                pending=dict(scope="target",seed=seed,g=g,own=p,actual=[])
                # Same immutable actual owned view, no evaluator labels/environment passed.
                proposals=(policy.propose_transfer(p,evidence[g]),
                           policy.propose_transfer(p,evidence[22-g]),
                           policy.propose_robust(p),policy.propose_nominal(p))
                c["target_proposals"]+=4
                assert all(type(q) is policy.Proposal and q.own is p and type(q.action) is int and q.action in (0,1)
                           and type(q.forecasts) is tuple and len(q.forecasts)==2 for q in proposals)
                prefs=tuple(preference(q,n) for n,q in zip(ARM_NAMES,proposals,strict=True))
                for n,q,pref in zip(ARM_NAMES,proposals,prefs,strict=True):
                    unknown[n]+=int(q.status=="UNKNOWN")
                    ties[n]+=int(pref in ("TIE","INDETERMINATE"))
                selected=tuple(dict.fromkeys(q.action for q in proposals))
                assert 1<=len(selected)<=2
                seal=tuple(proposal_wire(q) for q in proposals)
                pending.update(proposals=seal)
                emit("e24_target_precommit",seed=seed,g=g,own=p,proposals=seal,preference=prefs,
                     actions_to_execute=selected,actual_step_count_before=c["target_steps"])

                if seed==23000 and g==2:
                    # Exactly two peeks of one immutable semantic value, no new forecast/decision.
                    before=(c.copy(),p,initial_bytes,seal)
                    # Evaluator-only equality check, not an actor input or a logged hidden value.
                    env_state=env.state
                    env_state_bytes=env_state.tobytes()
                    first=policy.peek(proposals[0])
                    second=policy.peek(proposals[0])
                    assert first==second and first[0] is p and second[0] is p
                    assert before==(c,p,initial_bytes,tuple(proposal_wire(q) for q in proposals))
                    assert env.state is env_state and env.state.tobytes()==env_state_bytes
                    assert first[1]==proposals[0].action and first[2]==(
                        proposals[0].forecasts[proposals[0].action].point if proposals[0].status=="CONDITIONAL" else None)
                    c["peek_reads"]+=2
                    emit("e23_peek",semantic=first,reads=2,equal=True,unchanged=True,
                         new_proposals=0,new_native_steps=0,forecast_visible=first[2] is not None,
                         evaluator_world_state_unchanged=True)

                actual={}
                elapsed_total=0
                for k,action in enumerate(selected):
                    same_reset=True
                    if k:
                        env,p2,bytes2=new_target(CartPole,g,seed,np,c)
                        same_reset=p2==p and bytes2==initial_bytes
                        assert same_reset
                    assert action not in actual
                    c["target_calls"]+=1
                    start=now()
                    native=env.step(action)
                    elapsed=now()-start
                    tm["target_step_ns"]+=elapsed
                    elapsed_total+=elapsed
                    c["target_steps"]+=1
                    fresh,reward,terminated,truncated=reward_row(np,native,4)
                    result=(action,fresh,reward,terminated,truncated)
                    actual[action]=result
                    pending["actual"].append(result)
                assert tuple(proposal_wire(q) for q in proposals)==seal

                results=[]
                for n,q in zip(ARM_NAMES,proposals,strict=True):
                    _,fresh,_,_,_=actual[q.action]
                    loss=abs(fresh[3])
                    residual=abs(fresh[3]-q.forecasts[q.action].point)
                    withdraw=policy.withdraw(q,fresh) if n in ("matched","mismatch") else False
                    future="UNKNOWN" if withdraw or q.status=="UNKNOWN" else q.status
                    withdrawn[n]+=int(withdraw)
                    selected_residuals[n].append(residual)
                    loss_total[n].append(loss)
                    for action,measured in actual.items():
                        common_residuals[n].append(abs(measured[1][3]-q.forecasts[action].point))
                    if n in conditional_selected:
                        if q.status=="CONDITIONAL":
                            conditional_selected[n].append(residual)
                            conditional_common[n].extend(abs(measured[1][3]-q.forecasts[action].point) for action,measured in actual.items())
                        else:
                            assert q.status=="UNKNOWN"
                            fallback_selected[n].append(residual)
                            fallback_common[n].extend(abs(measured[1][3]-q.forecasts[action].point) for action,measured in actual.items())
                    results.append((loss,residual,withdraw,future))
                    if n=="matched" and q.status=="CONDITIONAL":
                        qualified_error_count+=1
                        qualified_error_failure+=int(residual>2e-7)
                for n,q in zip(ARM_NAMES,proposals,strict=True):
                    same[n]+=int(q.action==proposals[0].action)
                if proposals[0].action!=proposals[2].action:
                    change=results[2][0]-results[0][0]
                    changed_improvement+=int(change>1e-5)
                    changed_harm+=int(change< -4e-7)
                c["target_blocks"]+=1
                emit("e24_target_result",seed=seed,g=g,actual=list(actual.values()),losses=results,
                     reset_bytes_equal=True,unique_steps=len(actual),elapsed_ns=elapsed_total,
                     actual_step_count_after=c["target_steps"],selected_outcomes_only=True)
                pending={}
                no_forbidden_modules()

        assert c["target_blocks"]==40 and c["target_proposals"]==160
        assert 40<=c["target_steps"]==c["target_calls"]==c["target_resets"]<=80 and c["peek_reads"]==2
        assert all(len(v)==40 for v in loss_total.values()) and all(len(v)==c["target_steps"] for v in common_residuals.values())
        total_loss={n:math.fsum(v) for n,v in loss_total.items()}
        selected_mae={n:math.fsum(v)/len(v) for n,v in selected_residuals.items()}
        common_mae={n:math.fsum(v)/len(v) for n,v in common_residuals.items()}
        def stats(rows):
            return {n:(len(v), math.fsum(v)/len(v) if v else None) for n,v in rows.items()}
        assert all(len(conditional_selected[n])+len(fallback_selected[n])==40 and len(conditional_common[n])+len(fallback_common[n])==c["target_steps"] for n in conditional_selected)
        # Ground-truth check strictly after all target outcomes; no feedback to source or target actor.
        source_truth={g:dict(status=full.status,
                             median_error=None if full.value is None else abs(full.value-g),
                             individual_errors=tuple(None if v is None else abs(v-g) for v in full.estimates))
                      for g,full in source_estimates.items()}
        for g,record in source_truth.items():
            errors=tuple(x for x in record["individual_errors"] if x is not None)
            record["source_bound_pass"]=(None if record["status"]!="QUALIFIED" else
                                          record["median_error"]<=2e-5 and bool(errors) and all(x<=2e-5 for x in errors))
        source_bound_pass=all(record["source_bound_pass"] is not False for record in source_truth.values())
        adopt=(source_bound_pass and changed_improvement>0 and total_loss["matched"]<total_loss["robust"]
               and changed_harm==0 and qualified_error_failure==0 and qualified_error_count>0)
        tm["wall_ns"]=now()-wall
        emit("e24_summary",result="E24_EXTERNAL_SOURCE_COMPLETE_PENDING_EXTERNAL_AUDIT",
             counts=c,timing=tm,selected_losses_total=total_loss,selected_loss_denominator=40,
             selected_mae_all_including_fallback=selected_mae,common_measured_mae_all_including_fallback=common_mae,common_measured_denominator=c["target_steps"],
             conditional_selected_mae=stats(conditional_selected),conditional_common_mae=stats(conditional_common),
             unknown_fallback_selected_mae=stats(fallback_selected),unknown_fallback_common_mae=stats(fallback_common),
             stratified_mae_fields=("count","mae"),
             matched_qualified_error_denominator=qualified_error_count,matched_residual_above_bound=qualified_error_failure,
             source_truth_external=source_truth,source_bound_pass=source_bound_pass,source_error_bound=2e-5,
             target_source_history="COMPACT_STATUS_SCALAR_INTERVAL_ONLY",
             changed_improvement=changed_improvement,changed_harm=changed_harm,matched_action_agreement=same,
             withdrawals=withdrawn,unknown=unknown,ties_or_indeterminate=ties,
             decision_gate="NARROW_SOURCE_EVIDENCE_ONLY" if adopt else "NO_DECISION_ADOPTION",
             same_information_analytic="SAME_EQUATION_AND_INTERVAL_NO_REDUNDANT_ARM",target_seed_clusters=20,
             physical_or_formal_world_upgrade=False,unmeasured_other_actions="UNKNOWN",beyond_horizon="UNKNOWN")
    except Exception as error:
        try:
            emit("e24_incomplete",phase=phase,error_type=type(error).__name__,counts=c,pending=pending,next="UNKNOWN")
        except Exception:
            pass
        raise
