"""Offline equal-budget detection. Only observed prefixes enter forecast()."""
from pathlib import Path
import resource
import sys
from time import perf_counter

import numpy as np

from genesis_lite.futures import CLOCK, STOPS, forecast, identify
from genesis_lite.io import digest
from scripts.r1b.data import publish
from scripts.study_futures import generate, summary
from scripts.study_noise import initial

ARMS = dict(base=CLOCK[4:], early=(39, 48, 58), late=(42, 53, 58))
TICKS = CLOCK[:4]+tuple(sorted(set().union(*ARMS.values())))
REVERSE = STOPS[:-1]
CASES = STOPS+tuple(-t for t in REVERSE)
N = len(STOPS)


def delays(first, end=58):
    """Zero denotes no alarm. A reversal can affect speed only after its tick."""
    onset = np.array(REVERSE)
    if (first.ndim != 2 or first.shape[1] != len(onset) or not len(first)
            or not np.isin(first, (0, *TICKS[4:])).all()
            or np.any((first != 0) & ((first <= onset) | (first > end)))):
        raise ValueError("invalid alarm")
    found = first != 0
    wait = np.maximum(np.where(found, first, end)-onset, 0)
    lag = wait[found]
    return dict(total=first.size, detected=int(found.sum()), no_read=int((onset >= end).sum()*len(first)),
                unresolved=int((~found & (onset < end)).sum()), mean_wait=float(wait.mean()),
                mean_lag=float(lag.mean()) if lag.size else None, worst=int(lag.max()) if lag.size else None,
                missed_by_onset=(~found).sum(0).tolist(),
                alarms={str(t): (first == t).sum(0).tolist() for t in TICKS[4:] if (first == t).any()})


def check(lo, hi, previous, tick, y):
    if (not np.array_equal(np.isfinite(lo), np.isfinite(hi)) or np.any(lo > hi)
            or np.isinf(lo).any() or np.isinf(hi).any()):
        raise ValueError("invalid interval")
    if previous is not None:
        a, b = previous
        if (np.any(np.isfinite(lo) & ~np.isfinite(a)) or np.any(lo < a-1e-9) or np.any(hi > b+1e-9)):
            raise ValueError("expanded")
    unseen = np.abs(CASES) >= tick
    for arr in (lo, hi):
        ref = arr[:, N-1:N]
        np.testing.assert_array_equal(arr[:, unseen], np.broadcast_to(ref, arr[:, unseen].shape))
    if not ((lo.diagonal(axis1=1, axis2=2) <= y[:, :N]+1e-9)
            & (hi.diagonal(axis1=1, axis2=2) >= y[:, :N]-1e-9)).all():
        raise ValueError("lost true path")


def score(pair, y):
    lo, hi = pair
    def group(s):
        return summary(lo[:, s].reshape(-1, N), hi[:, s].reshape(-1, N), y[:, s].ravel())
    return dict(inside=group(slice(N)), outside=group(slice(N, None)))


def trial(seed, native):
    # Each mother has the same sensor errors across directions and branches.
    noise = (len(native), 1, 1)
    z = native[:, :, -1, :7]+np.random.default_rng([seed, 2]).uniform(-.01, .01, (*noise[:2], 7))
    v = native[..., 7:-1]+np.random.default_rng([seed, 3]).uniform(-.005, .005, (*noise, len(TICKS)))
    z = z.reshape(-1, 7)
    v = v.reshape(len(z), len(CASES), -1)
    y = native[..., -1].reshape(len(z), -1)
    prefix = v[:, -1, :4]
    np.testing.assert_array_equal(v[:, :, :4], np.broadcast_to(prefix[:, None], v[:, :, :4].shape))
    change = identify(z, prefix)
    if not (change != 0).all():
        raise ValueError("unidentified prefix")
    common = tuple(np.broadcast_to(a[:, None], (*y.shape, N))
                   for a in forecast(z[:, -1], change, prefix))
    check(*common, None, 30, y)
    start = score(common, y)
    arms = {}
    for name, schedule in ARMS.items():
        previous, stages = common, {}
        first = np.zeros((len(z), len(REVERSE)), dtype=int)
        ticks = CLOCK[:4]
        for tick in schedule:
            ticks += (tick,)
            # Compute each distinct observed history once within a mother/direction.
            # No future label or unobserved measurement participates in the key.
            visible = v[..., [TICKS.index(t) for t in ticks]]
            key = np.column_stack((np.repeat(np.arange(len(z)), len(CASES)), visible.reshape(-1, len(ticks))))
            unique, inverse = np.unique(key, axis=0, return_inverse=True)
            ids = unique[:, 0].astype(int)
            result = forecast(z[ids, -1], change[ids], unique[:, 1:], ticks=ticks)
            pair = tuple(a[inverse.ravel()].reshape(*y.shape, N) for a in result)
            check(*pair, previous, tick, y)
            previous = pair
            empty = ~np.isfinite(pair[0][:, N:]).any(2)
            first[empty & (first == 0)] = tick
            stages[tick] = dict(**score(pair, y), evaluated=len(ids))
        ratio = stages[58]["inside"]["mean_width_m"]/start["inside"]["mean_width_m"]
        arms[name] = dict(stages=stages, ratio=ratio, delay=delays(first), valid=bool(ratio <= .2))
    return dict(seed=seed, prefix=start, arms=arms)


def qualifies(base, arm):
    a, b = base["delay"], arm["delay"]
    return bool(base["valid"] and arm["valid"] and b["mean_wait"] <= .9*a["mean_wait"]
                and np.all(np.array(b["missed_by_onset"]) <= a["missed_by_onset"])
                and arm["stages"][58]["inside"]["mean_width_m"] <= base["stages"][58]["inside"]["mean_width_m"])


def run(folder):
    start = perf_counter()
    if {p.name for p in folder.iterdir()} != {"tracks"}:
        raise ValueError("fresh tracks directory required")
    splits = [(s+i, split) for s in (4801, 4811, 4821)
              for i, split in enumerate(("confirm", "extrapolate"))]
    states = np.vstack([initial({split: (key, 128)}) for key, split in splits])
    prior = [initial({split: (key-shift, 256)}) for key, split in splits for shift in (100, 200, 300, 400)]
    prior += [initial(dict(train=(s, 1024), validation=(s+1, 512), extrapolate=(s+2, 512),
                           confirm=(s+3, 512))) for s in (4301, 4311, 4321)]
    all_states = np.vstack([states, *prior])
    if len(np.unique(all_states, axis=0)) != len(all_states):
        raise ValueError("trajectory overlap")
    native = generate(folder, states, mode="--delays", cases=CASES, clock=TICKS)
    rows = [dict(split=split, **trial(seed, part))
            for (seed, split), part in zip(splits, np.split(native, len(splits)))]
    paths = ["scripts/study_delays.py", "scripts/study_futures.py", "scripts/study_noise.py",
             "scripts/test_phase4.sh", "genesis_lite/velocity.py", "genesis_lite/futures.py",
             "genesis_lite/mechanisms.py", "tests/world_tracks.cpp", "native/world/history.hpp"]
    valid = all(a["valid"] for r in rows for a in r["arms"].values())
    eligible = {k: valid and all(qualifies(r["arms"]["base"], r["arms"][k]) for r in rows)
                for k in ("early", "late")}
    report = dict(protocol="abfac95", rows=rows, valid=valid, eligible=eligible, arms=ARMS,
                  onset_ticks=REVERSE, usage="synthetic offline only", numpy=np.__version__,
                  seconds=perf_counter()-start, rss_kib=resource.getrusage(0).ru_maxrss,
                  sources={p: digest(Path(p)) for p in paths}, tracks=digest(folder/"tracks"))
    publish(folder/"report.json", report)
    print(valid, eligible)


if __name__ == "__main__":
    run(Path(sys.argv[1]))
