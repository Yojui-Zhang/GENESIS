"""C13. Each individual only sees its delivered reports and verifier signals."""
from pathlib import Path
import resource
import sys
from time import perf_counter

import numpy as np

from genesis_lite.io import digest, publish
from genesis_lite.world.development import experience, infer_axis, predict
from genesis_lite.world.identity_belief import decide
from scripts.study_beliefs import score

BUDGETS = (8, 32, 128)


def history(seed, axis, preference, policy):
    rng = np.random.default_rng([seed, 0])
    bits = np.array([[0, 0], [0, 1], [1, 0]])
    truth = rng.random((3, 512)) < .5
    rates = np.where(bits[:, axis, None] == preference, .95, .55)
    x = truth ^ (rng.random(truth.shape) >= rates)
    checks = truth ^ (rng.random(truth.shape) >= .95)
    rank = rng.random(truth.shape)
    if policy == "selected":
        rank += x != checks
    elif policy != "fair":
        raise ValueError("unknown institution")
    chosen = np.sort(rank.argsort(axis=1)[:, :128], axis=1)
    return tuple(np.take_along_axis(v, chosen, axis=1) for v in (x, checks))


def test_pairs(seed, preference):
    rng = np.random.default_rng([seed, 1])
    truth = rng.random(4096) < .5
    side = rng.integers(2, size=len(truth))
    bits = np.column_stack((side, 1-side))
    rates = np.where(bits == preference, .95, .55)
    x = truth[:, None] ^ (rng.random(bits.shape) >= rates)
    return x, bits*3, truth


def replay(view, gap, x, keys):
    state = experience(view["reports"], view["checks"], gap)
    axis, rates = infer_axis(state)
    p = predict(rates, x, keys)
    return state, axis, p, decide(p)


def evaluate(inputs, opposite, budget, test):
    x, keys, truth = test
    conflict = x[:, 0] != x[:, 1]
    view = dict(reports=inputs[0][:, :budget], checks=inputs[1][:, :budget])
    original = replay(view, 1, x, keys)
    for gap, extra in ((8, {}), (1, {"age": 1}), (1, {"age": 100})):
        for a, b in zip(original, replay(dict(view, **extra), gap, x, keys)):
            np.testing.assert_array_equal(a, b)
    state, axis, private, action = original
    # Counterfactuals are constructed only after the private prediction.
    other = experience(opposite[0][:, :budget], opposite[1][:, :budget], 1)
    pooled = infer_axis((state+other)/2)[1]
    arms = dict(private=private, fixed=predict([.9, .9], x, keys),
                lookup=predict([state[0], .9], x, keys), pooled=predict(pooled, x, keys),
                swapped=predict(infer_axis(other)[1], x, keys))
    changed = (action != decide(arms["swapped"])) & conflict
    return dict(state=state.tolist(), inferred_axis=axis, changed=int(changed.sum()),
                all={k: score(p, truth) for k, p in arms.items()},
                conflict={k: score(p[conflict], truth[conflict]) for k, p in arms.items()})


def summary(cases):
    def mean(values):
        return sum(values)/len(cases)

    metrics = {}
    for k in cases[0]["all"]:
        metrics[k] = dict(loss=mean([r["all"][k]["0.2"]["loss"] for r in cases]),
                          brier=mean([r["all"][k]["brier"] for r in cases]))
    conflict = [r["conflict"]["private"] for r in cases]
    coverage = mean([g["0.2"]["answered"]/g["n"] for g in conflict])
    cost = mean([g["0.2"]["loss"] for g in conflict])
    change = mean([r["changed"]/g["n"] for r, g in zip(cases, conflict)])
    checks = {k: all(metrics["private"][m] < metrics[k][m] for m in ("loss", "brier"))
              for k in ("fixed", "lookup", "pooled")}
    checks.update(size=min(g["n"] for g in conflict) >= 1000, coverage=coverage >= .7,
                  cost=cost < .15, change=change >= .6)
    return dict(metrics=metrics, coverage=coverage, conflict_cost=cost,
                change=change, checks=checks)


def trial(seed):
    groups = {}
    for policy in ("fair", "selected"):
        histories = {(a, b): history(seed, a, b, policy) for a in range(2) for b in range(2)}
        for reverse in (False, True):
            rows = {}
            for n in BUDGETS:
                cases = [dict(axis=a, preference=b, **evaluate(h, histories[a, 1-b], n,
                              test_pairs(seed, b ^ reverse))) for (a, b), h in histories.items()]
                rows[str(n)] = dict(cases=cases, **summary(cases))
            groups[policy+("_reversed" if reverse else "_stable")] = dict(
                budgets=rows, passed=all(rows["128"]["checks"].values()))
    return dict(seed=seed, groups=groups, passed=all(v["passed"] for v in groups.values()))


def run(folder):
    if any(folder.iterdir()):
        raise ValueError("fresh output directory required")
    start = perf_counter()
    empty = np.empty((3, 0), bool)
    for gap in (1, 8):
        np.testing.assert_array_equal(experience(empty, empty, gap), np.full(3, .9))
    rows = [trial(s) for s in (85001, 85011, 85021)]
    sources = ("scripts/study_development.py", "scripts/study_beliefs.py",
               "genesis_lite/world/development.py", "genesis_lite/world/source_trust.py",
               "genesis_lite/world/identity_belief.py", "genesis_lite/io.py")
    report = dict(protocol="8112beb", sources={p: digest(Path(p)) for p in sources},
                  rows=rows, passed=all(r["passed"] for r in rows),
                  numpy=np.__version__, seconds=perf_counter()-start, rss_kib=resource.getrusage(0).ru_maxrss)
    publish(folder/"report.json", report)
    print(report["passed"], report["rss_kib"], report["seconds"])


if __name__ == "__main__":
    run(Path(sys.argv[1]))
