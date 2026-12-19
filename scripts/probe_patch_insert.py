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
    from .audit_layer_matches import choose, controls, observations, propose
else:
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


def inspect(root, nested, row, case, diagnose=False):
    from probe_rim_clearance import measured_positions, VALIDATION
    name, seed = row["id"], row["seed"]
    base = root/f"{seed}-64"/name
    top, labels, sizes, points, axes, extra, dirs, _ = observations(
        base, nested/f"{seed}-{name}"/"local", row, case)
    path = base/"output/mesh.obj"
    if digest(path) != row["mesh"]:
        raise ValueError("changed mesh")
    mesh = trimesh.load_mesh(path, process=False)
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
    for i in small:
        j = propose(points[i], axes[i], top.edges.normal[i], extra, dirs)["B"]
        if j is None:
            stats["abstain"] += 1
            continue
        vertex = vertices[np.searchsorted(used, i)]
        point = (extra[j]+SHIFT)*pitch-1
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
    parser.add_argument("--diagnose", action="store_true", help="B28 component-local distances")
    args = parser.parse_args()
    if args.out.exists():
        parser.error("new report required")
    start = monotonic()
    hashes, doc, rows = controls(args.base, args.nested)
    cases = []
    for case in doc["cases"]:
        row = rows.pop((case["seed"], case["id"]))
        cases.append(inspect(args.base.parent, args.nested.parent, row, case, args.diagnose))
    if rows or hashes != [digest(args.base), digest(args.nested)]:
        raise ValueError("incomplete or changed inputs")
    atomic_bytes(args.out, json.dumps(dict(inputs=hashes, seconds=monotonic()-start, cases=cases),
                                      allow_nan=False, indent=2).encode())


if __name__ == "__main__":
    main()
