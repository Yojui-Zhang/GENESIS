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


def inspect(root, row, out):
    seed, name = row["seed"], row["id"]
    base = root/f"{seed}-64"/name
    payload, labels = base/"scan/crossings.bin", base/"output/predicted.gxl"
    top = read_topology(payload, labels, payload_sha=row["payload"], links_sha=row["predicted"])
    dest = out/f"{seed}-{name}"
    result = dict(seed=seed, id=name, clear=not row["reference"]["intersection_pairs"])
    try:
        subprocess.run([EXE, "decode", payload, dest, "--directed", "--sheet", "--links", labels,
                        "--rim-tips", "--rim-contour", "--probe-qef", "--no-preview"], check=True, timeout=120)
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


def main():
    parser = argparse.ArgumentParser()
    for key in ("base", "nested", "out"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    hashes, doc, rows = controls(args.base, args.nested, pinned=True)
    binary = digest(EXE)
    args.out.mkdir()
    start = monotonic()
    cases = []
    for case in doc["cases"]:
        row = rows.pop((case["seed"], case["id"]))
        cases.append(inspect(args.base.parent, row, args.out))
    if rows or hashes != [digest(args.base), digest(args.nested)] or digest(EXE) != binary:
        raise ValueError("changed inputs")
    report = dict(inputs=hashes, binary=binary, cases=cases, seconds=monotonic()-start)
    atomic_bytes(args.out/"audit.json", json.dumps(report, indent=2, allow_nan=False).encode())


if __name__ == "__main__":
    main()
