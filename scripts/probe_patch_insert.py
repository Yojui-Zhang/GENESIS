"""B27 offline evaluation. Subdivide existing faces, leaving all old edges intact."""
import argparse
from collections import Counter
import json
from pathlib import Path
from time import monotonic

import igl
import numpy as np
from scipy.spatial import cKDTree
import trimesh

from genesis_lite.gre.data import digest
from genesis_lite.gre.layers.face_links import SHIFT
from genesis_lite.gre.layers.metrics import audit
from genesis_lite.io import atomic_bytes
if __package__:
    from .fragment_extent import extent
    from .audit_layer_matches import choose, controls, observations, propose
else:
    from fragment_extent import extent
    from audit_layer_matches import choose, controls, observations, propose


def select(mesh, vertex, point, direction, pitch, detail=False):
    ids = np.flatnonzero((mesh.faces == vertex).any(1))
    normals = mesh.face_normals[ids]
    height = ((point-mesh.triangles[ids, 0])*normals).sum(1)
    distance = abs(height)/pitch
    valid = (normals@direction >= .8) & (distance > 1e-6) & (distance <= .25)
    if not valid.any():
        if detail:
            oriented = distance[normals@direction >= .8]
            return None, ("normal" if not len(oriented) else "coplanar" if oriented.min() <= 1e-6 else "far")
        return None, "plane"
    ids, normals, height = ids[valid], normals[valid], height[valid]
    foot = point-height[:, None]*normals
    weights = trimesh.triangles.points_to_barycentric(mesh.triangles[ids], foot)
    pick = choose(np.where((weights >= .05).all(1), abs(height)/pitch, np.inf))
    if pick is None:
        if detail:
            best = weights.min(1).max()
            return None, "outside" if best < 0 else "edge" if best < .05 else "tie"
        return None, "outside_or_tied"
    face = int(ids[pick])
    tri = mesh.triangles[face]
    child = np.cross(np.roll(tri, -1, axis=0)-tri, point-tri)
    length = np.linalg.norm(child, axis=1)
    if (length == 0).any() or np.any(child@normals[pick] < .8*length):
        return None, "turn"
    return face, "accepted"


def subdivide(mesh, edits):
    ids = list(edits)
    new = np.arange(len(mesh.vertices), len(mesh.vertices)+len(ids))
    old = mesh.faces[ids]
    children = np.column_stack((old.ravel(), np.roll(old, -1, axis=1).ravel(), new.repeat(3)))
    return trimesh.Trimesh(np.vstack((mesh.vertices, list(edits.values()))),
                           np.vstack((np.delete(mesh.faces, ids, axis=0), children)), process=False)


def boundary(mesh):
    return mesh.edges_unique[np.bincount(mesh.edges_unique_inverse) == 1]


def eligible(mesh, candidate):
    return (np.array_equal(mesh.vertices, candidate.vertices[:len(mesh.vertices)])
            and np.array_equal(boundary(mesh), boundary(candidate))
            and mesh.body_count == candidate.body_count
            and not any(audit(candidate).values()))


def metrics(old, new, ids, ref, pitch, scale):
    from probe_sheets import sample
    def distances(points, target, faces):
        return np.sqrt(igl.point_mesh_squared_distance(points, np.asarray(target.vertices), faces)[0])
    def one(mesh, subset):
        p, r = [(sample(a, b)[0] <= 5/scale).mean() for a, b in [(mesh, ref), (ref, mesh)]]
        reverse = distances(mesh.triangles_center[subset], ref, np.asarray(ref.faces))
        return dict(f5=float(2*p*r/max(p+r, 1e-15)),
                    reverse_mm=float(np.average(reverse, weights=mesh.area_faces[subset])*scale*1000),
                    forward_mm=float(distances(pts, mesh, np.asarray(mesh.faces)).mean()*scale*1000)
                    if len(pts) else None)
    pts = ref.triangles_center[distances(ref.triangles_center, old, old.faces[ids]) <= pitch]
    return dict(reference_points=len(pts), before=one(old, ids), after=one(new, slice(-3*len(ids), None)))


def nearest(mesh, face_ids, point, direction, pitch):
    faces = mesh.faces[face_ids]
    if not len(faces):
        raise ValueError("missing component")
    sq, index, hit = igl.point_mesh_squared_distance(point[None, :], np.asarray(mesh.vertices), faces)
    if index[0] < 0 or not np.isfinite(sq[0]) or sq[0] < 0:
        raise ValueError("invalid projection")
    edges = mesh.edges_unique_inverse.reshape(-1, 3)[face_ids].ravel()
    freq = np.bincount(edges, minlength=len(mesh.edges_unique))
    a, b = mesh.vertices[mesh.edges_unique[freq == 1]].transpose(1, 0, 2)
    v = b-a
    if len(a):
        u = np.clip(((hit-a)*v).sum(1)/(v*v).sum(1), 0, 1)
        rim = np.linalg.norm(a+u[:, None]*v-hit, axis=1).min() <= 1e-7*pitch
    else:
        rim = False
    return dict(distance=float(np.sqrt(sq[0])/pitch), rim=bool(rim),
                dot=float(mesh.face_normals[face_ids[index[0]]]@direction))


def winding(mesh, ids):
    """Separate directed edge conflicts from geometrically sharp turns."""
    edges = {}
    for face in ids:
        a, b, c = mesh.faces[face]
        for i, j in ((a, b), (b, c), (c, a)):
            edges.setdefault((min(i, j), max(i, j)), []).append((i < j, face))
    counts = dict(rim=0, nonmanifold=0, conflict=0, fold=0)
    normals = mesh.face_normals
    for pair in edges.values():
        if len(pair) == 1:
            counts["rim"] += 1
        elif len(pair) > 2:
            counts["nonmanifold"] += 1
        elif pair[0][0] == pair[1][0]:
            counts["conflict"] += 1
        elif normals[pair[0][1]] @ normals[pair[1][1]] <= 0:
            counts["fold"] += 1
    return counts


def support(mesh, ids, point, direction, pitch):
    normals = mesh.face_normals[ids]
    triangles = mesh.triangles[ids]
    height = ((point-triangles[:, 0])*normals).sum(1)
    foot = point-height[:, None]*normals
    weights = trimesh.triangles.points_to_barycentric(triangles, foot)
    if not np.isfinite(weights).all():
        raise ValueError("degenerate face")
    mask = (abs(height) <= .25*pitch) & (weights >= .05).all(1)
    dots = normals[mask] @ direction
    return dict(covered=bool(len(dots)), aligned=bool((dots >= .8).any()),
                opposite=bool((dots <= -.8).any()))


def inspect(root, nested, row, case, mode="insert"):
    from probe_rim_clearance import measured_positions, VALIDATION
    name, seed = row["id"], row["seed"]
    base = root/f"{seed}-64"/name
    top, labels, sizes, points, axes, extra, dirs, _ = observations(
        base, nested/f"{seed}-{name}"/"local", row, case)
    path = base/"output/mesh.obj"
    if digest(path) != row["mesh"]:
        raise ValueError("changed mesh")
    mesh = trimesh.load_mesh(path, process=False)
    coverage = mode in ("coverage", "extent")
    diagnose = mode != "insert"
    if diagnose and len(mesh.faces) > 120000:
        return dict(id=name, seed=seed, status="unknown")
    dist, vertices = cKDTree(mesh.vertices).query(measured_positions(top))
    if dist.max() > 1e-10 or len(np.unique(vertices)) != len(vertices):
        raise ValueError("unbound measured point")
    used = np.flatnonzero(sizes[labels] > 1)
    small = used[labels[used] != sizes.argmax()]
    pitch = 2/(top.edges.side-1)
    edits, seen, stats, mapping = {}, set(), Counter(), []
    diagnostics = []
    if diagnose:
        from scipy.sparse.csgraph import connected_components
        from scipy.sparse import coo_matrix
        edges = mesh.edges_unique
        adj = coo_matrix((np.ones(len(edges)), edges.T), shape=(len(mesh.vertices),)*2)
        _, component = connected_components(adj, directed=False)
        assignment = {k: np.unique(component[vertices[labels[used] == k]]) for k in np.unique(labels[used])}
        if any(len(v) != 1 for v in assignment.values()) or len(np.unique(list(assignment.values()))) != len(assignment):
            raise ValueError("mesh component mismatch")
        parts = {k: np.flatnonzero(component[mesh.faces[:, 0]] == v[0]) for k, v in assignment.items()}
    if coverage:
        fragments = {}
        for k in np.unique(labels[small]):
            ids = parts[k]
            fragments[int(k)] = dict(faces=len(ids), hits=[], **winding(mesh, ids))
    for i in small:
        vertex = vertices[np.searchsorted(used, i)]
        if coverage:
            ids = parts[labels[i]]
            fan = ids[(mesh.faces[ids] == vertex).any(1)]
            n = top.edges.normal[i].astype(float)
            hit = dict(hit=int(i), aligned=bool((mesh.face_normals[fan] @ (n/np.linalg.norm(n)) >= .8).any()))
            fragments[int(labels[i])]["hits"].append(hit)
        j = propose(points[i], axes[i], top.edges.normal[i], extra, dirs)["B"]
        if j is None:
            stats["abstain"] += 1
            continue
        point = (extra[j]+SHIFT)*pitch-1
        if coverage:
            hit.update(proposal=j, projection=support(mesh, ids, point, dirs[j], pitch))
            if mode == "extent":
                hit["extent"] = extent(mesh.triangles[ids], point, dirs[j], pitch)
            continue
        face, reason = select(mesh, vertex, point, dirs[j], pitch, diagnose)
        if diagnose:
            diagnostics.append(dict(hit=int(i), proposal=j, reason=reason,
                small=nearest(mesh, parts[labels[i]], point, dirs[j], pitch),
                main=nearest(mesh, parts[sizes.argmax()], point, dirs[j], pitch)))
            continue
        if face is not None:
            if face in edits or j in seen:
                reason = "duplicate"
            else:
                edits[face] = point
                seen.add(j)
                mapping.append([int(i), j, face])
        stats[reason] += 1
    if coverage:
        return dict(id=name, seed=seed, clear=not row["reference"]["intersection_pairs"],
                    fragments=fragments, status=mode)
    if diagnose:
        return dict(id=name, seed=seed, clear=not row["reference"]["intersection_pairs"],
                    observations=diagnostics, status="diagnostic")
    record = dict(id=name, seed=seed, decisions=stats, mapping=mapping)
    if not edits:
        return dict(record, status="unchanged")
    candidate = subdivide(mesh, edits)
    if not eligible(mesh, candidate):
        return dict(record, status="fallback")
    # Load source only after the complete edit and independent geometry gate.
    source = VALIDATION/(name+".npz")
    if digest(source) != row["source"]:
        raise ValueError("changed source")
    with np.load(source, allow_pickle=False) as data:
        ref = trimesh.Trimesh((data["v"]-row["center"])/row["scale"], data["f"], process=False)
    return dict(record, status="measured", **metrics(mesh, candidate, list(edits), ref, pitch, row["scale"]))


def main():
    parser = argparse.ArgumentParser()
    for key in ("base", "nested", "out"):
        parser.add_argument(key, type=Path)
    modes = parser.add_mutually_exclusive_group()
    parser.set_defaults(mode="insert")
    modes.add_argument("--extent", dest="mode", action="store_const", const="extent", help="B30 tangent bounds")
    modes.add_argument("--coverage", dest="mode", action="store_const", const="coverage", help="B29 full-fragment support")
    modes.add_argument("--diagnose", dest="mode", action="store_const", const="diagnose", help="B28 component-local distances")
    args = parser.parse_args()
    if args.out.exists():
        parser.error("new report required")
    start = monotonic()
    hashes, doc, rows = controls(args.base, args.nested)
    if args.mode in ("coverage", "extent") and hashes[1] != "1cc6cd8a3647993063879b46a5b12769f64600238679dc53a74414821cca853f":
        raise ValueError("changed B23")
    cases = []
    for case in doc["cases"]:
        row = rows.pop((case["seed"], case["id"]))
        cases.append(inspect(args.base.parent, args.nested.parent, row, case, args.mode))
    if rows or hashes != [digest(args.base), digest(args.nested)]:
        raise ValueError("incomplete or changed inputs")
    atomic_bytes(args.out, json.dumps(dict(inputs=hashes, seconds=monotonic()-start, cases=cases),
                                      allow_nan=False, indent=2).encode())


if __name__ == "__main__":
    main()
