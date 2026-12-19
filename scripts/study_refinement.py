"""E2b. Pair the native probe with the immutable E2a endpoints."""
import argparse
from collections import Counter
from itertools import combinations
import json
import math
from pathlib import Path
from statistics import mean

from study_shape import PROMPTS, atomic_bytes, digest, run

E2A = Path("workspace/ed/e2a/scores.json")
EXPECTED = "c5e16c57c0daeee312a527cef6a84bace1584bd3300a60e993002a809386bd2d"
PROBE = Path("build/ed/runtime/genesis-refine-probe")
SEEDS = (17, 29, 43)
ARMS = [("baseline", k) for k in (0, 8, 1, 2, 3)] + [(p, 8) for p in ("skip", "half", "first")]


def summarize(rows, controls):
    losses = [[r["kind"], r["seed"]] for r in rows if not r["hit"] and
              controls[r["kind"], r["seed"], 8]["hit"]]
    good = [r for r in rows if r["status"] == "static_pass"]
    hits = sum(r["hit"] for r in rows)
    baseline = sum(controls[r["kind"], r["seed"], 8]["hit"] for r in rows)
    result = dict(counts=dict(Counter(r["status"] for r in rows)), hits=hits, losses=losses,
                  improved=len(good) == len(rows) and hits > baseline and not losses,
                  mean_ms=mean(r["total_ms"] for r in good) if good else None, prompts={})
    for kind in PROMPTS:
        group = [r for r in good if r["kind"] == kind]
        distances = [math.dist(a["xyz"], b["xyz"]) for a,b in combinations(group, 2)]
        result["prompts"][kind] = dict(unique=len({r["mesh"] for r in group}),
            spread=mean(distances) if len(group)==len(SEEDS) else None,
            hits=sum(r["hit"] for r in group))
    return result


def main():
    p = argparse.ArgumentParser()
    p.add_argument("out", type=Path)
    out = p.parse_args().out
    if digest(E2A) != EXPECTED:
        raise ValueError("E2a changed")
    frozen = json.loads(E2A.read_text())
    controls = {(r["kind"],r["seed"],r["budget"]):r for r in frozen["rows"]}
    hashes = {**frozen["hashes"], str(PROBE):digest(PROBE), str(E2A):EXPECTED}
    def verify():
        if any(digest(Path(f)) != h for f,h in hashes.items()):
            raise ValueError("runtime or data changed")
    verify()
    out.mkdir(parents=True)
    results = {}
    for probe, budget in ARMS:
        key = f"{probe}-{budget}"
        folder = out/key
        folder.mkdir()
        rows = []
        for kind in PROMPTS:
            for seed in SEEDS:
                row = run(folder, kind, seed, budget, binary=PROBE, probe=probe)
                rows.append(row)
                if probe=="baseline" and budget in (0,8):
                    anchor = controls[kind,seed,budget]
                    if any(row.get(k) != anchor[k] for k in ("status","mesh","accepted","hit")):
                        atomic_bytes(folder/"mismatch.json", json.dumps(row).encode())
                        raise ValueError(f"endpoint changed: {kind} {seed} {budget}")
                if row["status"] == "static_pass":
                    path = folder/f"{kind}-{seed}-{budget}"
                    report = json.loads((path/"report.json").read_text())
                    row["selected"] = [s["selected"] for s in report["history"] if s.get("accepted")]
                    row["field"] = digest(path/"field.f32")
                if sum(f.stat().st_size for f in out.rglob("*") if f.is_file()) > 256*2**20:
                    raise RuntimeError("disk budget")
        stats = summarize(rows, controls)
        results[key] = dict(rows=rows, summary=stats)
        print(key, stats, flush=True)
    verify()
    atomic_bytes(out/"scores.json", json.dumps(dict(format="refine-probe-v1", hashes=hashes,
                 results=results), allow_nan=False, indent=2).encode())


if __name__ == "__main__":
    main()
