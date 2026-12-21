"""R4d independent T58 altitude. Only the scorer uses T60 or selects near cases."""
from pathlib import Path
import resource
import sys
from time import perf_counter

import numpy as np

from genesis_lite.futures import PATHS, height_bounds, sensor_bounds
from genesis_lite.io import digest, publish
from scripts.study_ambiguity import observations
from scripts.study_delays import TICKS
from scripts.study_futures import generate
from scripts.study_noise import initial

GRID = np.arange(-400, 201)/20


def score(lo, hi, y):
    if not (np.isfinite(y).all() and np.all(lo <= hi)):
        raise ValueError("invalid score input")
    truth = y[:, None]
    near = abs(truth-GRID) <= .05
    above = lo[:, None] > GRID
    below = hi[:, None] < GRID
    errors = (above & (truth <= GRID)) | (below & (truth >= GRID))
    answers = above | below
    return dict(rows=len(y), misses=int(((lo > y+1e-9) | (hi < y-1e-9)).sum()),
                total=answers.size, answered=int(answers.sum()), wrong=int(errors.sum()),
                near=int(near.sum()), near_answers=int((answers & near).sum()),
                near_wrong=int((errors & near).sum()))


def samples(seed, tracks):
    z, speed, y = observations(seed, tracks)
    base = PATHS.index(40)
    # Independent native T58 samples, then analytic half-actions and hidden pulses.
    native = tracks[..., -2]
    a = np.array([-4., 4.])[:, None]
    half = native[:, :, PATHS.index(60), None]-.25*a*np.array([(18/60)**2, 0.])
    pulses = np.array([4., -4., 12., -12.])
    extra = native[:, :, base, None]+np.r_[41*pulses, 0., 0.]/3600
    altitude = np.concatenate((native, half, extra), axis=2)
    altitude += np.random.default_rng([seed, 4]).uniform(-.01, .01, (len(tracks), 1, 1))
    speed = np.concatenate((speed, np.repeat(speed[:, base:base+1], 6, axis=1)), axis=1)
    delta = np.r_[43*pulses, 120., -120.]/3600
    truth = np.column_stack((y, y[:, base, None]+delta))
    return np.repeat(z[:, -1], truth.shape[1]), altitude.ravel(), speed.reshape(-1, 7), truth


def trial(seed, tracks):
    z, sensor, v, y = samples(seed, tracks)
    center, _, tight = height_bounds(z, v)
    lo, hi = sensor_bounds(sensor, v[:, 0], v[:, 1], v[:, -1], tick=58, limit=12.)
    point = (lo+hi)/2
    reject = np.full_like(point, np.inf)
    arms = dict(sensor=(lo, hi), point=(point, point), reject=(-reject, reject),
                r4c=(center-tight, center+tight))
    case = np.tile(np.arange(y.shape[1]), len(y))
    n = len(PATHS)
    groups = {}
    for name, mask in (("native", case < n), ("half", (case >= n) & (case < n+2)),
                       ("pulse4", (case >= n+2) & (case < n+4)),
                       ("pulse12", (case >= n+4) & (case < n+6)), ("outside", case >= n+6)):
        groups[name] = {k: score(l[mask], h[mask], y.ravel()[mask]) for k, (l, h) in arms.items()}
    r = groups["native"]
    valid = 10*(r["sensor"]["near_answers"]-r["r4c"]["near_answers"]) >= r["sensor"]["near"]
    for name in ("native", "half", "pulse4", "pulse12"):
        row = groups[name]["sensor"]
        valid &= row["misses"] == row["wrong"] == 0 and 2*row["near_answers"] >= row["near"] > 0
    return dict(seed=seed, groups=groups, valid=valid)


def run(folder, *, study=trial, first=5101, mode="--sensor", protocol="6d02ea4"):
    """Shared native trajectory and lineage checks for the paired sensor studies."""
    start = perf_counter()
    if {p.name for p in folder.iterdir()} != {"tracks"}:
        raise ValueError("fresh tracks directory required")
    splits = [(s+i, k) for s in range(first, first+30, 10) for i, k in enumerate(("confirm", "extrapolate"))]
    states = np.vstack([initial({k: (s, 32)}) for s, k in splits])
    prior = [initial({k: (s-first+base, 32 if base >= 4901 else 128 if base == 4801 else 256)})
             for s, k in splits for base in range(4401, first, 100)]
    prior += [initial(dict(train=(s, 1024), validation=(s+1, 512), extrapolate=(s+2, 512),
                           confirm=(s+3, 512))) for s in (4301, 4311, 4321)]
    all_states = np.vstack([states, *prior])
    if len(np.unique(all_states, axis=0)) != len(all_states):
        raise ValueError("trajectory overlap")
    native = generate(folder, states, mode=mode, cases=PATHS, clock=TICKS)
    rows = [dict(split=k, **study(s, batch))
            for (s, k), batch in zip(splits, np.split(native, len(splits)))]
    paths = ["scripts/study_sensor.py", "scripts/study_ambiguity.py", "scripts/study_delays.py",
             "scripts/study_futures.py", "scripts/study_noise.py", "scripts/test_phase4.sh",
             "genesis_lite/velocity.py", "genesis_lite/futures.py", "genesis_lite/uncertainty.py",
             "genesis_lite/mechanisms.py", "tests/world_tracks.cpp", "native/world/gravity.hpp"]
    if mode == "--reliability":
        paths.append("scripts/study_reliability.py")
    report = dict(protocol=protocol, rows=rows, valid=all(r["valid"] for r in rows),
                  usage="offline only; external action bound required", numpy=np.__version__,
                  seconds=perf_counter()-start, rss_kib=resource.getrusage(0).ru_maxrss,
                  sources={p: digest(Path(p)) for p in paths}, tracks=digest(folder/"tracks"))
    publish(folder/"report.json", report)
    print(report["valid"], digest_rows(report))


def digest_rows(report):
    import hashlib
    import json
    return hashlib.sha256(json.dumps([report["sources"], report["rows"]], sort_keys=True).encode()).hexdigest()


if __name__ == "__main__":
    run(Path(sys.argv[1]))
