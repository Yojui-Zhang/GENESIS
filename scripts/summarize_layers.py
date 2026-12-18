"""Locked, object-paired geometry tests. All input conditions stay separate."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from genesis_lite.gre.data import digest
from genesis_lite.io import atomic_bytes

SEEDS = (17, 31, 47)
METRICS = ("valid", "match", "mean_pct", "p95_pct", "degrees", "f025", "f05", "f1",
           "silhouette", "view_depth_pct", "multi_f", "thin", "gap", "sub_thin", "sub_gap")
PRIMARY = {
    "A": ("control{}-70", "feedback{}-i2-f4"),
    "BC": ("depth-legacy-keep", "depth-wide{}-wall-snap"),
    "edt": ("wide{}", "wide{0}-r{0}"),
    "shapes": ("wide{}", "wide{0}-r{0}"),
}


def paired(base: np.ndarray, new: np.ndarray) -> dict:
    """Each row is a whole object. Only include fully paired rows for this metric."""
    if base.ndim != 2 or base.shape != new.shape:
        raise ValueError("unpaired measurements")
    use = np.isfinite(base).all(axis=1) & np.isfinite(new).all(axis=1)
    n = int(use.sum())
    if not n:
        return {"n": 0}
    x = base[use].mean(axis=1)
    y = new[use].mean(axis=1)
    delta = y - x
    rng = np.random.default_rng(20261215)
    resamples = rng.integers(0, n, size=(10000, n))
    ci = np.quantile(delta[resamples].mean(axis=1), [.025, .975])
    return dict(n=n, base=float(x.mean()), new=float(y.mean()), delta=float(delta.mean()),
                ci95=ci.tolist(), lower=int((delta < 0).sum()), equal=int((delta == 0).sum()),
                higher=int((delta > 0).sum()))


def compare(cases: dict, control: str, proposal: str) -> dict:
    names = sorted(cases)
    groups = np.array([cases[name]["family"] for name in names])
    keys = [[pattern.format(seed) for seed in SEEDS] for pattern in (control, proposal)]
    batches = [[[cases[name]["methods"][key] for key in row] for name in names] for row in keys]

    def arrays(metric: str) -> tuple[np.ndarray, np.ndarray]:
        def values(items: list) -> np.ndarray:
            return np.asarray([[entry.get(metric, np.nan) for entry in obj] for obj in items], dtype=float)
        return values(batches[0]), values(batches[1])

    x, y = arrays("mean_pct")
    result = dict(control=keys[0], proposal=keys[1],
                  metrics={metric: paired(*arrays(metric)) for metric in METRICS},
                  seed=[paired(x[:, i:i+1], y[:, i:i+1]) for i in range(len(SEEDS))],
                  groups={g: paired(x[groups == g], y[groups == g]) for g in sorted(set(groups))})
    rates = result["metrics"]
    distance = rates["mean_pct"]
    verified = distance["n"] == len(names)
    result["relative_reduction"] = 1 - distance["new"] / distance["base"] if verified and distance["base"] else None
    result["tests"] = dict(
        full_distance_pairs=verified,
        magnitude=bool(verified and (result["relative_reduction"] or 0) >= .05),
        excludes_zero=verified and distance["ci95"][1] < 0,
        same_direction=verified and all(v["delta"] < 0 for v in result["seed"]),
        families=verified and all(v["delta"] <= 0 for v in result["groups"].values()),
        legal=rates["valid"]["new"] == 1.,
        topology=rates["match"]["delta"] >= 0,
        thin=bool(rates["thin"]["n"] and rates["thin"]["delta"] >= 0),
        gap=bool(rates["gap"]["n"] and rates["gap"]["delta"] >= 0),
        paired_rays=all(r.get("ray_valid", False) for batch in batches for obj in batch for r in obj))
    result["worse"] = [name for name, a, b in zip(names, x, y) if b.mean() > a.mean()]
    result["invalid"] = [{name: [key for key in dict.fromkeys(row) if not cases[name]["methods"][key]["valid"]]
                          for name in names if any(not cases[name]["methods"][key]["valid"] for key in row)}
                         for row in keys]
    return result


def read(path: Path, task: str) -> dict:
    study = json.loads(path.read_text())
    cases = study["cases"]
    condition = {"edt": "quantized", "shapes": "synthetic"}.get(task, "measured")
    if (not study["audit"] or study["split"] != "test" or study["condition"] != condition or
            len(cases) != (20 if task == "shapes" else 30)):
        raise ValueError("incomplete study or wrong condition")
    summary = study["summary"]
    individual = {}
    for name, case in cases.items():
        individual[name] = dict(family=case["family"], reference=case["reference"], source=case["source"],
                                coarse=case["coarse_sha256"], methods={
            key: {k: v for k, v in entry.items() if k != "report"} for key, entry in case["methods"].items()})
    for key, row in summary.items():
        reports = [case["methods"][key].get("report", {}) for case in cases.values()]
        for k in ("compute_ms", "radius_mae", "fit_mae"):
            measured = [r[k] for r in reports if k in r]
            if measured:
                row["median_" + k] = float(np.median(measured))
        if any("fit_history" in r for r in reports):
            counts = [sum(step["accepted"] for step in r.get("fit_history", [])) for r in reports]
            row["fit_accept_counts"] = np.bincount(counts).tolist()
    return dict(data=study["data"], full_results_sha256=digest(path), runtime=study["runtime"],
                condition=condition, size=len(cases), split="test", audited=True,
                primary=compare(cases, *PRIMARY[task]), summary=summary, cases=individual)


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--tasks", nargs="+", choices=tuple(PRIMARY), default=list(PRIMARY))
    a = p.parse_args()
    outputs = {key: read(a.root / ("test_" + key) / "results.json", key) for key in a.tasks}
    full = [(r["data"], {n: (c["source"], c["coarse"]) for n, c in r["cases"].items()})
            for k, r in outputs.items() if k in ("A", "BC")]
    if len(full) > 1 and full[0] != full[1]:
        raise ValueError("unmatched GSO studies")
    a.out.mkdir(exist_ok=True, parents=True)
    for key, report in outputs.items():
        comparison = report["primary"]
        print(key, comparison["metrics"]["mean_pct"], comparison["tests"])
        rows = report.pop("cases")
        for suffix, data in [("", report), ("_cases", rows)]:
            atomic_bytes(a.out / (key + suffix + ".json"),
                         json.dumps(data, allow_nan=False, ensure_ascii=False, indent=2).encode())


if __name__ == "__main__":
    main()
