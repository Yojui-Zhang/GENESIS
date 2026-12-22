"""R4x: full delivery, changing content quality and a fallible reference."""
from pathlib import Path
import resource
import sys
from time import perf_counter

import numpy as np

from genesis_lite.io import digest, publish
from genesis_lite.world.active_view import COST, revise
from genesis_lite.world.receipt_bias import estimate, threshold
from scripts.study_active_view import sensors
from scripts.study_receipt_window import BATCH, STEPS

# Early, late and reference offsets, simulator only.
CASES = {"clean": (0, 0, 0), "late_up": (0, 1, 0), "late_down": (0, -1, 0),
         "early_down": (-1, 0, 0), "common": (1, 1, 0), "shared_ref": (0, 1, 1)}
ARMS = ("delivery", "unknown", "force_late", "calibrated")


def sample(folder, seed):
    n = STEPS*BATCH
    rng, velocity, noise, rms2, offset, truth = sensors(folder, seed, n)
    sigma = rng.uniform([.39, .06], [.55, .18], velocity.shape)
    a, b = np.moveaxis(sigma**2*rms2, -1, 0)
    early, late = np.moveaxis(velocity+sigma*noise, -1, 0)
    order = np.stack([rng.permutation(BATCH) for _ in range(STEPS)])
    key = (order % 2).ravel()
    i = np.arange(n)
    audit = np.random.default_rng(seed+100000)
    ref = velocity[i, key, 1]+audit.normal(0, .1, n)
    ref[order.ravel() >= 32] = np.nan
    return (a, b, early, key, late[i, key], ref), offset, truth


def inject(data, side, offsets):
    a, b, raw, key, reply, ref = data
    level = np.repeat(np.clip(np.arange(STEPS)-7, 0, 4)*.15, BATCH)
    level[20*BATCH:] = 0
    x = raw.copy()
    x[:, side] += offsets[0]*level
    selected = level*(key == side)
    return a, b, x, key, reply+offsets[1]*selected, ref+offsets[2]*selected


def simulate(data):
    a, b, x, key, reply, ref = data
    post = {arm: np.empty_like(x) for arm in ARMS}
    bias = {arm: np.zeros((STEPS+1, 2, 2)) for arm in ARMS}
    differences = []
    for t in range(STEPS):
        s = slice(t*BATCH, (t+1)*BATCH)
        k = key[s]
        for arm in ARMS:
            correction = bias[arm][t]
            prior = x[s]-correction[:, 0]
            packet = reply[s]-correction[k, 1]
            np.testing.assert_array_equal(revise(prior, a[s], b[s], k, None, 39), prior)
            post[arm][s] = revise(prior, a[s], b[s], k, packet, 40)
        # Only raw receipts update memory. No feedback of previously corrected values.
        d, unknown = estimate(x[s], k, reply[s])
        assert unknown is None
        differences.append(d)
        bias["force_late"][t+1, :, 1] = threshold(d)
        _, bias["calibrated"][t+1] = estimate(x[s], k, reply[s], ref[s])
    np.testing.assert_array_equal(post["delivery"], post["unknown"])
    return post, bias["calibrated"][:-1], np.array(differences)


def scores(prediction, offset, truth, side):
    error = ((offset + prediction - truth)**2).reshape(STEPS, BATCH, 2)

    def part(lo, hi):
        mse = error[lo:hi].mean(axis=(0, 1))
        return dict(cost=float(mse.sum()+1.25*COST), excluding_audit=float(mse.sum()+COST),
                    target=float(mse[side]), other=float(mse[1-side]))

    return dict(all=part(0, 32), stable=part(12, 20), lag=part(20, 21), after=part(21, 32))


def trial(folder, seed):
    data, offset, truth = sample(folder, seed)
    groups = {}
    for side in range(2):
        for name, offsets in CASES.items():
            post, bias, diff = simulate(inject(data, side, offsets))
            if name == "clean":
                clean = post
            for arm in ARMS:
                np.testing.assert_array_equal(post[arm][:8*BATCH], clean[arm][:8*BATCH])
                np.testing.assert_array_equal(post[arm][:, 1-side], clean[arm][:, 1-side])
            if name == "late_up":
                late_diff = diff
            if name in ("early_down", "shared_ref"):
                np.testing.assert_allclose(diff, late_diff, atol=1e-12, rtol=0)
            rows = {arm: scores(p, offset, truth, side) for arm, p in post.items()}
            x, base = rows["calibrated"], rows["delivery"]
            signs = np.sign(bias[12:20, side])
            hits = int((signs == offsets[:2]).all(axis=1).sum())
            reduction = 1-x["stable"]["cost"]/base["stable"]["cost"]
            checks = {}
            if name == "clean":
                checks["steady"] = x["all"]["cost"] <= base["all"]["cost"]+.01
            elif name != "shared_ref":
                checks.update(located=hits >= 7, gain=reduction >= .2,
                              other=x["all"]["other"] <= base["all"]["other"]+.01,
                              cleared=x["after"]["cost"] <= base["after"]["cost"]+.01)
            groups[f"{side}_{name}"] = dict(arms=rows, hits=hits, reduction=reduction,
                disagreement=diff[:, side].tolist(), applied=bias[:, side].tolist(),
                beats_unpaid=x["all"]["cost"] < base["all"]["excluding_audit"], checks=checks)
    return dict(seed=seed, groups=groups, passed=all(all(g["checks"].values()) for g in groups.values()))


def run(folder):
    if {p.name for p in folder.iterdir()} != {"tracks", "history"}:
        raise ValueError("fresh native build required")
    start = perf_counter()
    rows = [trial(folder, seed) for seed in (94011, 94021, 94031)]
    paths = ("scripts/test_phase4.sh", "scripts/study_receipt_bias.py",
             "genesis_lite/world/receipt_bias.py", "scripts/study_receipt_window.py",
             "scripts/study_receipt_stream.py", "scripts/study_active_view.py",
             "tests/active_history.cpp", "tests/world_tracks.cpp", "native/world/gravity.hpp",
             "native/world/history.hpp", "genesis_lite/io.py", "genesis_lite/world/active_view.py",
             "genesis_lite/world/receipt_value.py", "genesis_lite/world/receipt_stream.py")
    report = dict(protocol="2f6e3d", sources={p: digest(Path(p)) for p in paths}, rows=rows,
                  passed=all(r["passed"] for r in rows), numpy=np.__version__,
                  seconds=perf_counter()-start, rss_kib=resource.getrusage(0).ru_maxrss)
    publish(folder/"report.json", report)
    print(report["passed"], report["rss_kib"], report["seconds"])


if __name__ == "__main__":
    run(Path(sys.argv[1]))
