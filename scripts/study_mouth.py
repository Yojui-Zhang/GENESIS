"""R9. Inspect frozen R8 meshes by cutting through the bore axis before slicing in Z."""
import json
from pathlib import Path
import sys

import numpy as np
import trimesh

from genesis_lite.io import digest
from study_offset import LEVELS, request
from study_refit import capacity, section_radii

PITCH = 2/23
EPS = 1e-7


def meridian(vertices, faces, angle):
    """Return Z extent and radial segments. Requires an unobstructed axis."""
    x, y, z = vertices.T
    u, v = np.cos(angle), np.sin(angle)
    side = u*y-v*x
    side[np.abs(side) < 1e-12] = 0
    radius = u*x+v*y
    # Include even tangential vertices in the extent, regardless of edge ownership.
    tangent = z[(side == 0) & (radius > 0)]
    signs = (side > 0)[faces]
    cut = faces[signs.any(1) & ~signs.all(1)]
    positive = side[cut] > 0
    i, j = np.nonzero(positive != np.roll(positive, 1, axis=1))
    a, b = cut[i, j], cut[i, j-1]
    lo, hi = np.minimum(a, b), np.maximum(a, b)
    t = side[lo]/(side[lo]-side[hi])
    points = np.column_stack([s[lo]+t*(s[hi]-s[lo]) for s in (radius, z)])
    segments = points.reshape(-1, 2, 2)
    if np.any((segments[:, 0, 0] > 0) != (segments[:, 1, 0] > 0)):
        raise ValueError("axis intersects surface")
    segments = segments[segments[:, 0, 0] > 0]
    heights = np.append(segments[:, :, 1], tangent)
    if not heights.size:
        raise ValueError("no radial support")
    return heights.min(), heights.max(), segments


def trace(vertices, faces, levels=LEVELS):
    angles = np.arange(128)*np.pi/64
    hits = np.full((len(levels), len(angles), 2), np.nan)
    counts = np.zeros(hits.shape[:2], dtype=int)
    bounds = np.zeros(hits.shape[:2])
    for j, angle in enumerate(angles):
        low, high, segments = meridian(vertices, faces, angle)
        for i, level in enumerate(levels):
            bounds[i, j] = max(low-level, level-high)
            a, b = segments.transpose(1, 0, 2)
            take = (a[:, 1] > level) != (b[:, 1] > level)
            a, b = a[take], b[take]
            t = (level-a[:, 1])/(b[:, 1]-a[:, 1])
            r = np.unique(np.round(a[:, 0]+t*(b[:, 0]-a[:, 0]), 10))
            counts[i, j] = len(r)
            if len(r) and len(r) % 2 == 0:
                hits[i, j] = r[:2]
    return hits, counts, bounds


def analyze(mesh, center, axes, expected):
    if capacity(mesh, center, PITCH) <= 1e-10:
        raise ValueError("not an open bore")
    vertices = mesh.vertices.copy()
    rays, counts, bounds = trace(vertices/PITCH - [*center, 0], mesh.faces)
    theta = np.arange(128)*np.pi/64
    ideal = 1/np.hypot(np.cos(theta)/axes[0], np.sin(theta)/axes[1])
    rows = []
    for i, level in enumerate(LEVELS):
        mesh.vertices[:, 2] = vertices[:, 2] - level*PITCH
        old = section_radii(mesh, center, 64)
        if (old is None) != (expected[i] is None):
            raise ValueError("R8 baseline mismatch")
        valid = np.isfinite(rays[i, :, 0])
        delta = bounds[i, ::2]
        index = int(delta.argmax())
        error = None if old is None or not valid[::2].all() else float(abs(old-rays[i, ::2]).max())
        status = "unknown"
        if old is None and delta[index] > EPS and counts[i, 2*index] == 0:
            status = "short"
        elif error is not None and error <= 1e-6:
            status = "matched"
        rows.append(dict(z=level, status=status, pair_error=error,
                         missing=int((~valid[::2]).sum()), shifted_missing=int((~valid[1::2]).sum()),
                         odd=int((counts[i] % 2).sum()),
                         inside_empty=int(((counts[i] == 0) & (bounds[i] <= EPS)).sum()),
                         witness_deg=index*360/64, deficit=float(delta[index]),
                         peak_mm=float(abs(rays[i, valid, 0]-ideal[valid]).max()*PITCH*1000) if valid.any() else None,
                         min_wall=float(np.diff(rays[i, valid], axis=1).min()) if valid.any() else None))
    mesh.vertices[:] = vertices
    return rows


def main(root, output):
    source = json.loads(Path("docs/results_reuse/r8_offset.json").read_bytes())
    cache, cases = {}, []
    for group in source["groups"]:
        for x in group:
            name = f"{x['seed']}-{x['radius']}-{x['arm']}"
            p = root/name
            if digest(p/"report.json") != x["seal"] or digest(p/"mesh.obj") != x["mesh"]:
                raise ValueError(f"asset mismatch {name}")
            r = json.loads((p/"report.json").read_bytes())
            req = request(x["seed"], x["radius"], x["arm"])
            if (r["request"] != req or r["mesh_sha256"] != x["mesh"] or r["grid_pitch"] != PITCH
                    or r["effective_axes"] != x["axes"] or r["status"] != "PASS"):
                raise ValueError(f"request mismatch {name}")
            key = x["mesh"]
            if key not in cache:
                mesh = trimesh.load_mesh(p/"mesh.obj", process=False)
                cache[key] = analyze(mesh, req["center"], x["axes"], x["levels_mm"])
            if any((row["status"] == "short" and ref is not None) or
                   (row["status"] == "matched" and ref is None)
                   for row, ref in zip(cache[key], x["levels_mm"])):
                raise ValueError("duplicate mismatch")
            cases.append([name, key])
    rows = [row for _, key in cases for row in cache[key]]
    stats = {k: sum(r["status"] == k for r in rows) for k in ("short", "matched", "unknown")}
    stats.update({k: sum(r[k] for r in rows) for k in ("odd", "inside_empty")})
    with output.open("x") as stream:
        json.dump(dict(stats=stats, cases=cases, meshes=cache), stream, indent=2, allow_nan=False)
        stream.write("\n")
    print(len(cache), stats)
    if stats["short"] != 48 or stats["matched"] != 132 or stats["odd"] or stats["inside_empty"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
