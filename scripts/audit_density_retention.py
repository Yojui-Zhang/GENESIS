"""B21. Test whether a retry retains oriented observations of every visible component."""
import argparse
import json
from pathlib import Path
from time import monotonic

import igl
import numpy as np
import trimesh

from genesis_lite.gre.data import digest
from genesis_lite.gre.layers.face_links import read_topology
from genesis_lite.io import atomic_bytes
if __package__:
    from .audit_sheet_errors import graph
    from .compare_density import accept, retry, summary
else:
    from audit_sheet_errors import graph
    from compare_density import accept, retry, summary


def support(points, normals, mesh, scale):
    """Diagnostic only. A nearby facing triangle need not belong to this layer."""
    radius = .005/scale
    triangles = np.asarray(mesh.triangles)
    lower, upper = triangles.min(axis=1)-radius, triangles.max(axis=1)+radius
    found = np.zeros(len(points), dtype=bool)
    for i, (point, normal) in enumerate(zip(points, normals, strict=True)):
        ids = np.flatnonzero(((lower <= point) & (point <= upper)).all(axis=1))
        ids = ids[mesh.face_normals[ids] @ normal > 0]
        if len(ids):
            dist, _, _ = igl.point_mesh_squared_distance(point[None, :], np.asarray(mesh.vertices),
                                                         np.asarray(mesh.faces)[ids])
            if not np.isfinite(dist[0]) or dist[0] < 0:
                raise ValueError("invalid triangle distance")
            found[i] = dist[0] <= radius**2
    return found


def retention(points, normals, component, mesh, scale, original=None):
    """Distances use the original metric scale. Reject unknown or degenerate geometry."""
    if (not len(points) or points.shape != normals.shape or len(points) != len(component)
            or points.ndim != 2 or points.shape[1] != 3 or not np.isfinite(points).all()
            or not np.isfinite(normals).all() or not np.isfinite(scale) or scale <= 0
            or not len(mesh.faces) or not np.isfinite(mesh.vertices).all()):
        raise ValueError("invalid observations")
    squared, index, _ = igl.point_mesh_squared_distance(points, np.asarray(mesh.vertices),
                                                        np.asarray(mesh.faces))
    if not np.isfinite(squared).all() or (index < 0).any() or (squared < 0).any():
        raise ValueError("invalid nearest surface")
    mm = np.sqrt(squared)*scale*1000.
    dot = np.einsum("ij,ij->i", mesh.face_normals[index], normals)
    if not np.isfinite(dot).all():
        raise ValueError("nonfinite normals")
    parts = []
    for label in np.unique(component):
        mask = component == label
        parts.append(dict(label=int(label), hits=int(mask.sum()), max_mm=float(mm[mask].max()),
                          distant=int((mm[mask] > 5).sum()), reversed=int((dot[mask] <= 0).sum())))
    report = dict(keep=bool((mm <= 5).all() and (dot > 0).all()), parts=parts)
    if original is not None:
        failed = (mm > 5) | (dot <= 0)
        low, high = [support(points[failed], normals[failed], target, scale)
                     for target in (original, mesh)]
        report["failures"] = [dict(index=int(i), component=int(component[i]), mm=float(mm[i]),
                                   dot=float(dot[i]), low=bool(a), high=bool(b))
                              for i, a, b in zip(np.flatnonzero(failed), low, high, strict=True)]
    return report


def inspect(root, low, high, diagnose):
    from probe_rim_clearance import measured_positions, positions

    name = low["id"]
    if not name.isascii() or not name.replace("_", "").isalnum() or low["seed"] not in (17, 29, 43):
        raise ValueError("invalid asset")
    if (low["grid"] != 64 or high["grid"] != 128 or
            any(low[k] != high[k] for k in ("id", "seed", "model", "scale", "center", "source"))):
        raise ValueError("unmatched observations")
    base, fine = [root/f"{low['seed']}-{side}"/name for side in (64, 128)]
    top = read_topology(base/"scan/crossings.bin", base/"output/predicted.gxl",
                        payload_sha=low["payload"], links_sha=low["predicted"])
    for folder, row in [(base, low), (fine, high)]:
        if digest(folder/"output/mesh.obj") != row["mesh"]:
            raise ValueError("mesh changed")
    labels, sizes = graph(top.hit, top.mate, len(top.edges.fraction))
    used = sizes[labels] > 1
    if int((sizes > 1).sum()) != low["pieces"] or int((~used).sum()) != low["unused_hits"]:
        raise ValueError("invalid component count")
    points = positions(base/"output", measured_positions(top))
    mesh = trimesh.load_mesh(fine/"output/mesh.obj", process=False)
    original = trimesh.load_mesh(base/"output/mesh.obj", process=False) if diagnose else None
    return dict(id=name, unused=low["unused_hits"], **retention(
        points, top.edges.normal[used], labels[used], mesh, low["scale"], original))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("audit", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--diagnose", action="store_true", help="B22 paired oriented support")
    args = parser.parse_args()
    if args.out.exists():
        parser.error("new report path required")
    sha = digest(args.audit)
    doc = json.loads(args.audit.read_text())
    reports = []
    for seed, run in zip((17, 29, 43), doc["runs"], strict=True):
        pairs = run["pairs"]
        if (run["seed"] != seed or len(pairs) != 173 or len({a["id"] for a, _ in pairs}) != 173):
            raise ValueError("incomplete comparison")
        checked, chosen, attempts = [], [], []
        start = monotonic()
        for a, b in pairs:
            if (a["seed"] != seed or retry(a, single=True, rescan=True, unlocked=True) != (b is not None)):
                raise ValueError("different retry rule")
            attempts.append(a)
            result = a
            if b is not None:
                attempts.append(b)
                if accept(b):
                    evidence = inspect(args.audit.parent, a, b, args.diagnose)
                    checked.append(evidence)
                    if evidence["keep"]:
                        result = b
            chosen.append(result)
        if {r["id"] for r in checked} != set(run["gains"]):
            raise ValueError("B20 gains do not match")
        metrics = summary(chosen, attempts)
        passed = all(metrics[k] > run["A"][k] for k in ("clean", "clear_clean"))
        reports.append(dict(seed=seed, seconds=monotonic()-start, D=metrics, checked=checked, passes=passed))
        print(seed, len(checked), metrics["clean"], metrics["clear_clean"], flush=True)
    if digest(args.audit) != sha:
        raise ValueError("input changed")
    atomic_bytes(args.out, json.dumps(dict(audit=sha, diagnose=args.diagnose, runs=reports), allow_nan=False, indent=2).encode())


if __name__ == "__main__":
    main()
