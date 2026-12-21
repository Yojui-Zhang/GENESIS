"""R4c. Only the scorer sees the outcomes and the presence of hidden pulses."""
from pathlib import Path
import resource
import sys
from time import perf_counter

import numpy as np

from genesis_lite.futures import PATHS, forecast, height_bounds, identify
from genesis_lite.io import digest
from scripts.r1b.data import publish
from scripts.study_ambiguity import observations
from scripts.study_delays import TICKS
from scripts.study_futures import generate
from scripts.study_noise import initial


def evaluate(lo, hi, y, thresholds):
    if np.isnan(lo).any() or np.isnan(hi).any() or np.any(lo > hi):
        raise ValueError("invalid interval")
    active = np.isfinite(lo) & np.isfinite(hi)
    above = lo[:, None] > thresholds
    below = hi[:, None] < thresholds
    errors = (above & (y[:, None] <= thresholds)) | (below & (y[:, None] >= thresholds))
    return dict(rows=len(y), total=thresholds.size, answered=int((above | below).sum()),
                wrong=int(errors.sum()), abstain_rows=int((~active).sum()),
                misses=int(((lo > y+1e-9) | (hi < y-1e-9)).sum()),
                width_m=float((hi[active]-lo[active]).mean()) if active.any() else None)


def trial(seed, tracks):
    z, v, y = observations(seed, tracks)
    # A symmetric pulse adds A*h²/4 displacement, zero terminal speed change.
    # Reuse the exact same decisions as T40 withdrawal for all four pulses.
    delta = np.array([4, -4, 12, -12])*((10**2+8**2)/4+2**2/2)/60**2
    base = PATHS.index(40)
    truth = np.column_stack((y, y[:, base, None]+delta))
    ids = np.arange(y.size).reshape(y.shape)
    index = np.column_stack((ids, np.repeat(ids[:, base, None], 4, axis=1))).ravel()
    speed = v.reshape(-1, v.shape[-1])
    height = np.repeat(z[:, -1], y.shape[1])
    center, loose, tight = height_bounds(height, speed)
    if not np.isfinite(tight).all() or (tight > loose).any():
        raise ValueError("lost feasible measurements or expanded bounds")
    change = np.repeat(identify(z, v[:, 0, :4]), y.shape[1])
    a, b = forecast(height, change, speed, reversals=True)
    count = np.isfinite(a).sum(1)
    low = np.where(count, np.min(a, axis=1, where=np.isfinite(a), initial=np.inf), -np.inf)
    high = np.where(count, np.max(b, axis=1, where=np.isfinite(b), initial=-np.inf), np.inf)
    thresholds = center[:, None]+np.array([-.1, -.05, -.025, .025, .05, .1])
    arms = dict(reject=(np.full_like(center, -np.inf), np.full_like(center, np.inf)),
                point=(center, center), library=(low, high),
                loose=(center-loose, center+loose), tight=(center-tight, center+tight))
    case = np.tile(np.arange(truth.shape[1]), len(y))
    n = len(PATHS)
    masks = dict(native=case < n, half=(case >= n) & (case < n+2),
                 pulse=(case >= n+2) & (case < n+4), outside=case >= n+4,
                 ambiguous=(case < n) & (count[index] > 1))
    groups = {}
    for name, mask in masks.items():
        i = index[mask]
        groups[name] = {k: evaluate(l[i], h[i], truth.ravel()[mask], thresholds[i])
                        for k, (l, h) in arms.items()}
    native = groups["native"]
    ratio = native["tight"]["width_m"]/native["loose"]["width_m"]
    valid = ratio <= .9
    for key in ("native", "half", "pulse", "ambiguous"):
        r = groups[key]["tight"]
        valid &= not (r["misses"] or r["wrong"]) and 3*r["answered"] >= r["total"]
    return dict(seed=seed, groups=groups, ratio=ratio, valid=valid)


def run(folder):
    start = perf_counter()
    if {p.name for p in folder.iterdir()} != {"tracks"}:
        raise ValueError("fresh tracks directory required")
    splits = [(s+i, k) for s in (5001, 5011, 5021) for i, k in enumerate(("confirm", "extrapolate"))]
    states = np.vstack([initial({k: (s, 32)}) for s, k in splits])
    prior = [initial({k: (s-d, 32 if d == 100 else 128 if d == 200 else 256)})
             for s, k in splits for d in range(100, 601, 100)]
    prior += [initial(dict(train=(s, 1024), validation=(s+1, 512), extrapolate=(s+2, 512),
                           confirm=(s+3, 512))) for s in (4301, 4311, 4321)]
    all_states = np.vstack([states, *prior])
    if len(np.unique(all_states, axis=0)) != len(all_states):
        raise ValueError("trajectory overlap")
    native = generate(folder, states, mode="--delays", cases=PATHS, clock=TICKS)
    rows = [dict(split=k, **trial(s, batch))
            for (s, k), batch in zip(splits, np.split(native, len(splits)))]
    paths = ["scripts/study_decisions.py", "genesis_lite/uncertainty.py", "scripts/study_ambiguity.py", "scripts/study_delays.py", "scripts/study_futures.py",
             "scripts/study_noise.py", "scripts/test_phase4.sh", "genesis_lite/velocity.py",
             "genesis_lite/futures.py", "genesis_lite/mechanisms.py", "tests/world_tracks.cpp",
             "native/world/history.hpp"]
    report = dict(protocol="1e99c23", rows=rows, valid=all(r["valid"] for r in rows),
                  usage="offline only; unmodelled action always possible", numpy=np.__version__,
                  seconds=perf_counter()-start, rss_kib=resource.getrusage(0).ru_maxrss,
                  sources={p: digest(Path(p)) for p in paths}, tracks=digest(folder/"tracks"))
    publish(folder/"report.json", report)
    print(report["valid"])


if __name__ == "__main__":
    run(Path(sys.argv[1]))
