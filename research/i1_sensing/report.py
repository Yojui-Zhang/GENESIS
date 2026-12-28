"""Score all frozen arms without re-running any trajectories."""
import csv
from itertools import product
from pathlib import Path
from statistics import mean

arms = ("current", "recent", "total", "discount")
seeds = (122901, 122902, 122903)
branches = ("full", "persistent", "pulse", "biased", "absent", "independent")
restored = ("biased", "absent")


def summarize(rows):
    groups = {}
    for r in rows:
        key = int(r["seed"]), int(r["side"]), r["branch"]
        by_arm = groups.setdefault(key, {})
        assert r["arm"] not in by_arm
        by_arm[r["arm"]] = r
        paid, got = ([int(x) for x in r[k].split()] for k in ("target_paid", "target_received"))
        assert len(paid) == len(got) == 32 and int(r["paid"]) == 4096
        assert all(0 <= g <= p <= 128 for g,p in zip(got, paid))
        assert int(r["received"]) == 4096 - sum(paid) + sum(got)
        assert abs(float(r["cost"]) - .1 - (float(r["target"])+float(r["other"]))/2) < 1e-12
        if key[2] in restored:
            assert r["retry"] == next((str(i+1) for i in range(20,32) if paid[i]), "unknown")
    assert set(groups) == set(product(seeds, range(2), branches))
    assert all(set(g) == set(arms) for g in groups.values())
    checks = []
    for seed in (None, *seeds):
        costs = [mean(float(g[a]["cost"]) for k,g in groups.items()
                      if seed is None or k[0] == seed) for a in arms]
        print(seed or "all", *("%.8f" % c for c in costs))
        checks.append(costs[-1] < min(costs[:-1]))
    for metric in ("end", "other"):
        deltas = [(float(g["discount"][metric])-min(float(g[a][metric]) for a in arms[:-1]), k)
                  for k,g in groups.items() if metric == "other" or k[2] in restored]
        print(metric, "violations", sum(d > .01 for d,_ in deltas), "/", len(deltas), "max", max(deltas))
        checks.append(max(deltas)[0] <= .01)
    for a in arms:
        retries = [g[a]["retry"] for k,g in groups.items() if k[2] in restored]
        print(a, "first retry", *retries)
    return all(checks)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("validation required")
    with Path(__file__).with_name("result.csv").open() as f:
        print("eligible", summarize(csv.DictReader(f)))
