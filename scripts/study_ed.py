"""E1. Fixed validation-set resolution sweep. Never publishes to a world."""
import argparse
import json
import subprocess
import time
from collections import Counter
from pathlib import Path
from statistics import mean

import trimesh

from form_quality import BIN, DATA, source_mesh
from genesis_lite.gre.data import digest
from genesis_lite.gre.layers.forms import records
from genesis_lite.gre.layers.metrics import mesh_metrics, off_axis, views
from genesis_lite.io import atomic_bytes

EXE = BIN / "genesis-crossings"
SIDES = ("32", "64", "128")


def save(path, obj):
    atomic_bytes(path, json.dumps(obj, allow_nan=False, indent=2).encode())


def measure(folder, side, ref, target):
    dest = folder / side
    cmd = [EXE, "encode", folder / "triangles.f32", dest, "--side", side, "--directed", "--no-preview"]
    start = time.monotonic()
    try:
        run = subprocess.run(cmd, timeout=60, text=True, capture_output=True)
    except subprocess.TimeoutExpired:
        return dict(status="unknown", reason="timeout")
    wall = time.monotonic() - start
    if run.returncode:
        return dict(status="reject" if run.returncode == 1 and run.stderr.strip() else "unknown",
                    reason=run.stderr.strip() or str(run.returncode), wall_s=wall)
    report = json.loads((dest / "report.json").read_text())
    if report["side"] != int(side):
        raise ValueError("unexpected side")
    obj = dest / "mesh.obj"
    mesh = trimesh.load_mesh(obj, process=False)
    scores = mesh_metrics(ref, mesh, check_geometry=True)
    scores.update(views(target, off_axis(mesh), float(ref.extents.max())))
    payload = dest / "crossings.bin"
    return dict(status="valid" if scores["valid"] else "invalid", wall_s=wall,
                bytes=payload.stat().st_size, peak_kib=report["peak_kib"],
                mesh=digest(obj), payload=digest(payload), **scores)


def summary(cases):
    result = {}
    for side in SIDES:
        rows = [c["methods"][side] for c in cases]
        valid = [r for r in rows if r["status"] == "valid"]
        result[side] = dict(counts=dict(Counter(r["status"] for r in rows)),
                            match=sum(r["match"] for r in valid),
                            peak_kib=max((r["peak_kib"] for r in rows if "peak_kib" in r), default=None))
        for key in ("f025", "f05", "silhouette"):
            result[side][key] = sum(r[key] for r in valid) / len(rows)
        for key in ("bytes", "wall_s"):
            values = [r[key] for r in rows if key in r]
            result[side][key] = mean(values) if values else None
    for side in ("32", "128"):
        pairs = [(c["id"], c["methods"]["64"], c["methods"][side]) for c in cases]
        common = [(i, a, b) for i, a, b in pairs if a["status"] == b["status"] == "valid"]
        lost = [i for i, a, b in pairs if a["status"] == "valid" and b["status"] != "valid"]
        topology = [i for i, a, b in pairs if a.get("match") and not b.get("match")]
        unknown = [i for i, a, b in pairs if b["status"] == "unknown" and a["status"] != "unknown"]
        result[side].update(lost=lost, topology_losses=topology, new_unknown=unknown, paired=len(common),
                            f025_regressions=[i for i, a, b in common if a["match"] and b["f025"] < a["f025"]],
                            reference=not (lost or topology or unknown) and result[side]["f025"] > result["64"]["f025"])
        if common:
            for key in ("mean_pct", "p95_pct", "degrees"):
                result[side][key+"_64_then_candidate"] = [mean(pair[k][key] for pair in common) for k in (1, 2)]
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    out = parser.parse_args().out
    pinned = {path: h for h, path in (s.split() for s in Path("configs/studio_e0.sha256").read_text().splitlines())}
    sources = [DATA/"manifest.json", EXE]
    def check_inputs():
        if any(digest(p) != pinned[str(p)] for p in sources):
            raise ValueError("E1 data or binary changed")
    check_inputs()
    rows = records(DATA, "val")
    if len(rows) != 36:
        raise ValueError("wrong validation size")
    out.mkdir(parents=True)
    cases = []
    for row in rows:
        ref = source_mesh(row)
        target = off_axis(ref)
        name = row["source"]["id"]
        folder = out / name
        folder.mkdir()
        ref.triangles.astype("<f4").tofile(folder / "triangles.f32")
        methods = {s: measure(folder, s, ref, target) for s in SIDES}
        case = dict(id=name, label=row["source"]["object"], source=row["hashes"]["mesh.npz"],
                    pieces=int(ref.body_count), euler=int(ref.euler_number), methods=methods)
        save(folder / "case.json", case)
        cases.append(case)
        print(name, *(methods[s]["status"] for s in SIDES), flush=True)
        if sum(f.stat().st_size for f in out.rglob("*") if f.is_file()) > 2**31:
            raise RuntimeError("disk budget exceeded")
    check_inputs()
    report = dict(format="studio-ed-v1", split="val", seed=123, hashes={str(p):digest(p) for p in sources},
                  cases=cases, summary=summary(cases))
    save(out / "scores.json", report)
    print(json.dumps(report["summary"], indent=2))


if __name__ == "__main__":
    main()
