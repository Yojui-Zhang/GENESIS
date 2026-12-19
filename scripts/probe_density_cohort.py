"""B18. Independent scans at two resolutions, frozen development cohort."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import hashlib
import json
from pathlib import Path
from time import monotonic

from genesis_lite.gre.data import digest
from genesis_lite.gre.layers.directed import DirectedEdges
from genesis_lite.io import atomic_bytes
from compare_density import evidence_digest
from probe_sheets import CACHE, CATEGORIES, EXE, probe, records


def measure(job, data_dir=None):
    row, seed, side, root, model, sha = job
    folder = root/f"{seed}-{side}"
    case = probe(row, out=folder, side=side, links=False, boundary=False, model=model,
                 sha=sha, data_dir=data_dir, fan=True, rims=True, rescan=False, rim_condition=lambda *_: ["--rim-contour"])
    obj = folder/row["id"]
    if case["payload"]:
        case["hits"] = len(DirectedEdges.read(obj/"scan/crossings.bin", sha256=case["payload"]).fraction)
    if "rejected" in case:
        if (obj/"output").exists() or (case.get("stage") != "scan" and case["rejected"] != "intersecting surface patches"):
            raise ValueError(f"unexpected failure {obj}: {case['rejected']}")
    else:
        report = json.loads((obj/"output/report.json").read_text())
        if "rim_contour" not in report or report["side"] != side:
            raise ValueError("wrong contour or grid")
        case["mesh"] = digest(obj/"output/mesh.obj")
    result = dict(seed=seed, grid=side, model=sha, **case)
    atomic_bytes(obj/"case.json", json.dumps(result, allow_nan=False).encode())
    return result


def main():
    p = argparse.ArgumentParser()
    p.add_argument("control", type=Path)
    p.add_argument("weights", type=Path)
    p.add_argument("out", type=Path)
    args = p.parse_args()
    start = monotonic()
    original = digest(args.control)
    control = json.loads(args.control.read_text())
    if evidence_digest(control) != "615da57f19c1529b9e71bac9f6377b22d759e89d7d37ab99935e156b45cdc488":
        p.error("expected frozen B17 audit")
    if digest(EXE) != control["binary"]:
        p.error("decoder changed")
    _, val = records(CACHE, "val")
    rows = [r for c in CATEGORIES for r in [v for v in val if v["category"] == c][:4]]
    ids = [(r["id"], r["source"]) for r in rows]
    cohort = hashlib.sha256(json.dumps(ids, separators=(",", ":")).encode()).hexdigest()
    if cohort != "09bd764b4cad926fcb1778fadc7223db9fd22ba7d0cdfb4ae920c6644f502985":
        p.error("changed cohort")
    refs = {(r["seed"], r["grid"]): r for r in control["cases"]}
    rows.sort(key=lambda r: r["id"] != refs[17, 64]["id"])
    weights = {s: args.weights/f"energy{s}/links.bin" for s in (17, 29, 43)}
    hashes = {s: refs[s, 64]["model"] for s in weights}
    if any(digest(m) != hashes[s] for s, m in weights.items()):
        p.error("weights changed")
    args.out.mkdir(parents=True)
    for seed in weights:
        for side in (64, 128):
            (args.out/f"{seed}-{side}").mkdir()
    cases, scans = [], {}
    with ProcessPoolExecutor(4) as pool:
        for group in [rows[:1], rows[1:]]:
            jobs = [(r, s, g, args.out, m, hashes[s]) for r in group
                    for s, m in weights.items() for g in (64, 128)]
            for case in pool.map(measure, jobs):
                ref = refs[case["seed"], case["grid"]]
                if case["id"] == ref["id"] and any(case[k] != ref[k] for k in
                        ("payload", "predicted", "pieces", "f5", "hits", "intersection_pairs", "nonmanifold_vertices")):
                    raise ValueError("B17 replay drift")
                key = case["id"], case["grid"]
                if scans.setdefault(key, case["payload"]) != case["payload"]:
                    raise ValueError("observation drift")
                cases.append(case)
                if len(cases) % 12 == 0:
                    print(len(cases), round(monotonic()-start, 2), flush=True)
    if original != digest(args.control) or digest(EXE) != control["binary"] or any(digest(m) != hashes[s] for s, m in weights.items()):
        raise ValueError("changed executable or weights")
    report = dict(control=original, cohort=cohort, binary=control["binary"],
                  seconds=monotonic()-start, cases=cases)
    atomic_bytes(args.out/"audit.json", json.dumps(report, indent=2, allow_nan=False).encode())


if __name__ == "__main__":
    main()
