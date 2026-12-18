"""Blind-design paired deltas. Keep coverage, rejections and actual CAD contact checks separate."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from genesis_lite.gre.data import digest
from genesis_lite.io import atomic_bytes

COLUMNS = ("status", "body_penetration", "self_intersection", "original_surface_pairs",
           "body_count", "volume", "mean_mm", "p95_mm", "f5", "f10", "normal_deg",
           "accepted", "ms", "peak_kib", "correct", "mesh", "reason")


def paired(trials: list[dict], candidate: str, control: str) -> dict:
    """Bootstrap over designs, never over vertices or individual cameras."""
    out = {}
    for key in ("mean_mm", "normal_deg", "f5", "f10", "pass_f10"):
        values = []
        for row in trials:
            a, b = (row["methods"][k] for k in (candidate, control))
            if key == "pass_f10":
                def usable(r):
                    return r["f10"] if (r["status"] == "PASS" and r["volume"]
                                        and not r["original_surface_pairs"]) else 0.
                values.append(usable(a)-usable(b))
            elif key in a and key in b:
                values.append(a[key]-b[key])
        if not values:
            continue
        d = np.asarray(values)
        rng = np.random.default_rng(1729)
        q = np.quantile(rng.choice(d, (10000, d.size)).mean(1), [.025, .975])
        out[key] = dict(n=len(values), mean=float(d.mean()), ci95=q.tolist(),
                        improved=int(((d<0) if key in ("mean_mm", "normal_deg") else (d>0)).sum()),
                        tied=int((d == 0).sum()))
    return out


def summarize(data: dict, candidate: str) -> dict:
    rows = data["cases"]
    keys = list(data["variants"])
    if (data["format"] != "wear-mesh-eval-v1" or not data["original"] or not rows or
            candidate not in keys or [r["id"] for r in rows] != data["subjects"] or
            len(set(data["subjects"])) != len(rows) or
            any(set(r["methods"]) != set(keys) for r in rows)):
        raise ValueError("incomplete comparison")
    result = {k: v for k, v in data.items() if k not in ("cases", "subjects", "format")}
    result.update(format="wear-analysis-v1", candidate=candidate, columns=COLUMNS,
                  delta_vs={k: paired(rows, candidate, k) for k in keys if k != candidate},
                  cropped=sum(r["cropped_vertices"]>0 for r in rows))
    for k in keys:
        group = result["summary"][k]
        methods = [r["methods"][k] for r in rows]
        ok = [m for m in methods if m["status"] == "PASS" and m["volume"]
              and not m["original_surface_pairs"]]
        group["passes_both"] = len(ok)
        group["pass_f10"] = sum(m["f10"] for m in ok) / len(rows)
        group["distance_n"] = sum("mean_mm" in m for m in methods)
        group["repeat"] = sum(m.get("accepted", 0) >= 2 for m in methods)
        group["max_peak_kib"] = max((m.get("peak_kib", 0) for m in methods), default=None)
    result["cases"] = {}
    for row in rows:
        result["cases"][row["id"]] = {
            "category": row["category"], "observations": row["observations"], "source": row["source"],
            "methods": {k: [round(m[c], 7) if isinstance(m.get(c), float) else m.get(c)
                            for c in COLUMNS] for k, m in row["methods"].items()}}
    return result


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("source", type=Path)
    p.add_argument("candidate")
    p.add_argument("output", type=Path)
    a = p.parse_args()
    result = summarize(json.loads(a.source.read_text()), a.candidate)
    result["input_sha256"] = digest(a.source)
    head = json.dumps({k: v for k, v in result.items() if k != "cases"}, indent=2, allow_nan=False)
    compact = ",\n".join("    "+json.dumps(k)+": "+json.dumps(v, separators=(",", ":"), allow_nan=False)
                           for k, v in result["cases"].items())
    atomic_bytes(a.output, (head[:-2]+',\n  "cases": {\n'+compact+'\n  }\n}\n').encode())
    for key, v in result["summary"].items():
        print(key, *(round(v.get(k, -1), 4) for k in (
            "n", "passes_both", "single_component", "mean_mm", "f5", "f10", "pass_f10", "normal_deg", "ms")))


if __name__ == "__main__":
    main()
