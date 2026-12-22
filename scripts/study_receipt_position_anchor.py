"""R4z: fixed-cost, event-bound position readouts. Simulator/evaluator, not a model."""
from collections import Counter
from dataclasses import dataclass
import io
from pathlib import Path
import resource
import subprocess
import sys
from time import perf_counter

import numpy as np

from genesis_lite.io import digest, publish
from genesis_lite.sensor_binding import Reading
from genesis_lite.velocity import BASE
from genesis_lite.world.active_view import COST, revise
from genesis_lite.world.cross_calibration import estimate_cross
from genesis_lite.world.position_anchor import AnchorReceipt, Booking, estimate_anchor

BATCH, STEPS = 128, 32
SEEDS = (96011, 96021, 96031)
CASES = ("clean", "early_down", "late_common", "shared_drift", "missing", "late",
         "wrong_id", "hidden_swap")
ARMS = ("no_repair", "old_A8_B8", "position_masked", "position_visible")
BAD = ("missing", "late", "wrong_id")
WINDOWS = {"all": (0, 32), "stable": (12, 20), "lag": (20, 21), "recovery": (21, 32)}
PROTOCOL = "550fc07bb0b1aced6cb9c5e873e4574870495d59847e5cbe0a22a6a9ca266666"
FILES = ("scripts/test_phase4.sh", "scripts/study_receipt_position_anchor.py",
         "genesis_lite/__init__.py", "genesis_lite/world/__init__.py",
         "genesis_lite/world/position_anchor.py", "genesis_lite/world/active_view.py",
         "genesis_lite/world/cross_calibration.py", "genesis_lite/world/receipt_bias.py",
         "genesis_lite/sensor_binding.py", "genesis_lite/evidence.py", "genesis_lite/velocity.py",
         "genesis_lite/mechanisms.py", "genesis_lite/uncertainty.py", "genesis_lite/io.py",
         "tests/world_tracks.cpp", "native/world/gravity.hpp")


@dataclass
class Carrier:
    a: np.ndarray
    b: np.ndarray
    early: np.ndarray
    late: np.ndarray
    ref_a: np.ndarray
    ref_b: np.ndarray
    rank: np.ndarray
    position: np.ndarray   # simulator-owned noisy position; release only purchased rows


def sample(folder, seed):
    """Same Gravity60 draws/velocity noise and permutations as R4y. No History reader."""
    n = STEPS*BATCH
    rng = np.random.default_rng(seed)
    state = rng.uniform([1., -2., -15.], [4., 2., -3.], (n, 2, 3))
    state[:, 1, 2] = state[:, 0, 2]
    buf = io.StringIO()
    np.savetxt(buf, state.reshape(-1, 3), header=str(2*n), comments="")
    raw = subprocess.check_output([str(folder/"tracks")], input=buf.getvalue().encode(), timeout=60)
    z = np.loadtxt(io.BytesIO(raw)).reshape(n, 2, 8)
    times = np.array([.25, .5])
    g = state[:, :, 2]
    v = (z[:, :, [3, 6]]-z[:, :, :1])/times-.5*g[:, :, None]*times
    noise = rng.normal(size=v.shape)
    rms2 = np.mean(rng.normal(size=(*v.shape, 64))**2, axis=-1)
    sigma = rng.uniform([.39, .06], [.55, .18], v.shape)
    a, b = np.moveaxis(sigma**2*rms2, -1, 0)
    e, l = np.moveaxis(v+sigma*noise, -1, 0)
    rank = np.stack([rng.permutation(BATCH) for _ in range(STEPS)]).ravel()
    k = rank % 2
    i = np.arange(n)
    va = v[i, k, 1] + np.random.default_rng(seed+100000).normal(0., .1, n)
    vb = v[i, k, 1] + np.random.default_rng(seed+200000).normal(0., .1, n)
    pos = z[:, :, :7] + np.random.default_rng(seed+300000).uniform(-.01, .01, (n, 2, 7))
    return Carrier(a,b,e,l[i,k],va,vb,rank,pos), z[:, :, 0]+g/2, z[:, :, 7]


def levels():
    x = np.clip(np.arange(STEPS)-7, 0, 4)*.15
    x[20:] = 0.
    return x


@dataclass
class Paid:
    indices: tuple
    ref_book: tuple
    pos_book: tuple
    refs: tuple
    positions: tuple


@dataclass
class Frame:
    a: np.ndarray
    b: np.ndarray
    early: np.ndarray
    key: np.ndarray
    late: np.ndarray
    old_refs: np.ndarray
    old_labels: np.ndarray
    paid: tuple


def frames(carrier, affected, case, ids, pairing_log=None):
    """Pre-book fixed ranks. Only the acquisition layer knows the injected case."""
    if case not in CASES or affected not in (0, 1):
        raise ValueError("invalid simulator branch")
    out = []
    for t, level in enumerate(levels()):
        sl = slice(t*BATCH, (t+1)*BATCH)
        rank = carrier.rank[sl]
        if not np.array_equal(np.sort(rank), np.arange(BATCH)):
            raise ValueError("invalid prepurchase permutation")
        k = rank % 2
        e, l = carrier.early[sl].copy(), carrier.late[sl].copy()
        if case == "early_down":
            e[:,affected] -= level
        late_shift = (level*(k == affected) if case not in ("clean","early_down")
                      else np.zeros(BATCH))
        l += late_shift
        bought, use_b = rank<32, (rank>=16)&(rank<32)
        old = np.where(bought, np.where(use_b,carrier.ref_b[sl],carrier.ref_a[sl])+late_shift,
                       np.nan)
        labels = np.where(bought, use_b.astype(int), -1)
        paid = []
        for side in (0, 1):
            selected = np.flatnonzero(k==side)
            r = rank[selected]
            # This schedule is independent of sensor values and never adapts to a miss.
            loc = tuple(int(np.flatnonzero(r==target)[0]) for target in (side,side+16))
            global_rows = selected[list(loc)]
            source_rows = global_rows[::-1] if case=="hidden_swap" else global_rows
            p = carrier.position[sl][source_rows,side,:].copy()
            if pairing_log is not None:
                pairing_log.append((side, int((source_rows!=global_rows).sum())))
            if case=="shared_drift" and side==affected:
                p += level*np.asarray(BASE)/60.
            rb, pb, rr, pr = [], [], [], []
            for j, (local, row) in enumerate(zip(loc,global_rows)):
                # Independent namespace per trial: opaque per-event tokens (no seed/side,
                # affected channel, batch number or cross-world pairing key).
                entity,event = (format(int(x),"016x") for x in ids.integers(
                    0, 2**63-1, size=2, dtype=np.int64))
                src = ("ordinary-A","ordinary-B")[j]
                rb.append(Booking(local,entity,event,src))
                pb.append(Booking(local,entity,event,"position"))
                rr.append(AnchorReceipt(entity,event,src,40,float(old[row])))
                if case=="missing":
                    pr.append(None)
                elif case=="late":
                    pr.append(AnchorReceipt(entity,event,"position",41,None))
                else:
                    got = event if case!="wrong_id" else "unbooked-"+event
                    # A real on-time payload with the wrong identity is not a missing packet.
                    reading = Reading("position",entity,got,"position",BASE,"m",.01,
                                      tuple(map(float,p[j])))
                    pr.append(AnchorReceipt(entity,got,"position",40,reading))
            paid.append(Paid(loc,tuple(rb),tuple(pb),tuple(rr),tuple(pr)))
        out.append(Frame(carrier.a[sl],carrier.b[sl],e,k,l,old,labels,tuple(paid)))
    return out


def ledger(f,side,arm):
    """Counts per side/batch, including purchases with no timely or usable value."""
    selected = f.key==side
    if arm in ARMS[:2]:
        ordinary = int(np.isfinite(f.old_refs[selected]).sum())
        pos = on = delivered = usable = released = 0
        ordinary_released = ordinary if arm=="old_A8_B8" else 0
    else:
        pair = f.paid[side]
        ordinary, pos = len(pair.refs), len(pair.pos_book)
        delivered = sum(r is not None for r in pair.positions)
        on = sum(r is not None and r.arrived==40 for r in pair.positions)
        usable = sum(r is not None and r.arrived==40 and
                     (r.entity,r.event,r.source,r.version)==(b.entity,b.event,b.source,b.version)
                     and r.value is not None for b,r in zip(pair.pos_book,pair.positions))
        released = usable if arm=="position_visible" else 0
        ordinary_released = ordinary if arm=="position_masked" else 0
    return dict(queries=int(selected.sum()), ordinary_bought=ordinary, ordinary_arrived=ordinary,
                ordinary_usable=ordinary, ordinary_released=ordinary_released,
                position_events_bought=pos, position_events_delivered=delivered,
                position_events_by_tick40=on, position_events_usable=usable,
                position_events_released=released, calibration_scalars=ordinary+7*pos)


def simulate(frames_,arm):
    corr = np.zeros((STEPS+1,2,2)); reasons = [["no_prior","no_prior"]]
    predictions,observed,ledgers = [],[],[]
    for t,f in enumerate(frames_):
        c=corr[t]
        prior=f.early-c[:,0]
        reply=f.late-c[f.key,1]
        predictions.append(revise(prior,f.a,f.b,f.key,reply,40))
        # No new position or velocity evidence is applied before the release clock.
        if not np.array_equal(revise(prior,f.a,f.b,f.key,None,39), prior):
            raise ValueError("pre-release update")
        reasons_here=[]; stats=[]
        if arm=="old_A8_B8":
            old=estimate_cross(f.early,f.key,f.late,f.old_refs,f.old_labels)
            corr[t+1]=old.correction
        for side in (0,1):
            k=f.key==side
            e,l=f.early[k,side],f.late[k]
            pair=f.paid[side]
            if arm=="no_repair":
                reason,q="no_repair",None
            elif arm=="old_A8_B8":
                reason,q=old.reason[side],None
            else:
                pos=arm=="position_visible"
                result=estimate_anchor(e,l,pair.pos_book if pos else pair.ref_book,
                                       pair.positions if pos else pair.refs,
                                       kind="position" if pos else "reference",now_tick=40)
                corr[t+1,side]=result.correction
                reason,q=result.reason,result.q
            reasons_here.append(reason); stats.append(q)
        reasons.append(reasons_here); observed.append(stats)
        ledgers.append([ledger(f,s,arm) for s in (0,1)])
    return np.concatenate(predictions),corr,reasons,observed,ledgers


def audit(frames_,side):
    """Evaluator alone recomputes lawful contrasts; no hidden score enters a policy."""
    rows=[]
    for f in frames_:
        k=f.key==side
        e,l=f.early[k,side],f.late[k]
        d=float((l-e).mean())
        lanes=[(f.key==side)&(f.old_labels==j) for j in (0,1)]
        assert l.size==64 and all(v.sum()==8 for v in lanes)
        la,lb=(float((f.late[v]-f.old_refs[v]).mean()) for v in lanes)
        pair=f.paid[side]
        mid=(e[list(pair.indices)]+l[list(pair.indices)])/2
        qr=float(np.mean(mid-[r.value for r in pair.refs]))
        qp=None
        if ledger(f,side,"position_visible")["position_events_usable"]==2:
            vv=np.array([r.value.values for r in pair.positions])
            p=(-3*vv[:,0]+4*vv[:,3]-vv[:,6])/.5
            qp=float(np.mean(mid-p))
        rows.append([d,la,lb,qr,qp])
    return rows


def score(sim,offset,truth,side,target):
    pred,corr,reasons,obs,ledgers=sim
    costs=[]; counts=[]
    for pair in ledgers:
        assert len(pair)==2 and all(c["queries"]==64 and c["calibration_scalars"]==16
                                    for c in pair)
        costs.append(COST*sum(c["queries"]+c["calibration_scalars"] for c in pair)/BATCH)
        counts.append(pair[side])
    fee=np.asarray(costs)
    if not np.all(fee==.125): raise ValueError("incompatible purchase budget")
    mse=((offset+pred-truth)**2).reshape(STEPS,BATCH,2).mean(axis=1)
    c=corr[:-1,side]
    rs=np.asarray(reasons,dtype=object)[:-1,side]
    nonzero=(c!=0).any(axis=1)
    good=nonzero&(np.sign(c)==np.asarray(target)).all(axis=1)
    wrong=nonzero&~good
    deferred=~np.isin(rs,("apply","apply_early","apply_late","supported_zero","no_prior","no_repair"))
    first=np.flatnonzero(good[8:20])
    row=dict(applied=c.tolist(),reason=rs.tolist(),reviewed_reasons=dict(Counter(
                str(x[side]) for x in reasons[1:])),reviewed_q=[a[side] for a in obs],
             ledger_per_batch=counts,other_ledger_totals={k:sum(pair[1-side][k] for pair in ledgers)
                 for k in ledgers[0][1-side]},other_ledger_constant=all(
                     pair[1-side]==ledgers[0][1-side] for pair in ledgers),stable_correct=int(good[12:20].sum()),
             stable_wrong=int(wrong[12:20].sum()),stable_deferred=int(deferred[12:20].sum()),
             stable_supported_zero=int((rs[12:20]=="supported_zero").sum()),
             first_correct_delay_from_batch9=int(first[0]) if len(first) else None)
    for name,(a,b) in WINDOWS.items():
        e=mse[a:b].mean(axis=0); f=float(fee[a:b].mean())
        row[name]=dict(cost=float(e.sum()+f),fees_per_pair=f,target_mse=float(e[side]),
                       other_mse=float(e[1-side]))
        if all(s=="no_repair" for s in rs[1:]):
            row[name]["no_calibration_fee_cost"]=float(e.sum()+COST)
    return row


def one(frames_,offset,truth,side,target):
    stats=audit(frames_,side)
    results={n:simulate(frames_,n) for n in ARMS}
    rows={n:score(v,offset,truth,side,target) for n,v in results.items()}
    for j,n in ((3,"position_masked"),(4,"position_visible")):
        for actual,raw in zip(rows[n]["reviewed_q"],stats):
            if (actual is None)!=(raw[j] is None) or actual is not None and abs(actual-raw[j])>1e-12:
                raise ValueError("same-event or availability invariant violated")
    return dict(arms=rows,statistics=stats)


def _max(x):
    return float(np.max(np.abs(x)))


def compare(group,side):
    g=lambda n:group[f"{side}_{n}"]
    st=lambda n:np.array(g(n)["statistics"],dtype=float)
    r=lambda name,arm:g(name)["arms"][arm]
    ed,lc,dr="early_down","late_common","shared_drift"
    stats={"old_D_LA_LB_error":_max(st(lc)[:,:3]-st(ed)[:,:3]),
           "position_q_delta_error":_max(st(lc)[:,4]-st(ed)[:,4]-levels()),
           "shared_drift_q_error":_max(st(dr)[:,4]-st(ed)[:,4]),
           "shared_drift_D_error":_max(st(dr)[:,0]-st(ed)[:,0]),
           "hidden_swap_q_change":_max(st("hidden_swap")[:,4]-st(lc)[:,4])}
    def same(a,b,arm):
        x,y=r(a,arm),r(b,arm)
        return (x["reason"]==y["reason"] and _max(np.asarray(x["applied"])-y["applied"])<=1e-12)
    controls={"statistics_match":all(v<=1e-12 for k,v in stats.items() if k!="hidden_swap_q_change"),
              "shared_drift_same_actions":same(dr,ed,"position_visible"),
              "masked_position_invariant":all(same(n,lc,"position_masked")
                                               for n in ("shared_drift",*BAD,"hidden_swap")),
              "invalid_all_zero_paid":all(
                  all(v==0 for pair in r(n,"position_visible")["applied"] for v in pair) and
                  r(n,"position_visible")["reviewed_reasons"]=={why:STEPS} and
                  all(x["calibration_scalars"]==16 and x["position_events_usable"]==0 for x in
                      r(n,"position_visible")["ledger_per_batch"])
                  for n,why in zip(BAD,("missing","late","mismatch")))}
    pos="position_visible"
    groups={n:{"correct":r(n,pos)["stable_correct"]>=5,"wrong":r(n,pos)["stable_wrong"]<=1}
            for n in (ed,lc)}
    means={arm:sum(r(n,arm)["stable"]["cost"] for n in (ed,lc))/2 for arm in ARMS}
    normal={n:r(n,pos)["all"]["other_mse"]-r(n,"no_repair")["all"]["other_mse"] for n in CASES}
    quality={"clean":r("clean",pos)["all"]["cost"]<=r("clean","no_repair")["all"]["cost"]+.01,
             "normal_side":all(normal[n]<=.01 for n in ("clean",ed,lc)),
             "lower_than_no_repair":means[pos]<means["no_repair"],
             "lower_than_masked":means[pos]<means["position_masked"]}
    return dict(structural_errors=stats,structural_checks=controls,positive_cases=groups,
                positive_cost_checks=quality,stable_equal_weight_means=means,
                all_case_normal_side_mse_delta=normal,all_case_normal_within_limit=all(x<=.01 for x in normal.values()),
                hidden_swap_same_aggregate_actions=same("hidden_swap",lc,pos),
                hidden_mislabeled_position_events_per_side=g("hidden_swap")["evaluator_mislabeled_events_by_side"],
                structural_passed=all(controls.values()),
                utility_passed=all(quality.values()) and all(all(v.values()) for v in groups.values()))


def trial(folder,seed,ids):
    raw,offset,truth=sample(folder,seed)
    groups={}
    for side in (0,1):
        for name in CASES:
            target=(0,0) if name=="clean" else ((-1,0) if name=="early_down" else (0,1))
            log=[]
            frame=frames(raw,side,name,ids,log)
            entry=one(frame,offset,truth,side,target)
            entry["evaluator_mislabeled_events_by_side"]=[sum(n for s,n in log if s==j) for j in (0,1)]
            groups[f"{side}_{name}"]=entry
    return dict(seed=seed,groups=groups,comparisons=[compare(groups,s) for s in (0,1)])


def run(folder):
    if {p.name for p in folder.iterdir()}!={"tracks"}:
        raise ValueError("fresh native tracks-only directory required; report not overwritten")
    proto=Path("docs/R4Z_PROTOCOL.md")
    if digest(proto)!=PROTOCOL: raise ValueError("frozen R4z protocol differs")
    src={p:digest(Path(p)) for p in FILES}
    start=perf_counter()
    ids=np.random.default_rng(670073)  # only public opaque tokens; not simulation draws
    rows=[trial(folder,seed,ids) for seed in SEEDS]
    evidence=dict(protocol_sha256=PROTOCOL,preregistration_commit="1740da8f507ada0c7805313def0cbf7b70b1a712",
        baseline="bc385fe",sources=src,seeds=list(SEEDS),ticks=list(BASE),rows=rows,
        structural_passed=all(c["structural_passed"] for row in rows for c in row["comparisons"]),
        utility_passed=all(c["utility_passed"] for row in rows for c in row["comparisons"]),
        numpy=np.__version__,seconds=perf_counter()-start,rss_kib=resource.getrusage(0).ru_maxrss)
    if digest(proto)!=PROTOCOL or any(digest(Path(p))!=h for p,h in src.items()):
        raise ValueError("source changed during confirmation")
    publish(folder/"report.json",evidence)
    print("structural_passed",evidence["structural_passed"],"utility_passed",evidence["utility_passed"])


if __name__=="__main__":
    run(Path(sys.argv[1]))
