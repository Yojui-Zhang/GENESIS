"""B32 offline only. Score native center proposals on immutable B20 mesh replays."""
import argparse
import json
from pathlib import Path
import subprocess
from time import monotonic

import igl
import numpy as np
from scipy.spatial import cKDTree
import trimesh

from genesis_lite.gre.data import digest
from genesis_lite.gre.layers.face_links import SHIFT, read_topology
from genesis_lite.gre.layers.metrics import audit
from genesis_lite.io import atomic_bytes
from audit_layer_matches import controls
from probe_patch_insert import boundary
from probe_rim_clearance import VALIDATION, measured_positions
from probe_sheets import EXE, sample


def apply(mesh, moves, measured, pitch):
    dist, fixed = cKDTree(mesh.vertices).query(measured)
    if np.any(dist > 1e-10) or len(np.unique(fixed)) != len(fixed):
        raise ValueError("missing measurement")
    ids = np.array([m["vertex"] for m in moves], dtype=int)
    if not len(ids):
        return mesh, "unchanged"
    if (ids.min() < 0 or ids.max() >= len(mesh.vertices) or len(np.unique(ids)) != len(ids)
            or np.isin(ids, fixed).any() or np.isin(ids, boundary(mesh)).any()):
        raise ValueError("invalid or protected center")
    target = np.array([m["target"] for m in moves])
    local = (target+1)/pitch-SHIFT-np.array([m["cell"] for m in moves])
    distance = np.linalg.norm(target-mesh.vertices[ids], axis=1)/pitch
    if (not np.isfinite(local).all() or local.min() < 1e-6 or local.max() > 1-1e-6
            or distance.min() <= 1e-6-1e-9 or distance.max() > .25+1e-9):
        raise ValueError("invalid center displacement")
    vertices = mesh.vertices.copy()
    vertices[ids] = target
    new = trimesh.Trimesh(vertices, mesh.faces.copy(), process=False)
    if (not np.array_equal(new.faces, mesh.faces) or new.body_count != mesh.body_count
            or not np.array_equal(new.vertices[fixed], mesh.vertices[fixed])):
        raise ValueError("changed topology or measurements")
    if np.any((mesh.face_normals*new.face_normals).sum(1) < .8-1e-8):
        return mesh, "turn"
    if any(audit(new).values()):
        return mesh, "audit"
    return new, "measured"


def metrics(mesh, ref, row):
    mesh = trimesh.Trimesh(mesh.vertices*row["scale"]+row["center"], mesh.faces, process=False)
    forward = sample(ref, mesh)[0]
    r, p = (forward <= 5).mean(), (sample(mesh, ref)[0] <= 5).mean()
    sq = igl.point_mesh_squared_distance(mesh.triangles_center, ref.vertices, ref.faces)[0]
    return dict(forward_mm=float(forward.mean()), reverse_mm=float(np.average(np.sqrt(sq)*1000,
                weights=mesh.area_faces)), f5=float(2*p*r/max(p+r, 1e-15)))


def inspect(root, row, out, exe=EXE):
    seed, name = row["seed"], row["id"]
    base = root/f"{seed}-64"/name
    payload, labels = base/"scan/crossings.bin", base/"output/predicted.gxl"
    top = read_topology(payload, labels, payload_sha=row["payload"], links_sha=row["predicted"])
    dest = out/f"{seed}-{name}"
    result = dict(seed=seed, id=name, source=row["source"], clear=not row["reference"]["intersection_pairs"])
    try:
        subprocess.run([exe, "decode", payload, dest, "--directed", "--sheet", "--links", labels,
                        "--rim-tips", "--rim-contour", "--probe-qef", "--no-preview"], check=True, timeout=120, stderr=subprocess.PIPE, text=True)
    except subprocess.CalledProcessError as error:
        if "face budget exceeded" in error.stderr:
            return dict(result, status="unknown", reason="face budget")
        raise RuntimeError(error.stderr) from error
    except subprocess.TimeoutExpired:
        return dict(result, status="unknown")
    if digest(dest/"mesh.obj") != row["mesh"]:
        raise ValueError("baseline replay mismatch")
    info = json.loads((dest/"report.json").read_text())
    mesh = trimesh.load_mesh(dest/"mesh.obj", process=False)
    moves = info["qef_proposals"]
    new, status = apply(mesh, moves, measured_positions(top), 2/(top.edges.side-1))
    source = VALIDATION/(name+".npz")
    if digest(source) != row["source"]:
        raise ValueError("changed source")
    with np.load(source, allow_pickle=False) as data:
        ref = trimesh.Trimesh(data["v"], data["f"], process=False)
    before = metrics(mesh, ref, row)
    if abs(before["f5"]-row["f5"]) > 1e-12:
        raise ValueError("changed baseline metric")
    after = metrics(new, ref, row) if new is not mesh else before
    return dict(result, status=status, before=before, after=after, eligible=info["qef_eligible"],
                proposed=len(moves), ms=info["ms"], peak_kib=info["peak_kib"], mesh=row["mesh"],
                report=digest(dest/"report.json"))


def confirmation(runs, diagnostic, count=20):
    excluded = {r["id"] for r in diagnostic}
    used = {r["source"] for r in diagnostic}
    groups = {}
    for run in runs:
        for row, _ in run["pairs"]:
            if ("mesh" not in row or row["id"] in excluded or row["source"] in used
                    or row["grid"] != 64 or row["pieces"] != row["reference_pieces"]
                    or any(r[k] for r in (row, row["reference"])
                           for k in ("nonmanifold_vertices", "intersection_pairs"))):
                continue
            groups.setdefault((row["source"], row["id"]), {})[row["seed"]] = row
    chosen = []
    for (source, _), by_seed in sorted(groups.items()):
        if source in used or set(by_seed) != {17, 29, 43}:
            continue
        used.add(source)
        chosen.extend(by_seed[s] for s in sorted(by_seed))
        if len(chosen) == count*3:
            return chosen
    raise ValueError("insufficient disjoint garments")


def main():
    parser = argparse.ArgumentParser()
    for key in ("base", "nested", "out"):
        parser.add_argument(key, type=Path)
    parser.add_argument("--confirm", action="store_true", help="B33 disjoint B20 controls")
    parser.add_argument("--frozen-binary", type=Path, help="archived B32 decoder, verified before execution")
    args = parser.parse_args()
    hashes, doc, rows = controls(args.base, args.nested, pinned=True)
    exe = (args.frozen_binary or EXE).resolve()
    binary = digest(exe)
    if (args.confirm or args.frozen_binary) and binary != "e96fdbca47f235af17f3a54375c3866d60f89d59e7ba27c1bdd4f18ff18aab30":
        raise ValueError("expected frozen B32 binary")
    if args.confirm:
        selected = confirmation(json.loads(args.base.read_text())["runs"], rows.values())
    else:
        selected = [rows.pop((c["seed"], c["id"])) for c in doc["cases"]]
        if rows:
            raise ValueError("incomplete diagnostic cohort")
    args.out.mkdir()
    start = monotonic()
    cases = []
    for row in selected:
        cases.append(inspect(args.base.parent, row, args.out, exe))
    if hashes != [digest(args.base), digest(args.nested)] or digest(exe) != binary:
        raise ValueError("changed inputs")
    report = dict(stage="B33" if args.confirm else "B32", inputs=hashes, binary=binary, cases=cases, seconds=monotonic()-start)
    atomic_bytes(args.out/"audit.json", json.dumps(report, indent=2, allow_nan=False).encode())


if __name__ == "__main__":
    main()
