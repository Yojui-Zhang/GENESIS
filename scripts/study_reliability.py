"""R4e. Check context before fusing a delayed height with current speed."""
from pathlib import Path
import sys

import numpy as np

from genesis_lite.futures import PATHS, attributed_bounds, sensor_bounds
from scripts.study_sensor import run, samples, score


def delayed_heights(seed, tracks):
    native = tracks[..., -3]
    a = np.array([-4., 4.])[:, None]
    half = native[:, :, PATHS.index(60), None]-.25*a*np.array([(17/60)**2, 0.])
    # T57 precedes the end of the last negative pulse by one tick.
    pulses = np.array([4., -4., 12., -12.])
    extra = native[:, :, PATHS.index(40), None]+np.r_[40.5*pulses, 0., 0.]/3600
    altitude = np.concatenate((native, half, extra), axis=2)
    return (altitude+np.random.default_rng([seed, 4]).uniform(-.01, .01, (len(tracks), 1, 1))).ravel()


def trial(seed, tracks):
    _, now, speed, truth = samples(seed, tracks)
    late = delayed_heights(seed, tracks)
    v = speed[:, [0, 1, -1]]
    # Synthetic opaque branch IDs are used only for equality, never as model inputs.
    ids = np.arange(truth.size)
    entity, branch = divmod(ids, 2*truth.shape[1])
    ctx = np.column_stack((entity+1, branch+1, np.ones_like(ids)))
    swap = np.roll(ids, 2*truth.shape[1])
    wrong_branch = np.roll(ids.reshape(len(tracks), -1), 1, axis=1).ravel()

    def fuse(z, tick=57, src=ctx, limit=12.):
        return attributed_bounds(z, v, expected=ctx, observed=src, tick=tick, limit=limit)

    arms = dict(sync=fuse(now, 58), compensated=fuse(late), hidden_time=fuse(late, 58),
                hidden_entity=fuse(late[swap]), strict=sensor_bounds(late, *v.T, tick=57, limit=12.))
    np.testing.assert_array_equal(arms["sync"], sensor_bounds(now, *v.T, tick=58, limit=12.))
    reject = {}
    for name, (lo, hi) in dict(entity=fuse(late[swap], src=ctx[swap]),
                                branch=fuse(late[wrong_branch], src=ctx[wrong_branch]),
                                revision=fuse(late, src=ctx+[0, 0, 1]),
                                stale=fuse(late, 56), missing=fuse(np.full_like(late, np.nan)),
                                unknown=fuse(late, limit=None)).items():
        reject[name] = int((np.isneginf(lo) & np.isposinf(hi)).sum())
    valid = all(n == truth.size for n in reject.values())
    case = ids % truth.shape[1]
    n = len(PATHS)
    groups = {}
    for name, mask in (("native", case < n), ("half", (case >= n) & (case < n+2)),
                       ("pulse4", (case >= n+2) & (case < n+4)),
                       ("pulse12", (case >= n+4) & (case < n+6)), ("outside", case >= n+6)):
        groups[name] = {k: score(l[mask], h[mask], truth.ravel()[mask]) for k, (l, h) in arms.items()}
        if name != "outside":
            a, b = groups[name]["sync"], groups[name]["compensated"]
            valid &= not (a["wrong"] or b["wrong"] or a["misses"] or b["misses"])
            valid &= 2*b["near_answers"] >= b["near"] > 0
            valid &= 10*(a["near_answers"]-b["near_answers"]) <= b["near"]
    return dict(seed=seed, groups=groups, negative_rows=truth.size, rejected=reject, valid=valid)


if __name__ == "__main__":
    run(Path(sys.argv[1]), study=trial, first=5201, mode="--reliability", protocol="bf8c1ef")
