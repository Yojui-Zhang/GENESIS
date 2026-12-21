"""R4b offline only. Unique within a library never implies a confirmed cause."""
from pathlib import Path
import resource
import sys
from time import perf_counter

import numpy as np

from genesis_lite.futures import CLOCK, PATHS, STOPS, forecast, identify
from genesis_lite.io import digest
from scripts.r1b.data import publish
from scripts.study_delays import TICKS
from scripts.study_futures import generate, summary
from scripts.study_noise import initial


def score(pair, y, labels):
    lo, hi = pair
    keep = np.isfinite(lo)
    if (not np.array_equal(keep, np.isfinite(hi)) or np.isinf(lo).any()
            or np.isinf(hi).any() or np.any(lo > hi)):
        raise ValueError("invalid bounds")
    counts = keep.sum(1)
    single = counts == 1
    truth = np.arange(lo.shape[1]) == labels[:, None]
    covered = (truth & (lo <= y[:, None]+1e-9) & (hi >= y[:, None]-1e-9)).any(1)
    return dict(**summary(lo, hi, y), single=int(single.sum()), ambiguous=int((counts > 1).sum()),
                wrong_single=int((single & ~(truth & keep).any(1)).sum()),
                true_path_hits=int(covered.sum()))


def observations(seed, tracks):
    n = len(tracks)
    z = tracks[:, :, 0, :7]+np.random.default_rng([seed, 2]).uniform(-.01, .01, (n, 1, 7))
    v = tracks[..., [7+TICKS.index(t) for t in CLOCK]]
    y = tracks[..., -1]
    # Independent stress cases: halve the action from tick 40 or 59.
    a = np.array([-4., 4.])[:, None]
    dt = np.maximum(np.array(CLOCK)-np.array([[40], [59]]), 0)/60
    base = STOPS.index(60)
    halves = v[:, :, base, None, :]-.5*a[..., None]*dt
    outcomes = y[:, :, base, None]-.25*a*(np.array([20, 1])/60)**2
    y = np.concatenate((y, outcomes), axis=2).reshape(2*n, -1)
    v = np.concatenate((v, halves), axis=2)
    v += np.random.default_rng([seed, 3]).uniform(-.005, .005, (n, 1, 1, len(CLOCK)))
    v = v.reshape(*y.shape, len(CLOCK))
    np.testing.assert_array_equal(v[:, :, :4], np.broadcast_to(v[:, :1, :4], v[:, :, :4].shape))
    z = z.reshape(2*n, 7)
    return z, v, y


def trial(seed, tracks):
    z, v, y = observations(seed, tracks)
    change = identify(z, v[:, 0, :4])
    args = (np.repeat(z[:, -1], y.shape[1]), np.repeat(change, y.shape[1]), v.reshape(-1, len(CLOCK)))
    pair = forecast(*args, reversals=True)
    old = tuple(x[:, :len(STOPS)] for x in pair)
    np.testing.assert_array_equal(old, forecast(*args))
    i, j = PATHS.index(50), PATHS.index(-54)
    np.testing.assert_allclose(v[:, i], v[:, j], atol=1e-12, rtol=0)
    for arr in pair:
        grid = arr.reshape(*y.shape, -1)
        np.testing.assert_allclose(grid[:, i], grid[:, j], atol=1e-12, rtol=0)
        if not np.isfinite(grid[:, [i, j]][:, :, [i, j]]).all():
            raise ValueError("lost indistinguishable cause")
    labels = np.tile(np.arange(y.shape[1]), len(y))
    reject = (np.full((y.size, 1), np.nan),)*2
    result = {}
    for name, arm in (("old", old), ("reject", reject), ("expanded", pair)):
        result[name] = {}
        for group, mask in (("inside", labels < len(PATHS)), ("half40", labels == len(PATHS)),
                            ("half59", labels == len(PATHS)+1)):
            result[name][group] = score(tuple(x[mask] for x in arm), y.ravel()[mask], labels[mask])
    r = result["expanded"]["inside"]
    valid = (r["true_path_hits"] == r["n"] and not r["wrong_single"]
             and r["single"] >= .6*r["n"] and r["mean_width_m"] <= .05)
    return dict(seed=seed, arms=result, valid=bool(valid))


def run(folder):
    start = perf_counter()
    if {p.name for p in folder.iterdir()} != {"tracks"}:
        raise ValueError("fresh tracks directory required")
    splits = [(s+i, k) for s in (4901, 4911, 4921) for i, k in enumerate(("confirm", "extrapolate"))]
    states = np.vstack([initial({k: (s, 32)}) for s, k in splits])
    prior = [initial({k: (s-d, 128 if d == 100 else 256)})
             for s, k in splits for d in range(100, 501, 100)]
    prior += [initial(dict(train=(s, 1024), validation=(s+1, 512), extrapolate=(s+2, 512),
                           confirm=(s+3, 512))) for s in (4301, 4311, 4321)]
    all_states = np.vstack([states, *prior])
    if len(np.unique(all_states, axis=0)) != len(all_states):
        raise ValueError("trajectory overlap")
    native = generate(folder, states, mode="--delays", cases=PATHS, clock=TICKS)
    rows = [dict(split=k, **trial(s, batch))
            for (s, k), batch in zip(splits, np.split(native, len(splits)))]
    paths = ["scripts/study_ambiguity.py", "scripts/study_delays.py", "scripts/study_futures.py",
             "scripts/study_noise.py", "scripts/test_phase4.sh", "genesis_lite/velocity.py",
             "genesis_lite/futures.py", "genesis_lite/mechanisms.py", "tests/world_tracks.cpp",
             "native/world/history.hpp"]
    report = dict(protocol="db9768b", rows=rows, valid=all(r["valid"] for r in rows),
                  usage="offline only; unmodelled action always possible", numpy=np.__version__,
                  seconds=perf_counter()-start, rss_kib=resource.getrusage(0).ru_maxrss,
                  sources={p: digest(Path(p)) for p in paths}, tracks=digest(folder/"tracks"))
    publish(folder/"report.json", report)
    print(report["valid"])


if __name__ == "__main__":
    run(Path(sys.argv[1]))
