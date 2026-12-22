"""R7. Offline paired evaluation of existing native guidance, no world admission."""
import json
import math
from pathlib import Path
import subprocess
import tempfile

import numpy as np
import trimesh

from genesis_lite.io import digest
from study_refit import capacity, radial, section_radii

BIN = Path("build/ed/runtime/genesis-sections")
MODEL = Path("workspace/ed/section-model")
R6 = json.loads(Path("docs/results_reuse/r6_live.json").read_bytes())


def request(seed, radius, arm):
    growth = .35
    if arm == "B":
        growth = min(growth, max(0., (radius + .06) / math.cos(math.pi / 48) - 1.2))
    req = dict(format="section-request-v1", profile="scaled", seed=seed, height="flat",
               center=[.85, .1], axes=[2.8, 1.2], detail="adaptive", original_first=True,
               pin=dict(radius=radius, gap=.06, growth=0. if arm == "locked" else growth, guide=True),
               wall=dict(minimum=.75, allowance=1., guide=True))
    if arm == "limited":
        req["max_tests"] = 1
    return req


def inspect_mesh(folder, r):
    for name, key in (("mesh.obj", "mesh"), ("gauge/mesh.obj", "gauge"), ("coarse.f32", "field")):
        if digest(folder/name) != r[key+"_sha256"]:
            raise ValueError(f"invalid {name} hash")
    mesh = trimesh.load_mesh(folder/"mesh.obj", process=False)
    req, pitch = r["request"], r["grid_pitch"]
    rays = section_radii(mesh, req["center"], 64)
    if rays is None or not np.isfinite(rays).all():
        raise ValueError("invalid radial sections")
    free = capacity(mesh, req["center"], pitch)
    margin = free - (req["pin"]["radius"] + req["pin"]["gap"]) * pitch
    wall = float(np.diff(rays).min())
    valid = (r["topology"] and r["components"] == [0] and mesh.is_watertight
             and wall >= .75 and r["support"]["max_shift"] <= 1
             and abs(free-r["channel_radius"]) <= 1e-10 and margin > 1e-10)
    return dict(valid=bool(valid), mesh=r["mesh_sha256"], wall=wall, margin_mm=1000*margin,
                shape_mm=1000*pitch*radial(rays, req["axes"]),
                effective_mm=1000*pitch*radial(rays, r["effective_axes"]),
                surface_mm=1000*(free-min(r["effective_axes"])*pitch),
                probe_mm=[1000*(free-1.21*pitch/math.cos(angle))
                          for angle in (0., math.pi/48, math.pi/96)])


def evaluate(root, seed, radius, arm, *, make_request=request, binary=BIN):
    req = make_request(seed, radius, arm)
    folder = root/f"{seed}-{radius}-{arm}"
    path = root/(folder.name+".json")
    path.write_text(json.dumps(req))
    p = subprocess.run([binary, MODEL, R6["manifest"], path, folder, "--receipt"],
                       capture_output=True, text=True, timeout=20)
    if p.returncode not in (0, 2, 3):
        raise RuntimeError(p.stderr)
    seal, status = p.stdout.split()
    report = folder/"report.json"
    r = json.loads(report.read_bytes())
    if (digest(report) != seal or r["request"] != req or r["manifest_sha256"] != R6["manifest"]
            or status != r["status"] or p.returncode != {"PASS": 0, "FAIL": 2, "UNVERIFIED": 3}[status]):
        raise ValueError("receipt mismatch")
    return score(folder, req, arm, seal, r)


def score(folder, req, arm, seal, r):
    seed, radius, status = req["seed"], req["pin"]["radius"], r["status"]
    row = dict(seed=seed, radius=radius, arm=arm, growth=req["pin"]["growth"],
               seal=seal, status=status, reason=r.get("reason"), axes=r["effective_axes"],
               refit="original_attempt" in r, conflict=r.get("original_attempt", {}).get("confirmed_conflict", False),
               ms=r["elapsed_ms"], peak_kib=r["peak_kib"],
               bytes=sum(f.stat().st_size for f in folder.rglob("*") if f.is_file()))
    if status == "PASS":
        row.update(inspect_mesh(folder, r))
    elif any(folder.rglob("*.obj")) or "mesh_sha256" in r or "gauge_sha256" in r:
        raise ValueError("rejected geometry published")
    elif (folder/"coarse.f32").exists() and digest(folder/"coarse.f32") != r["field_sha256"]:
        raise ValueError("invalid diagnostic field")
    return row


def passes(a, b):
    if not all(x["status"] == "PASS" and x["valid"] for x in (a, b)):
        return False
    if a["radius"] == .8:
        return not (a["refit"] or b["refit"]) and a["mesh"] == b["mesh"]
    return all(x["conflict"] for x in (a, b)) and b["shape_mm"] <= .75*a["shape_mm"]


def main():
    if digest(BIN) != R6["binary"] or digest(MODEL/"manifest.json") != R6["manifest"]:
        raise ValueError("R6 baseline changed")
    root = Path(tempfile.mkdtemp(prefix="growth-", dir="workspace/phase3"))
    print(root, flush=True)
    rows, checks = [], []
    for seed in (17, 29, 43):
        for radius in (.8, 1.19, 1.32):
            pair = [evaluate(root, seed, radius, arm) for arm in "AB"]
            rows.extend(pair)
            checks.append(passes(*pair))
    for arm, expected in (("locked", "FAIL"), ("limited", "UNVERIFIED")):
        row = evaluate(root, 17, 1.19, arm)
        rows.append(row)
        checks.append(row["status"] == expected)
    result = dict(binary=R6["binary"], manifest=R6["manifest"], checks=checks, rows=rows)
    (root/"result.json").write_text(json.dumps(result, indent=2, allow_nan=False)+"\n")
    print(checks)
    if not all(checks) or sum(p.stat().st_size for p in root.rglob("*") if p.is_file()) > 256*2**20:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
