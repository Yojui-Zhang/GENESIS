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


def retention(points, normals, component, mesh, scale):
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
    return dict(keep=bool((mm <= 5).all() and (dot > 0).all()), parts=parts)


def inspect(root, low, high):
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
    return dict(id=name, unused=low["unused_hits"], **retention(
        points, top.edges.normal[used], labels[used], mesh, low["scale"]))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("audit", type=Path)
    parser.add_argument("out", type=Path)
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
                    evidence = inspect(args.audit.parent, a, b)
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
    atomic_bytes(args.out, json.dumps(dict(audit=sha, runs=reports), allow_nan=False, indent=2).encode())


if __name__ == "__main__":
    main()
