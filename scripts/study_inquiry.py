"""C12 matched query budgets. Only the evaluator sees full reply tables."""
from pathlib import Path
import resource
import sys
from time import perf_counter

import numpy as np

from genesis_lite.io import digest, publish
from genesis_lite.world.inquiry import allocate, update
from scripts.study_attribution import fit_rates, samples, score


def evaluate(p, ids, table, truth):
    replies = table[ids]
    revised = update(p, ids, replies)
    altered = (table+1) % 3
    altered[ids] = replies
    np.testing.assert_array_equal(revised, update(p, ids, altered[ids]))
    np.testing.assert_array_equal(p, update(p, ids, np.full(len(ids), -1)))
    before = (p.max(axis=1) >= .9) & (p.argmax(axis=1) != truth)
    after = (revised.max(axis=1) >= .9) & (revised.argmax(axis=1) != truth)
    answered = revised.max(axis=1) > .8
    row = score(revised, truth)
    return dict(row, cost=row["loss"]+.02*len(ids)/len(p), queries=len(ids),
                received=int((replies >= 0).sum()), high_before=int(before.sum()),
                targeted=int(before[ids].sum()), reached=int((before[ids] & (replies >= 0)).sum()),
                corrected=int((before & answered & (revised.argmax(axis=1) == truth)).sum()),
                withdrawn=int((before & ~answered).sum()), new=int((after & ~before).sum()),
                high_after=int(after.sum()))


def qualifies(row, random, base):
    return (row["cost"] < min(random["cost"], base["cost"])
            and row["brier"] <= min(random["brier"], base["brier"])
            and row["high_after"] <= base["high_after"])


def trial(seed, rates):
    x, vivid, y = samples(seed, 4096)
    rng = np.random.default_rng([seed, 12])
    n = len(y)
    trace = x[:, 1:]
    mixed = np.where(rng.random((n, 1)) < .5, vivid, trace)
    order = rng.permutation(n)
    plans = {name: allocate(rates, features, 3072, order)
             for name, features in (("clean", trace), ("mixed", mixed))}
    noise = rng.random(n)
    wrong = (y+rng.integers(1, 3, n)) % 3
    good = np.where(noise < .95, y, wrong)
    visible = rng.random(n) < .1
    groups = {}
    flags = {}
    for scene, (p, plans_by_arm) in plans.items():
        base = evaluate(p, np.array([], dtype=int), good, y)
        groups[scene] = dict(base=base)
        tables = dict(independent=good, selected=np.where(visible | (good == p.argmax(1)), good, -1),
                      noisy=np.where(noise < .6, y, wrong))
        for channel, table in tables.items():
            rows = {arm: evaluate(p, ids, table, y) for arm, ids in plans_by_arm.items()}
            groups[scene][channel] = rows
            flags[scene+"_"+channel] = {k: qualifies(row, rows["random"], base)
                                        for k, row in rows.items() if k != "random"}
    return dict(seed=seed, groups=groups, checks=flags, passed=all(all(f.values()) for f in flags.values()))


def run(folder):
    start = perf_counter()
    if any(folder.iterdir()):
        raise ValueError("fresh output directory required")
    x, _, y = samples(83000, 2048)
    rates = fit_rates(x[:, 1:], y)
    rows = [trial(s, rates) for s in (84001, 84011, 84021)]
    sources = ("scripts/study_inquiry.py", "scripts/study_attribution.py",
               "genesis_lite/world/inquiry.py", "genesis_lite/world/attribution.py",
               "genesis_lite/io.py")
    report = dict(protocol="21b3710", sources={p: digest(Path(p)) for p in sources},
                  rows=rows, rates=rates.tolist(), passed=all(r["passed"] for r in rows),
                  numpy=np.__version__, seconds=perf_counter()-start, rss_kib=resource.getrusage(0).ru_maxrss)
    publish(folder/"report.json", report)
    print(report["passed"], report["rss_kib"], report["seconds"])


if __name__ == "__main__":
    run(Path(sys.argv[1]))
