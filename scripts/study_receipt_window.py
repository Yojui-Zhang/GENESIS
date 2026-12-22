"""R4v: compare one and two batches of balanced probes on asymmetric streams."""
from pathlib import Path
import resource
import sys
from time import perf_counter

import numpy as np

from genesis_lite.io import digest, publish
from genesis_lite.world.active_view import COST, revise, select
from genesis_lite.world.receipt_stream import ProbeWindow, ReceiptMemory
from scripts.study_active_view import packet, sensors
from scripts.study_receipt_stream import BATCH, STEPS

ARMS = ("two", "one", "decay", "static", "skip", "matched")
BRANCHES = ("full", "persistent", "pulse", "biased", "absent", "independent")
RESTORED = ("biased", "absent")


def mechanism(branch, tick):
    if tick < 9 or (branch in RESTORED and tick >= 21) or (branch == "pulse" and tick == 15):
        return "full"
    return "biased" if branch in ("persistent", "pulse") else branch


def deliver(key, prior, late, coin, side, channel):
    reply, _ = packet(np.where(key == side, key, -1), prior, late, channel, coin)
    other = key == 1-side
    reply[other] = late[other, 1-side]
    return reply


def simulate(arm, branch, side, data, budget, allocate=None):
    a, b, prior, late, coin, probes, shuffle, targets = data
    window = ProbeWindow(1 if arm == "one" else 2)
    memory = ReceiptMemory() if arm == "decay" else window
    actions = np.empty((STEPS, BATCH), dtype=int)
    posterior = np.empty_like(prior)
    for t, indices in enumerate(probes):
        s = slice(t*BATCH, (t+1)*BATCH)
        key = actions[t]
        if arm == "static":
            key[:] = select(a[s], b[s])
        elif arm in ("skip", "matched"):
            key.fill(-1)
            if arm == "matched":
                i = shuffle[t, :budget[t]]
                key[i] = targets[t, i]
        else:
            key[:] = memory.plan(a[s], b[s])
            key[indices] = np.arange(8) % 2
            if allocate is not None:
                allocate(t, key, indices, window.available, a[s], b[s])
        np.testing.assert_array_equal(revise(prior[s], a[s], b[s], key, None, 39), prior[s])
        reply = deliver(key, prior[s], late[s], coin[s], side, mechanism(branch, t+1))
        if arm == "decay":
            posterior[s] = memory.settle(prior[s], a[s], b[s], key, reply)
        else:
            posterior[s] = revise(prior[s], a[s], b[s], key, reply, 40)
            if arm in ("one", "two"):
                window.record(key[indices], reply[indices])
                assert window.available[1-side]
    return actions, posterior


def metrics(key, error, branch, side):
    paid = (key == side).sum(axis=1)
    other = (key == 1-side).sum(axis=1)
    active = paid >= 32
    stop = 32 if branch in ("persistent", "pulse") else 20
    false = [tick for tick in range(11, stop+1)
             if mechanism(branch, tick) != "full" and active[tick-1]]
    recovered = None
    if branch in RESTORED:
        recovered = next((t+1 for t in range(21, STEPS) if active[t-1] and active[t]), None)

    def part(lo, hi):
        count = int(other[lo:hi].sum())
        fees = COST*(count + int(paid[lo:hi].sum()))
        mse = error[lo:hi].mean(axis=(0, 1))
        return dict(cost=float(mse.sum()+fees/((hi-lo)*BATCH)), fees=fees,
                    other_mse=float(mse[1-side]), other_paid=count)

    return dict(all=part(0, STEPS), middle=part(8, 20), end=part(20, STEPS),
                paid=paid.tolist(), false_batches=false, recovered=recovered,
                elapsed=None if recovered is None else recovered-20,
                missed=branch in RESTORED and (recovered is None or recovered > 26))


def compare(branch, rows):
    x, base = rows["two"], rows["decay"]
    if branch == "independent":
        return {}
    if branch == "full":
        return dict(steady=x["all"]["cost"] <= rows["static"]["all"]["cost"]+.01)
    checks = dict(quiet=not x["false_batches"], timely=not x["missed"],
                  cost=x["all"]["cost"] <= base["all"]["cost"]+.01,
                  other=x["all"]["other_mse"] <= base["all"]["other_mse"]+.01)
    if branch == "pulse":
        checks["pulse"] = len(x["false_batches"]) < len(rows["one"]["false_batches"])
    return checks


def sample(folder, seed):
    n = BATCH*STEPS
    rng, v, noise, rms2, offset, truth = sensors(folder, seed, n)
    sigma = rng.uniform([.39, .06], [.55, .18], v.shape)
    a, b = np.moveaxis(sigma**2*rms2, -1, 0)
    prior, late = np.moveaxis(v+sigma*noise, -1, 0)
    data = (a, b, prior, late, rng.random(n),
            np.stack([rng.permutation(BATCH)[:8] for _ in range(STEPS)]),
            np.stack([rng.permutation(BATCH) for _ in range(STEPS)]),
            rng.integers(2, size=(STEPS, BATCH)))
    return data, offset, truth


def trial(folder, seed):
    data, offset, truth = sample(folder, seed)
    groups, prefixes = {}, {}
    for side in range(2):
        for branch in BRANCHES:
            rows = {}
            budget = None
            for arm in ARMS:
                key, posterior = simulate(arm, branch, side, data, budget)
                np.testing.assert_array_equal(key[:9], prefixes.setdefault(arm, key[:9].copy()))
                if branch in ("persistent", "pulse", "biased"):
                    length = 15 if branch == "pulse" else 21
                    ref = prefixes.setdefault((side, arm), key[:21].copy())
                    np.testing.assert_array_equal(key[:length], ref[:length])
                paid = (key >= 0).sum(axis=1)
                if arm == "two":
                    budget = paid
                if arm == "matched":
                    np.testing.assert_array_equal(paid, budget)
                error = ((offset+posterior-truth)**2).reshape(STEPS, BATCH, 2)
                rows[arm] = metrics(key, error, branch, side)
            groups[f"{side}_{branch}"] = dict(arms=rows, checks=compare(branch, rows))
    return dict(seed=seed, groups=groups, passed=all(all(g["checks"].values()) for g in groups.values()))


def run(folder):
    if {p.name for p in folder.iterdir()} != {"tracks", "history"}:
        raise ValueError("fresh native build required")
    start = perf_counter()
    rows = [trial(folder, seed) for seed in (91011, 91021, 91031)]
    paths = ("scripts/test_phase4.sh", "scripts/study_receipt_window.py",
             "scripts/study_receipt_stream.py", "scripts/study_active_view.py",
             "tests/active_history.cpp", "tests/world_tracks.cpp", "native/world/gravity.hpp",
             "native/world/history.hpp", "genesis_lite/io.py", "genesis_lite/world/active_view.py",
             "genesis_lite/world/receipt_value.py", "genesis_lite/world/receipt_stream.py")
    report = dict(protocol="a057ee", sources={p: digest(Path(p)) for p in paths}, rows=rows,
                  passed=all(r["passed"] for r in rows), numpy=np.__version__,
                  seconds=perf_counter()-start, rss_kib=resource.getrusage(0).ru_maxrss)
    publish(folder/"report.json", report)
    print(report["passed"], report["rss_kib"], report["seconds"])


if __name__ == "__main__":
    run(Path(sys.argv[1]))
