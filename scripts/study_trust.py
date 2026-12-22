"""R4m/C10. Prequential private trust with a delayed noisy verifier."""
from pathlib import Path
import resource
import sys
from time import perf_counter

import numpy as np

from genesis_lite.io import digest, publish
from genesis_lite.world.source_trust import combine, estimate_history
from scripts.study_beliefs import observe, score, trajectories

DELAY = 16
PHASES = {"stable": slice(0, 1024), "drop": slice(1024, 3072), "return": slice(3072, 4096)}


def recovery(rates, target):
    close = np.all(np.abs(rates[:, 1:]-target) <= .1, axis=1)
    if len(close) < 64:
        return None
    ends = np.flatnonzero(np.convolve(close, np.ones(64), "valid") == 64)
    return int(ends[0]+64) if len(ends) else None


def evaluate(reports, arrivals, truth):
    rates = dict(fixed=np.full(reports.shape, .9), first=np.full((len(reports), 1), .9))
    for name, retention in (("cumulative", 1.), ("recent", .99)):
        rates[name] = estimate_history(reports, arrivals, delay=DELAY, retention=retention)
    rows = {}
    for arm, r in rates.items():
        p = combine(reports[:, :r.shape[1]], r).round(12)
        rows[arm] = {k: dict(score(p[s], truth[s]), mean_rates=r[s].mean(axis=0).tolist())
                     for k, s in PHASES.items()}
        if arm != "first":
            rows[arm]["lag"] = {k: recovery(r[PHASES[k]], target)
                                for k, target in (("drop", .6), ("return", .9))}
    unchanged = all(np.array_equal(rates[k], rates["fixed"]) for k in ("cumulative", "recent"))
    return dict(unchanged=unchanged, received={k: int((arrivals[s] != -1).sum()) for k, s in PHASES.items()},
                arms=rows)


def checks(rows):
    def metrics(arm, phase):
        r = rows[arm][phase]
        return np.array([r["0.2"]["loss"], r["brier"]])

    return dict(improvement=all(np.all(metrics("recent", "drop") < metrics(base, "drop")).item()
                                for base in ("fixed", "cumulative")),
                calibration=rows["recent"]["drop"]["ece"] <= .06,
                stable=all(np.all(metrics("recent", k) <= metrics("fixed", k)+.015).item()
                           for k in ("stable", "return")),
                recovery=all(v is not None and v <= 768 for v in rows["recent"]["lag"].values()))


def trial(folder, seed):
    rng = np.random.default_rng(seed)
    _, truth, a = observe(trajectories(folder, rng, 4096), rng)
    accuracy = np.full((len(truth), 1), .9)
    accuracy[PHASES["drop"]] = .6
    bc = truth[:, None] ^ (rng.random((len(truth), 2)) >= accuracy)
    reports = np.column_stack((a, bc))
    verifier = truth ^ (rng.random(len(truth)) < .05)
    draw = rng.random(len(truth))
    groups = {}
    for name, mask in dict(full=draw < 1, half=draw < .5, selected=(verifier == bc[:, 0]) |
                           (draw < .1), absent=draw < 0).items():
        arrivals = np.full(len(truth), -1, dtype=np.int8)
        arrivals[DELAY:] = np.where(mask, verifier, -1)[:-DELAY]
        result = evaluate(reports, arrivals, truth)
        flags = checks(result["arms"]) if name != "absent" else {"unchanged": result["unchanged"]}
        groups[name] = dict(result, checks=flags, passed=all(flags.values()))
    return dict(seed=seed, groups=groups, passed=all(g["passed"] for g in groups.values()))


def run(folder):
    start = perf_counter()
    if {p.name for p in folder.iterdir()} != {"tracks"}:
        raise ValueError("fresh tracks directory required")
    rows = [trial(folder, seed) for seed in (82001, 82011, 82021)]
    sources = ("scripts/test_phase4.sh", "tests/world_tracks.cpp", "native/world/gravity.hpp",
               "scripts/study_beliefs.py", "scripts/study_trust.py", "genesis_lite/world/source_trust.py",
               "genesis_lite/world/identity_belief.py", "genesis_lite/io.py")
    report = dict(protocol="b253848", sources={p: digest(Path(p)) for p in sources},
                  rows=rows, passed=all(r["passed"] for r in rows), tracks=digest(folder/"tracks"),
                  numpy=np.__version__, seconds=perf_counter()-start, rss_kib=resource.getrusage(0).ru_maxrss)
    publish(folder/"report.json", report)
    print(report["passed"], report["rss_kib"], report["seconds"])


if __name__ == "__main__":
    run(Path(sys.argv[1]))
