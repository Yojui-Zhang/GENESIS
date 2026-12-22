"""C8 paired observation study; hidden labels are visible only to the scorer."""
import io
from pathlib import Path
import resource
import subprocess
import sys
from time import perf_counter

import numpy as np

from genesis_lite.io import digest, publish
from genesis_lite.world.identity_belief import belief, decide, location_odds

SIGMA = .05
SEEDS = (79001, 79011, 79021)


def trajectories(folder, rng, n):
    pairs = rng.uniform([1., -2., -15.], [4., 2., -3.], (n, 2, 3))
    pairs[:, 1, 2] = pairs[:, 0, 2]
    buf = io.StringIO()
    np.savetxt(buf, pairs.reshape(-1, 3), header=str(2*n), comments="")
    raw = subprocess.check_output([folder/"tracks"], input=buf.getvalue().encode(), timeout=30)
    z = np.loadtxt(io.BytesIO(raw)).reshape(n, 2, 8)
    t = np.r_[np.arange(7)/12, 1.]
    expected = pairs @ np.stack((np.ones_like(t), t, .5*t*t))
    np.testing.assert_allclose(z, expected, atol=1e-12, rtol=0)
    return z[:, :, [0, 6, 7]].transpose(0, 2, 1)


def observe(z, rng):
    x = z+rng.normal(0., SIGMA, z.shape)
    correct_order = rng.random(len(z)) < .5
    x[~correct_order, 2] = x[~correct_order, 2, ::-1]
    cue = correct_order ^ (rng.random(len(z)) < .1)
    return x, correct_order, cue


def score(p, y):
    if not len(p) or p.shape != y.shape:
        raise ValueError("empty or mismatched scores")
    # Binary calibration of P(first detection belongs to track zero).
    bins = np.minimum((10*p).astype(int), 9)
    ece = np.abs(np.bincount(bins, weights=p-y, minlength=10)).sum()/len(y)
    row = dict(n=len(y), brier=float(np.mean((p-y)**2)), ece=float(ece))
    sure = np.maximum(p, 1-p) >= .9
    row.update(high=int(sure.sum()), high_wrong=int((sure & ((p > .5) != y)).sum()))
    for cost in (.05, .2, .4):
        pred = decide(p, cost)
        answered = pred != -1
        wrong = int((answered & (pred != y)).sum())
        row[str(cost)] = dict(answered=int(answered.sum()), wrong=wrong,
                              loss=float((wrong+cost*(~answered).sum())/len(y)))
    return row


def changes(before, after, y):
    a, b = decide(before), decide(after)
    wrong = (a != -1) & (a != y)
    right = a == y
    return dict(n=len(y), wrong_before=int(wrong.sum()), right_before=int(right.sum()),
                corrected=int((wrong & (b == y)).sum()),
                misled=int((right & (b != -1) & (b != y)).sum()),
                wrong_to_unknown=int((wrong & (b == -1)).sum()),
                right_to_unknown=int((right & (b == -1)).sum()),
                unknown_to_wrong=int(((a == -1) & (b != -1) & (b != y)).sum()),
                unknown_to_right=int(((a == -1) & (b == y)).sum()))


def qualifies(groups, swap):
    for k in ("all", "cross"):
        r = groups[k]["fused"]
        if not (r["n"] >= 300 and r["brier"] < .12 and r["ece"] <= .05
                and r["0.2"]["answered"] >= .7*r["n"] and r["0.2"]["loss"] < .15):
            return False
    loss = {k: r["0.2"]["loss"] for k, r in groups["all"].items()}
    return (loss["fused"] < loss["cue"] and loss["fused"] <= loss["motion"]
            and swap["unknown"]["0.2"]["answered"] == 0 and swap["updated"]["0.2"]["loss"] < .15)


def trial(folder, seed, n=2048):
    rng = np.random.default_rng(seed)
    z = trajectories(folder, rng, n)
    x, truth, cue = observe(z, rng)
    motion = location_odds(x, SIGMA, mode="motion")
    neutral = location_odds(x, SIGMA, mode="unknown")
    arms = dict(unknown=belief(neutral), last=belief(location_odds(x, SIGMA, mode="last")),
                motion=belief(motion), cue=belief(neutral, cue), fused=belief(motion, cue))
    diff = z[:, :, 0]-z[:, :, 1]
    cross = diff[:, 1]*diff[:, 2] < 0
    groups, updates = {}, {}
    for name, keep in dict(all=np.ones(len(x), bool), cross=cross, separate=~cross,
                           misleading=cue != truth).items():
        groups[name] = {k: score(p[keep], truth[keep]) for k, p in arms.items()}
        updates[name] = changes(arms["motion"][keep], arms["fused"][keep], truth[keep])
    # Exactly the same positions under opposite assignments. The new cue is
    # paired with the same error draw, so it changes sign between branches.
    labels = np.r_[truth, ~truth]
    hints = np.r_[cue, ~cue]
    same = np.tile(motion, 2)
    no_prior = np.tile(neutral, 2)
    swap = dict(unknown=score(belief(no_prior), labels),
                updated=score(belief(no_prior, hints), labels),
                assumed_motion=score(belief(same), labels),
                assumed_fused=score(belief(same, hints), labels))
    return dict(seed=seed, groups=groups, updates=updates, swap=swap, passed=qualifies(groups, swap))


def run(folder, replicate=False):
    start = perf_counter()
    if {p.name for p in folder.iterdir()} != {"tracks"}:
        raise ValueError("fresh tracks directory required")
    seeds, n, protocol = ((80001, 80011, 80021), 4096, "679afc9") if replicate else (SEEDS, 2048, "501b4dc")
    rows = [trial(folder, s, n) for s in seeds]
    paths = ("scripts/test_phase4.sh", "tests/world_tracks.cpp", "native/world/gravity.hpp",
             "scripts/study_beliefs.py", "genesis_lite/world/identity_belief.py", "genesis_lite/io.py")
    report = dict(protocol=protocol, sources={p: digest(Path(p)) for p in paths},
                  rows=rows, passed=all(r["passed"] for r in rows), tracks=digest(folder/"tracks"),
                  numpy=np.__version__, seconds=perf_counter()-start, rss_kib=resource.getrusage(0).ru_maxrss)
    publish(folder/"report.json", report)
    print(report["passed"], report["rss_kib"], report["seconds"])


if __name__ == "__main__":
    if sys.argv[2:] not in ([], ["--replicate"]):
        raise SystemExit("expected folder [--replicate]")
    run(Path(sys.argv[1]), bool(sys.argv[2:]))
