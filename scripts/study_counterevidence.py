"""C9 offline source-dependence experiment. No learned reliability or writes to agents."""
from pathlib import Path
import resource
import sys
from time import perf_counter

import numpy as np

from genesis_lite.io import digest, publish
from genesis_lite.world.identity_belief import decide, evidence_history, location_odds
from scripts.study_beliefs import SIGMA, changes, observe, score, trajectories


def replay(record):
    # Only expose the track projection and visible reports, never display metadata.
    history = np.stack(list(evidence_history(record["prior"], record["reports"])))
    return history, decide(history)


def evaluate(prior, cues, roots, y):
    record = dict(prior=prior, reports=list(zip(roots, cues)))
    history, actions = replay(record)
    for label in (1, 100, "cycle-7"):
        h, a = replay(dict(record, display_age=label))
        np.testing.assert_array_equal(h, history)
        np.testing.assert_array_equal(a, actions)
    naive, _ = replay(dict(prior=prior, reports=list(zip("ABC", cues))))
    first, second, final = history
    np.testing.assert_array_equal(history[:2], naive[:2])
    np.testing.assert_array_equal(final, second if roots == "ABB" else naive[-1])
    wrong = (actions[0] != -1) & (actions[0] != y)
    still = wrong & (actions[2] == actions[0])
    hit1 = wrong & (actions[1] == y)
    hit2 = wrong & ~hit1 & (actions[2] == y)
    reinforced = still & (np.abs(final-.5) > np.abs(first-.5)+1e-12)
    return dict(first=score(first, y), naive=score(naive[-1], y), tracked=score(final, y),
                step2=changes(first, second, y), step3=changes(first, final, y),
                first_fix=dict(one=int(hit1.sum()), two=int(hit2.sum()),
                               never=int((wrong & ~hit1 & ~hit2).sum())),
                reinforced=int(reinforced.sum()), display_checks=3)


def verdict(rows):
    def no_worse(row):
        return (row["tracked"]["brier"] <= row["first"]["brier"] and
                row["tracked"]["0.2"]["loss"] <= row["first"]["0.2"]["loss"])

    independent, repeat = rows["independent"], rows["repeat"]
    t = independent["step3"]
    return dict(independent=(t["wrong_before"] // 2 >= 300 and t["right_before"] > 0
                             and t["corrected"] >= .7*t["wrong_before"]
                             and t["misled"] <= .03*t["right_before"]
                             and independent["tracked"]["0.2"]["loss"] < .06),
                repeat=(repeat["tracked"]["brier"] < repeat["naive"]["brier"] and
                        repeat["tracked"]["0.2"]["loss"] < repeat["naive"]["0.2"]["loss"]),
                hidden=no_worse(rows["hidden"]), drift=no_worse(rows["drift"]))


def trial(folder, seed):
    rng = np.random.default_rng(seed)
    x, y, a = observe(trajectories(folder, rng, 4096), rng)
    errors = rng.random((2, len(y)))
    b, c = y ^ (errors < .1)
    d, e = y ^ (errors < .4)
    scenarios = dict(independent=("ABC", (a, b, c)), repeat=("ABB", (a, b, b)),
                     hidden=("ABC", (a, b, b)), drift=("ABC", (a, d, e)))
    groups = {}
    for mode in ("motion", "unknown"):
        prior = location_odds(x, SIGMA, mode=mode)
        swap = mode == "unknown"
        labels = np.r_[y, ~y] if swap else y
        rows = {}
        for name, (roots, cues) in scenarios.items():
            if swap:
                cues = tuple(np.r_[v, ~v] for v in cues)
            rows[name] = evaluate(np.tile(prior, 2) if swap else prior, cues, roots, labels)
        groups[mode] = rows
    checks = verdict(groups["unknown"])
    return dict(seed=seed, groups=groups, checks=checks, passed=all(checks.values()))


def run(folder):
    start = perf_counter()
    if {p.name for p in folder.iterdir()} != {"tracks"}:
        raise ValueError("fresh tracks directory required")
    rows = [trial(folder, seed) for seed in (81001, 81011, 81021)]
    sources = ("scripts/test_phase4.sh", "tests/world_tracks.cpp", "native/world/gravity.hpp",
               "scripts/study_beliefs.py", "scripts/study_counterevidence.py",
               "genesis_lite/world/identity_belief.py", "genesis_lite/io.py")
    report = dict(protocol="f229832", sources={p: digest(Path(p)) for p in sources},
                  rows=rows, passed=all(r["passed"] for r in rows), tracks=digest(folder/"tracks"),
                  numpy=np.__version__, seconds=perf_counter()-start, rss_kib=resource.getrusage(0).ru_maxrss)
    publish(folder/"report.json", report)
    print(report["passed"], report["rss_kib"], report["seconds"])


if __name__ == "__main__":
    run(Path(sys.argv[1]))
