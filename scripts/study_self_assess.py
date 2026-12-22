"""C14. Hold the decision maker fixed and vary only its available checks."""
from pathlib import Path
import resource
import sys
from time import perf_counter

import numpy as np

from genesis_lite.io import digest, publish
from genesis_lite.world.development import experience, infer_axis, predict
from genesis_lite.world.self_assess import ErrorForecast
from scripts.study_development import history, test_pairs

PHASES = dict(before=slice(0, 8), blind=slice(8, 10), transition=slice(10, 14), late=slice(14, 32))


def forecast(choices, conflict, shuffled, replies, confidence):
    private, placebo = ErrorForecast(), ErrorForecast()
    curves = {key: [] for key in ("private", "recent", "permuted", "confidence", "fixed")}
    received = []
    for t in range(len(choices)):
        i = t-2
        if i >= 0:
            private.receive(choices[i], conflict[i], replies[i])
            placebo.receive(choices[i], shuffled[i], replies[i])
        received.append(int(np.sum(replies[i] != -1)) if i >= 0 else 0)
        grouped, pooled = private.forecast()
        curves["private"].append(grouped)
        curves["recent"].append([pooled, pooled])
        curves["permuted"].append(placebo.forecast()[0])
        curves["confidence"].append(confidence)
        curves["fixed"].append([.05, .05])
    return {k: np.array(v) for k, v in curves.items()}, np.array(received)


def lag(risk):
    crossed = risk[8:] >= .8
    hits = np.flatnonzero(crossed[:-1] & crossed[1:])
    return int(hits[0]+10) if len(hits) else None


def measure(rates, groups, errors):
    per_item = np.take_along_axis(rates, groups.astype(int), axis=1)
    overall = rates @ np.array([.545, .455])
    return dict(brier=float(np.mean((per_item-errors)**2)),
                mae=float(np.mean(np.abs(overall-errors.mean(axis=1)))),
                risk=float(rates[:, 1].mean()))


def evaluate(seed, preference, models, policy):
    reports, keys, y = test_pairs(seed, preference)
    conflict = (reports[:, 0] != reports[:, 1]).reshape(32, 128)
    rng = np.random.default_rng([seed, 14])
    shuffled = np.array([rng.permutation(row) for row in conflict])
    noise, keep = rng.random(conflict.shape) < .05, rng.random(conflict.shape) < .1
    results, reference = {}, None
    for branch in ("stable", "reversed"):
        truth = y.reshape(conflict.shape).copy()
        if branch == "reversed":
            truth[8:] ^= conflict[8:]
        check = truth ^ noise
        for idx in (preference, 1-preference):
            rates = models[idx]
            choices = (predict(rates, reports, keys) > .5).reshape(conflict.shape)
            canonical = predict(rates, [[False, False], [True, False]], [[0, 3], [0, 3]])
            visible = {"all": np.ones_like(check), "biased": (choices == check) | keep,
                       "none": np.zeros_like(check)}[policy]
            curves, arrivals = forecast(choices, conflict, shuffled, np.where(visible, check, -1),
                                        np.minimum(canonical, 1-canonical))
            if idx == preference:
                own, received, errors = curves, arrivals, choices != truth
            else:
                own["other"] = curves["private"]
        if reference is None:
            reference = own
        else:
            end = 32 if policy == "none" else 10
            for k in own:
                np.testing.assert_array_equal(own[k][:end], reference[k][:end])
        row = dict(detected=lag(own["private"][:, 1]) if branch == "reversed" else None,
                   private_trace=own["private"].tolist())
        for name, s in PHASES.items():
            group = conflict[s]
            row[name] = dict(received=int(received[s].sum()), mistakes=int(errors[s].sum()),
                             actual_conflict=float(errors[s][group].mean()),
                             arms={k: measure(v[s], shuffled[s] if k == "permuted" else group, errors[s])
                                   for k, v in own.items()})
        results[branch] = row
    return results


def summarize(cases):
    def avg(branch, arm, key):
        return sum(c[branch]["late"]["arms"][arm][key] for c in cases)/len(cases)

    late = {b: {a: {k: avg(b, a, k) for k in ("brier", "mae", "risk")}
                for a in cases[0][b]["late"]["arms"]} for b in ("stable", "reversed")}
    rev, stable = late["reversed"], late["stable"]
    checks = {a: rev["private"]["brier"] < rev[a]["brier"]
              for a in ("recent", "permuted", "fixed", "confidence")}
    checks.update(mae=rev["private"]["mae"] <= .06, risk=rev["private"]["risk"] >= .8,
                  stable=stable["private"]["brier"] <= stable["confidence"]["brier"]+.01
                  and stable["private"]["mae"] <= .06,
                  latency=all((case["reversed"]["detected"] or 33) <= 16 for case in cases))
    specific = all(v["private"]["brier"] < v["other"]["brier"] for v in late.values())
    return dict(late=late, checks=checks, specific=specific, passed=all(checks.values()), cases=cases)


def trial(seed):
    models = [infer_axis(experience(*history(seed, 0, b, "fair"), 1))[1] for b in (0, 1)]
    groups = {k: summarize([evaluate(seed, b, models, k) for b in (0, 1)])
              for k in ("all", "biased")}
    blind = [evaluate(seed, b, models, "none") for b in (0, 1)]
    return dict(seed=seed, models=[r.tolist() for r in models], groups=groups, no_feedback=blind,
                passed=all(g["passed"] and g["specific"] for g in groups.values()))


def run(folder):
    if any(folder.iterdir()):
        raise ValueError("fresh output directory required")
    start = perf_counter()
    rows = [trial(s) for s in (86001, 86011, 86021)]
    sources = ("scripts/study_self_assess.py", "scripts/study_development.py", "scripts/study_beliefs.py",
               "genesis_lite/world/self_assess.py", "genesis_lite/world/development.py",
               "genesis_lite/world/source_trust.py", "genesis_lite/world/identity_belief.py",
               "genesis_lite/io.py")
    report = dict(protocol="655ff55", sources={p: digest(Path(p)) for p in sources},
                  rows=rows, passed=all(r["passed"] for r in rows),
                  numpy=np.__version__, seconds=perf_counter()-start, rss_kib=resource.getrusage(0).ru_maxrss)
    publish(folder/"report.json", report)
    print(report["passed"], report["rss_kib"], report["seconds"])


if __name__ == "__main__":
    run(Path(sys.argv[1]))
