"""C11: initial acquisition of matched content, not factual correctness."""
from pathlib import Path
import resource
import sys
from time import perf_counter

import numpy as np

from genesis_lite.io import digest, publish
from genesis_lite.world.attribution import fit_rates, recall


def samples(seed, n):
    rng = np.random.default_rng(seed)
    content = np.repeat(rng.integers(2, size=n), 3)
    source = np.tile(np.arange(3), n)
    order = rng.permutation(len(source))
    source = source[order]
    u = rng.random((len(source), 6))
    trace = (u < np.where(source[:, None] == np.arange(6) % 3, .85, .15)).astype(np.int8)
    vivid = trace.copy()
    vivid[:, 3:] = u[:, 3:] < np.array([.85, .15, .15])
    return np.column_stack((content[order], trace)), vivid, source


def score(p, y):
    confidence = p.max(axis=1)
    top = p == confidence[:, None]
    credit = top[np.arange(len(y)), y]/top.sum(axis=1)
    pred = np.where(confidence > .8, p.argmax(axis=1), 3)
    confusion = np.bincount(4*y+pred, minlength=12).reshape(3, 4)
    answered = pred != 3
    wrong = answered & (pred != y)
    bins = np.minimum((10*confidence).astype(int), 9)
    return dict(n=len(y), accuracy=float(credit.mean()), confusion=confusion.tolist(),
                coverage=float(answered.mean()), loss=float((wrong+.2*~answered).mean()),
                false_direct=float(confusion[1:, 0].sum()/np.sum(y != 0)),
                brier=float(np.square(p-np.eye(3)[y]).sum()/len(y)),
                ece=float(np.abs(np.bincount(bins, weights=confidence-credit)).sum()/len(y)))


def project(rates, view):
    return recall(rates, view["records"])


def qualify(row):
    return (row["coverage"] >= .6 and row["loss"] < .15
            and row["ece"] <= .05 and row["false_direct"] <= .05)


def trial(seed, rates):
    x, vivid, y = samples(seed, 4096)
    trace = x[:, 1:]
    partial = trace.copy()
    partial[:, 3:] = -1
    arms = {}
    checks = {}
    for name, data in dict(full=trace, partial=partial, vivid=vivid,
                           missing=np.full_like(trace, -1), content=x[:, :1]).items():
        model = rates[:, :1] if name == "content" else rates[:, 1:]
        view = dict(records=[("a", data)])
        p = project(model, view)
        arms[name] = score(p, y)
        if name in ("missing", "content"):
            checks[name] = bool(np.all(p == 1/3) and arms[name]["coverage"] == 0)
        if name in ("full", "vivid"):
            checks[name] = qualify(arms[name])
        if name == "full":
            shuffled = np.random.default_rng([seed, 1]).permutation(y)
            arms["permuted"] = score(p, shuffled)
            checks["permuted"] = abs(arms["permuted"]["accuracy"]-1/3) <= .02
        if name in ("full", "partial"):
            checks[name+"_display"] = all(np.array_equal(p, project(model, dict(view, age=a)))
                                          for a in (1, 100))
            linked = recall(model, view["records"]*3)
            checks[name+"_linked"] = np.array_equal(p, linked)
            hidden = recall(model, [(key, data) for key in "abc"])
            other = arms[name+"_hidden"] = score(hidden, y)
            checks[name+"_hidden"] = all(other[m] <= arms[name][m] for m in ("loss", "brier"))
    checks["context_gain"] = arms["full"]["brier"] < arms["partial"]["brier"]
    return dict(seed=seed, arms=arms, checks=checks, passed=all(checks.values()))


def run(folder):
    start = perf_counter()
    if any(folder.iterdir()):
        raise ValueError("fresh output directory required")
    x, _, y = samples(83000, 2048)
    rates = fit_rates(x, y)
    rows = [trial(s, rates) for s in (83001, 83011, 83021)]
    sources = ("scripts/study_attribution.py", "genesis_lite/world/attribution.py", "genesis_lite/io.py")
    report = dict(protocol="430b937", sources={p: digest(Path(p)) for p in sources},
                  rows=rows, rates=rates.tolist(), passed=all(r["passed"] for r in rows),
                  numpy=np.__version__, seconds=perf_counter()-start, rss_kib=resource.getrusage(0).ru_maxrss)
    publish(folder/"report.json", report)
    print(report["passed"], report["rss_kib"], report["seconds"])


if __name__ == "__main__":
    run(Path(sys.argv[1]))
