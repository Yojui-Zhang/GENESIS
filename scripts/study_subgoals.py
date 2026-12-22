"""C15: paired simulator evaluation, with randomized offline reward fitting."""
from pathlib import Path
import resource
import sys
from time import perf_counter

import numpy as np

from genesis_lite.io import digest, publish
from genesis_lite.world.development import experience, infer_axis, predict
from genesis_lite.world.subgoals import choose, fit_value, shortlist
from scripts.study_development import history, test_pairs
from scripts.study_self_assess import forecast


def episodes(seed, preference, biased):
    x, keys, y = test_pairs(seed, preference)
    g = (x[:, 0] != x[:, 1]).reshape(32, 128)
    rng = np.random.default_rng([seed, 15])
    masks = shortlist(g, rng.random(g.shape))
    noise = rng.random(g.shape) >= .95
    passive = rng.random(g.shape) >= .95
    keep = rng.random(g.shape) < .1
    choices = []
    for idx in (preference, 1-preference):
        rates = infer_axis(experience(*history(seed, 0, idx, "fair"), 1))[1]
        choices.append((predict(rates, x, keys) > .5).reshape(g.shape))
    for branch in ("stable", "reversed"):
        truth = y.reshape(g.shape).copy()
        if branch == "reversed":
            truth[8:] ^= g[8:]
        check = truth ^ passive
        curves = []
        for action in choices:
            visible = (action == check) | keep if biased else np.ones_like(check)
            # Only the private and pooled C14 forecasts are used.
            curve, _ = forecast(action, g, g, np.where(visible, check, -1), [.05, .05])
            curves.append(curve)
        signals = dict(private=curves[0]["private"], pooled=curves[0]["recent"],
                       swapped=curves[1]["private"])
        yield branch, signals, masks, g, choices[0] != truth, noise


def train():
    risk, gain = [], []
    for seed in range(87000, 87004):
        for b in (0, 1):
            rng = np.random.default_rng([seed, b, 16])
            for _, signals, masks, _, mistakes, noise in episodes(seed, b, False):
                action = rng.integers(2, size=len(masks))
                i = np.arange(len(action))
                selected = masks[i, action]
                risk.extend(signals["private"][i, action])
                gain.extend(((mistakes.astype(float)-noise)*selected).sum(axis=1)/16)
    return fit_value(risk, gain)


def plans(signals, coeff, price):
    private = choose(signals["private"], coeff, price)
    return dict(private=private, pooled=choose(signals["pooled"], coeff, price),
                swapped=choose(signals["swapped"], coeff, price),
                analytic=choose(signals["private"], [-.05, 1.], price),
                skip=np.full_like(private, -1), conflict=np.ones_like(private),
                random=np.full_like(private, 2), matched_conflict=np.where(private < 0, -1, 1),
                matched_random=np.where(private < 0, -1, 2))


def outcomes(mistakes, final, selected, price):
    corrected = int((mistakes & ~final).sum())
    damaged = int((~mistakes & final).sum())
    n = int(selected.sum())
    return dict(queries=n, spend=n*price, corrected=corrected, damaged=damaged,
                wrong=int(final.sum()), cost=float((final.sum()+n*price)/final.size))


def evaluate(seed, b, biased, coeff, price):
    rows = {}
    for branch, signals, masks, g, mistakes, noise in episodes(seed, b, biased):
        actions = plans(signals, coeff, price)
        flip = signals["private"][np.arange(len(g))[:, None], g.astype(int)] > .5
        if branch == "stable":
            prefix, flip_prefix = actions, flip[:10]
        else:
            for k, a in actions.items():
                np.testing.assert_array_equal(prefix[k][:10], a[:10])
            np.testing.assert_array_equal(flip_prefix, flip[:10])
        row = dict(flip=outcomes(mistakes, mistakes ^ flip, np.zeros_like(g), price))
        for name, a in actions.items():
            selected = masks[np.arange(len(g)), a] & (a[:, None] >= 0)
            np.testing.assert_array_equal(selected.sum(axis=1), 16*(a >= 0))
            row[name] = outcomes(mistakes, np.where(selected, noise, mistakes), selected, price)
            row[name]["actions"] = a.tolist()
        rows[branch] = row
    return rows


def summarize(cases):
    costs = {branch: {k: float(np.mean([c[branch][k]["cost"] for c in cases]))
                      for k in cases[0][branch]} for branch in cases[0]}
    s, r = costs["stable"], costs["reversed"]
    late = float(np.mean([np.array(c["reversed"]["private"]["actions"][14:]) == 1 for c in cases]))
    checks = {k: r["private"] < r[k] for k in ("skip", "random", "conflict", "pooled", "swapped",
                                              "matched_random")}
    checks.update(stable=s["private"] <= s["skip"]+.005, late=late >= .75)
    return dict(costs=costs, late=late, checks=checks, passed=all(checks.values()),
                selection=r["private"] < min(r["matched_conflict"], r["analytic"]),
                beats_flip=r["private"] < r["flip"], cases=cases)


def trial(seed, coeff):
    groups = {}
    for policy in ("all", "biased"):
        for price in (.1, .5):
            cases = [evaluate(seed, b, policy == "biased", coeff, price) for b in (0, 1)]
            groups[f"{policy}_{price}"] = summarize(cases)
    return dict(seed=seed, groups=groups, passed=all(
        g["passed"] and g["selection"] and g["beats_flip"] for g in groups.values()))


def run(folder):
    if any(folder.iterdir()):
        raise ValueError("fresh output directory required")
    start = perf_counter()
    coeff = train()
    rows = [trial(s, coeff) for s in (87011, 87021, 87031)]
    sources = ("scripts/study_subgoals.py", "scripts/study_self_assess.py",
               "scripts/study_development.py", "scripts/study_beliefs.py",
               "genesis_lite/world/subgoals.py", "genesis_lite/world/self_assess.py",
               "genesis_lite/world/development.py", "genesis_lite/world/source_trust.py",
               "genesis_lite/world/identity_belief.py", "genesis_lite/io.py")
    report = dict(protocol="ad61bfb", sources={p: digest(Path(p)) for p in sources},
                  coefficients=coeff.tolist(), rows=rows, passed=all(r["passed"] for r in rows),
                  numpy=np.__version__, seconds=perf_counter()-start, rss_kib=resource.getrusage(0).ru_maxrss)
    publish(folder/"report.json", report)
    print(report["passed"], report["rss_kib"], report["seconds"])


if __name__ == "__main__":
    run(Path(sys.argv[1]))
