"""Paired model regression, with rejections in the denominator and equal label clusters."""
import argparse
import hashlib
import json
from pathlib import Path
from statistics import median

import numpy as np


def load(root):
    source = (root/"results.json").read_bytes()
    trial = json.loads(source)
    scores = json.loads((root/"scores.json").read_bytes())
    if (scores["format"] != "form-probe-v1" or trial["format"] != "native-form-trial-v1"
            or hashlib.sha256(source).hexdigest() != scores["inputs"]):
        raise ValueError("wrong trial or score lineage")
    original = trial.pop("cases")
    rows = scores["cases"]
    if not rows or len({r["id"] for r in rows}) != len(rows) or len(rows) != len(original):
        raise ValueError("empty, missing or duplicate cases")
    for raw, row in zip(original, rows):
        if any(row[k] != v for k, v in raw.items()):
            raise ValueError("scores changed trial results")
    identity = dict(model=trial.pop("model"), inputs=scores["inputs"])
    for key in ("evaluator", "templates", "labels", "device"):
        trial[key] = scores[key]
    return trial, identity, rows


def passed(row, metric):
    if not row["valid"] or "rejected" in row:
        return False
    if metric == "clean":
        return row["watertight"] and not row["nonmanifold_vertices"] and not row["intersection_pairs"]
    return row[metric]


def compare(control, candidate):
    config, a, left = control
    other, b, right = candidate
    keys = ("id", "prompt", "label", "split", "wording", "seed", "steps", "iterations", "guidance", "offset")
    if config != other or len(left) != len(right) or any(
            x[k] != y[k] for x, y in zip(left, right) for k in keys):
        raise ValueError("unpaired settings or requests")
    report = dict(settings=config, control=a, candidate=b, penetration_depth=None, groups={})
    groups = {"all": list(range(len(left)))}
    for i, row in enumerate(left):
        for name in (row["split"], f"seed{row['seed']}", row["wording"]):
            groups.setdefault(name, []).append(i)
    for name, indices in groups.items():
        result = dict(n=len(indices))
        for metric in ("clean", "one_body", "clip_top1", "clip_top3"):
            x, y = (np.array([passed(rows[i], metric) for i in indices], dtype=int) for rows in (left, right))
            result[metric] = [int(x.sum()), int(y.sum())]
            if name == "all":
                labels = np.array([r["label"] for r in left])
                delta = np.array([(y-x)[labels == label].mean() for label in np.unique(labels)])
                rng = np.random.default_rng(17)
                means = rng.choice(delta, size=(10000, len(delta))).mean(axis=1)
                result[metric+"_paired"] = dict(gains=int((y>x).sum()), losses=int((y<x).sum()),
                                                label_ci95=np.quantile(means, [.025, .975]).round(4).tolist())
        result["rejected"] = [sum("rejected" in rows[i] for i in indices) for rows in (left, right)]
        if name == "all":
            for key in ("total_ms", "peak_kib"):
                result[key+"_median"] = [median(values) if (values := [r[key] for r in rows if key in r])
                                          else None for rows in (left, right)]
        report["groups"][name] = result
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("control", type=Path)
    parser.add_argument("candidate", type=Path)
    args = parser.parse_args()
    print(json.dumps(compare(load(args.control), load(args.candidate)), indent=2, allow_nan=False))
