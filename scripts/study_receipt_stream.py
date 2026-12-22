"""R4u: reactive paid sensing under unannounced changes of delivery mechanism."""
from pathlib import Path
import resource
import sys
from time import perf_counter

import numpy as np

from genesis_lite.io import digest, publish
from genesis_lite.world.active_view import COST, revise, select
from genesis_lite.world.receipt_stream import ReceiptMemory
from scripts.study_active_view import packet, sensors

BATCH = 128
STEPS = 32
ARMS = ("probe_decay", "greedy_decay", "cumulative", "probe_only", "static", "skip", "matched")
BRANCHES = ("full", "biased", "absent", "persistent")


def summarize(error, paid, received):
    def part(lo, hi):
        count = int(paid[lo:hi].sum())
        mse = float(error[lo:hi].mean())
        return dict(paid=count, received=int(received[lo:hi].sum()), fees=COST*count,
                    mse=mse, cost=mse+COST*count/((hi-lo)*BATCH))

    high = paid >= .75*BATCH
    recovered = next((i+1 for i in range(21, STEPS) if high[i-1] and high[i]), None)
    return dict(all=part(0, STEPS), initial=part(0, 8), middle=part(8, 20),
                end=part(20, STEPS), recovery=recovered, paid_by_batch=paid.tolist(),
                quiet_rate=float(paid[16:20].mean()/BATCH))


def simulate(arm, branch, a, b, prior, late, coin, probes, shuffle, targets, budget):
    memory = ReceiptMemory(cumulative=arm == "cumulative")
    actions = np.empty((STEPS, BATCH), dtype=int)
    posterior = np.empty_like(prior)
    received = np.empty(STEPS, dtype=int)
    for t in range(STEPS):
        s = slice(t*BATCH, (t+1)*BATCH)
        if arm == "static":
            key = select(a[s], b[s])
        elif arm in ("skip", "probe_only", "matched"):
            key = np.full(BATCH, -1)
            if arm == "matched":
                # Scoring control only. Copy spend, randomize both rows and targets.
                i = shuffle[t, :budget[t]]
                key[i] = targets[t, i]
        else:
            key = memory.plan(a[s], b[s])
        if arm in ("probe_decay", "cumulative", "probe_only"):
            key[probes[t]] = np.arange(8) % 2
        actions[t] = key
        channel = "full"
        if 8 <= t < 20 or (t >= 20 and branch == "persistent"):
            channel = "biased" if branch == "persistent" else branch
        np.testing.assert_array_equal(revise(prior[s], a[s], b[s], key, None, 39), prior[s])
        reply, received[t] = packet(key, prior[s], late[s], channel, coin[s])
        posterior[s] = memory.settle(prior[s], a[s], b[s], key, reply)
    return actions, posterior, received


def trial(folder, seed):
    n = BATCH*STEPS
    rng, v, noise, rms2, offset, truth = sensors(folder, seed, n)
    sigma = rng.uniform([.39, .06], [.55, .18], v.shape)
    a, b = np.moveaxis(sigma**2*rms2, -1, 0)
    prior, late = np.moveaxis(v+sigma*noise, -1, 0)
    coin = rng.random(n)
    probes = np.stack([rng.permutation(BATCH)[:8] for _ in range(STEPS)])
    shuffle = np.stack([rng.permutation(BATCH) for _ in range(STEPS)])
    targets = rng.integers(2, size=shuffle.shape)
    groups, prefixes = {}, {}
    for branch in BRANCHES:
        rows = {}
        budget = None
        for arm in ARMS:
            key, posterior, received = simulate(arm, branch, a, b, prior, late, coin, probes,
                                                shuffle, targets, budget)
            for label, length in (("all", 9), ("biased", 21)):
                if label == "all" or branch in ("biased", "persistent"):
                    old = prefixes.setdefault((arm, label), key[:length].copy())
                    np.testing.assert_array_equal(key[:length], old)
            paid = (key >= 0).sum(axis=1)
            if arm == "probe_decay":
                budget = paid
            if arm == "matched":
                np.testing.assert_array_equal(paid, budget)
            error = ((offset + posterior - truth)**2).sum(axis=1).reshape(STEPS, BATCH)
            rows[arm] = summarize(error, paid, received)
        candidate = rows["probe_decay"]
        cost = candidate["all"]["cost"]
        wins = {arm: cost < rows[arm]["all"]["cost"] for arm in ARMS[1:]}
        saving = rows["greedy_decay"]["end"]["cost"] - candidate["end"]["cost"]
        checks = {}
        if branch == "full":
            checks["steady"] = cost <= rows["static"]["all"]["cost"] + .01
        else:
            checks.update(static=wins["static"], skip=wins["skip"])
            if branch != "persistent":
                checks.update(quiet=candidate["quiet_rate"] <= .2,
                              recovered=(candidate["recovery"] or 33) <= 26, saved=saving > 0)
        groups[branch] = dict(arms=rows, wins=wins, end_saving=saving, checks=checks)
    return dict(seed=seed, groups=groups, passed=all(all(g["checks"].values()) for g in groups.values()))


def run(folder):
    if {p.name for p in folder.iterdir()} != {"tracks", "history"}:
        raise ValueError("fresh native build required")
    start = perf_counter()
    rows = [trial(folder, seed) for seed in (90011, 90021, 90031)]
    paths = ("scripts/test_phase4.sh", "scripts/study_receipt_stream.py", "scripts/study_active_view.py",
             "tests/active_history.cpp", "tests/world_tracks.cpp", "native/world/gravity.hpp",
             "native/world/history.hpp", "genesis_lite/io.py", "genesis_lite/world/active_view.py",
             "genesis_lite/world/receipt_value.py", "genesis_lite/world/receipt_stream.py")
    report = dict(protocol="8ac52cd", sources={p: digest(Path(p)) for p in paths}, rows=rows,
                  passed=all(r["passed"] for r in rows), numpy=np.__version__,
                  seconds=perf_counter()-start, rss_kib=resource.getrusage(0).ru_maxrss)
    publish(folder/"report.json", report)
    print(report["passed"], report["rss_kib"], report["seconds"])


if __name__ == "__main__":
    run(Path(sys.argv[1]))
