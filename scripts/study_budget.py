"""E3a. Compare pre-solve allocation on frozen directed sheet observations."""
import argparse
from collections import Counter
import json
from pathlib import Path
import resource
from statistics import mean
import subprocess
import time

import numpy as np
import trimesh

from audit_qef_samples import B33, compare, replay
from genesis_lite.io import atomic_bytes, digest
from probe_patch_qef import apply, metrics
from sheet_metrics import VALIDATION, measured_positions

EXE = Path("build/ed/runtime/genesis-crossings")
ARMS = ("uniform", "residual")


def save(path, result):
    atomic_bytes(path, json.dumps(result, indent=2, allow_nan=False).encode())


def evaluate(dest, arm, row, case, payload, links, top, mesh, frozen, ref):
    budget = case["eligible"]//4
    cmd = [EXE, "decode", payload, dest, "--directed", "--sheet", "--links", links,
           "--rim-tips", "--rim-contour", "--no-preview", "--probe-qef",
           "--qef-budget", str(budget), "--qef-rank", arm]
    fallback = dict(**case["before"], fixed=case["before"]["f5"])
    try:
        proc = subprocess.run(cmd, capture_output=True, timeout=120, text=True)
    except subprocess.TimeoutExpired:
        return dict(status="unknown", reason="timeout", **fallback)
    if proc.returncode:
        return dict(status="reject" if proc.returncode == 1 else "unknown", reason=proc.stderr, **fallback)
    info = json.loads((dest/"report.json").read_text())
    if (digest(dest/"mesh.obj") != case["mesh"] or info["qef_eligible"] != case["eligible"]
            or info["qef_solved"] != budget or info["qef_budget"] != budget or info["qef_rank"] != arm):
        raise ValueError("changed baseline or work budget")
    # The frozen full solve is used only now, after both selection and fitting by the native tool.
    moves = info["qef_proposals"]
    expected = {m["vertex"]: m for m in frozen}
    if len(moves) > budget or any(expected.get(m["vertex"]) != m for m in moves):
        raise ValueError("not a subset of the original solve")
    new, status = apply(mesh, moves, measured_positions(top), 2/(top.edges.side-1))
    result = dict(status=status, solved=budget, proposed=len(moves), ms=info["ms"],
                  sort_ms=info["qef_sort_ms"], peak_kib=info["peak_kib"], receipt=digest(dest/"report.json"))
    if info["peak_kib"] > 512*1024:
        raise RuntimeError("decoder memory cap")
    if status != "measured":
        return dict(result, **fallback)
    # Immutable, normalized inspection copy. This sheet cannot become a world asset.
    path = dest/"measured.obj"
    with path.open("xb") as f:
        np.savetxt(f, new.vertices, fmt="v %.17g %.17g %.17g")
        np.savetxt(f, new.faces+1, fmt="f %d %d %d")
    result.update(metrics(new, ref, row), mesh=digest(path))
    def original_space(m):
        return trimesh.Trimesh(m.vertices*row["scale"]+row["center"], m.faces, process=False)
    sample = compare(original_space(mesh), original_space(new), ref)
    if abs(sample["before"]-case["before"]["f5"]) > 1e-12 or abs(sample["after"]-result["f5"]) > 1e-12:
        raise ValueError("inconsistent surface sampling")
    result.update(fixed=sample["fixed"], changes={d: sample[d] for d in ("forward", "reverse")})
    return result


def summary(rows):
    cols = ("forward_mm", "reverse_mm", "fixed", "f5")
    result = {}
    for arm in ARMS:
        r = [c[arm] for c in rows]
        measured = [v for v in r if v["status"] == "measured"]
        result[arm] = dict(n=len(r), counts=dict(Counter(v["status"] for v in r)),
                           solved=sum(v.get("solved", 0) for v in r),
                           proposed=sum(v.get("proposed", 0) for v in r),
                           **{k: mean(v[k] for v in r) for k in cols},
                           changes={d: {k: sum(v["changes"][d][k] for v in measured) for k in ("lost", "recovered")}
                                    for d in ("forward", "reverse")})
        if measured:
            result[arm].update(ms=mean(v["ms"] for v in measured), sort_ms=mean(v["sort_ms"] for v in measured),
                               peak_kib=max(v["peak_kib"] for v in measured))
    u, a = (result[k] for k in ARMS)
    result["regressions"] = {k: [c["id"] for c in rows if
                                  (c["residual"][k]-c["uniform"][k])*(1 if k.endswith("_mm") else -1) > 1e-12]
                             for k in cols}
    result["advance"] = (len(rows) == 20 and a["solved"] == u["solved"] and
                         a["counts"] == u["counts"] == {"measured": 20} and a["fixed"] >= u["fixed"]
                         and all(a[k] < u[k] for k in ("forward_mm", "reverse_mm")))
    return result


def study(out):
    out.mkdir()
    start = time.monotonic()
    binary = digest(EXE)
    rows = []
    for row, case, payload, links, top, mesh, frozen in replay(Path("workspace/p20/audit.json"),
                                                             Path("workspace/p22/b33/audit.json")):
        name = row["id"]
        source = VALIDATION/(name+".npz")
        if digest(source) != row["source"]:
            raise ValueError("source changed")
        with np.load(source, allow_pickle=False) as data:
            ref = trimesh.Trimesh(data["v"], data["f"], process=False)
        path = out/f'{row["seed"]}-{name}'
        path.mkdir()
        entry = {k: case[k] for k in ("seed", "id", "source", "mesh", "eligible", "before", "after")}
        for arm in ARMS:
            entry[arm] = evaluate(path/arm, arm, row, case, payload, links, top, mesh, frozen, ref)
        rows.append(entry)
        save(path/"result.json", entry)
        if len(rows) % 6 == 0:
            print(len(rows), "of 60", round(time.monotonic()-start, 1), flush=True)
            if sum(p.stat().st_size for p in out.rglob("*") if p.is_file()) > 1020*2**20:
                raise RuntimeError("disk cap")
        if resource.getrusage(resource.RUSAGE_SELF).ru_maxrss > 512*1024:
            raise RuntimeError("scoring memory cap")
    if digest(EXE) != binary or len(rows) != 60:
        raise ValueError("decoder changed or incomplete matrix")
    results = {s: summary([r for r in rows if r["seed"] == s]) for s in (17, 29, 43)}
    save(out/"scores.json", dict(format="sheet-budget-v1", control=B33, binary=binary, rows=rows,
                                 results=results, seconds=time.monotonic()-start,
                                 advance=all(r["advance"] for r in results.values())))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    study(parser.parse_args().out)
