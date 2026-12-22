"""R4w: isolate quota changes from within-quota ranking on shared probe histories."""
from pathlib import Path
import resource
import sys
from time import perf_counter

import numpy as np

from genesis_lite.io import digest, publish
from genesis_lite.world.receipt_stream import limit_growth
from scripts.study_receipt_window import (
    BATCH, STEPS, BRANCHES, RESTORED, compare, metrics, sample, simulate,
)


class Allocation:
    def __init__(self, limited, shuffle=None):
        self.previous = np.array([60, 60])
        self.limited = limited
        self.shuffle = shuffle
        self.history = []

    def __call__(self, t, key, indices, available, a, b):
        self.history.append(available.tolist())
        mask = np.ones(len(key), bool)
        mask[indices] = False
        choice = key[mask]
        if self.limited and available.all():
            gain = a[mask] * (a[mask] / (a[mask] + b[mask]))
            limit_growth(choice, gain, self.previous)
        self.previous = np.array([(choice == j).sum() for j in (0, 1)])
        if self.shuffle is None:
            key[mask] = choice
        else:
            order = self.shuffle[t]
            key[order[mask[order]]] = choice


def evaluate(branch, side, data, offset, truth):
    rows, plans = {}, {}
    history = None
    reference = None
    for arm in ("two", "limited", "two_random", "limited_random", "one", "decay", "static"):
        base = arm.removesuffix("_random")
        allocation = None
        if base in ("two", "limited"):
            allocation = Allocation(base == "limited", data[6] if arm != base else None)
        key, post = simulate("two" if allocation else arm, branch, side, data, None, allocation)
        if allocation:
            if history is None:
                history = allocation.history
            assert history == allocation.history
            if arm != base:
                np.testing.assert_array_equal(np.sort(key, axis=1), np.sort(plans[base], axis=1))
            for t, probes in enumerate(data[5]):
                np.testing.assert_array_equal(key[t, probes], np.arange(8) % 2)
        if reference is None:
            reference = post
        same = (key == plans.get("two", key)).ravel()
        np.testing.assert_array_equal(post[same], reference[same])
        plans[arm] = key
        error = ((offset+post-truth)**2).reshape(STEPS, BATCH, 2)
        stats = metrics(key, error, branch, side)
        for name, span in (("all", slice(None)), ("middle", slice(8, 20)), ("end", slice(20, None))):
            stats[name]["target_mse"] = float(error[span, :, side].mean())
        rows[arm] = stats
    x, free = rows["limited"], rows["two"]
    checks = compare(branch, dict(rows, two=x))
    if branch in RESTORED:
        checks["target_end"] = x["end"]["target_mse"] <= free["end"]["target_mse"] + .01
    delta = {k: x["all"][k]-free["all"][k] for k in ("cost", "target_mse", "other_mse")}
    return plans, dict(arms=rows, checks=checks, delta=delta)


def trial(folder, seed):
    data, offset, truth = sample(folder, seed)
    groups, prefixes = {}, {}
    for side in range(2):
        for branch in BRANCHES:
            plans, group = evaluate(branch, side, data, offset, truth)
            for arm, key in plans.items():
                np.testing.assert_array_equal(key[:9], prefixes.setdefault(arm, key[:9].copy()))
                if branch in ("persistent", "pulse", "biased"):
                    length = 15 if branch == "pulse" else 21
                    ref = prefixes.setdefault((side, arm), key[:21].copy())
                    np.testing.assert_array_equal(key[:length], ref[:length])
            groups[f"{side}_{branch}"] = group
    return dict(seed=seed, groups=groups, passed=all(all(g["checks"].values()) for g in groups.values()))


def improvement(rows):
    for branch in RESTORED:
        changes = [r["groups"][f"{side}_{branch}"]["delta"] for r in rows for side in range(2)]
        if sum(d["cost"] for d in changes) >= 0 or sum(d["other_mse"] for d in changes) > 0:
            return False
    return True


def run(folder):
    if {p.name for p in folder.iterdir()} != {"tracks", "history"}:
        raise ValueError("fresh native build required")
    start = perf_counter()
    rows = [trial(folder, seed) for seed in (92011, 92021, 92031)]
    paths = ("scripts/test_phase4.sh", "scripts/study_receipt_allocation.py",
             "scripts/study_receipt_window.py",
             "scripts/study_receipt_stream.py", "scripts/study_active_view.py",
             "tests/active_history.cpp", "tests/world_tracks.cpp", "native/world/gravity.hpp",
             "native/world/history.hpp", "genesis_lite/io.py", "genesis_lite/world/active_view.py",
             "genesis_lite/world/receipt_value.py", "genesis_lite/world/receipt_stream.py")
    report = dict(protocol="b520ebe", sources={p: digest(Path(p)) for p in paths}, rows=rows,
                  improved=improvement(rows), passed=all(r["passed"] for r in rows) and improvement(rows),
                  numpy=np.__version__,
                  seconds=perf_counter()-start, rss_kib=resource.getrusage(0).ru_maxrss)
    publish(folder/"report.json", report)
    print(report["passed"], report["rss_kib"], report["seconds"])


if __name__ == "__main__":
    run(Path(sys.argv[1]))
