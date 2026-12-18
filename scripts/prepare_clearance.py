"""Precompute a rigid reference collision field. Source vertices stay outside the trained checkpoint."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import igl
from igl.copyleft.cgal import remesh_self_intersections
import numpy as np
from scipy.sparse import diags
import trimesh

from genesis_lite.gre.data import digest
from genesis_lite.io import atomic_bytes
from wear_samples import DATA
from fetch_garments import ROOT, LOCK, verify


def compensate(sdf, vertices, faces, n):
    """Local correction for protrusions that fall between grid samples.

    Evaluate the trilinear distance approximation at real surface witnesses.
    Every one of a witness's eight corners receives at least its positive
    overestimate. The resulting interpolant cannot overestimate there anymore.
    The final triangles are still audited separately.
    """
    adjustment = np.zeros(sdf.size, dtype=np.float32)
    pitch = 1.92/n
    def visit(points):
        xyz = (points[:, [1, 2, 0]] - [0, .86, 0]) / [pitch, -pitch, pitch]
        xyz += [(n//2-1)/2, (n-1)/2, (n-1)/2]
        ijk = np.floor(xyz).astype(int)
        if (ijk < 0).any() or (ijk >= [n//2-1, n-1, n-1]).any():
            raise ValueError("body not inside correction volume")
        r = xyz-ijk
        base = ijk @ np.array([n*n, n, 1])
        d = np.zeros(len(points))
        indices = []
        for i in range(8):
            corner = np.array([i//4, (i//2) % 2, i % 2])
            ids = base + corner @ [n*n, n, 1]
            d += np.where(corner, r, 1-r).prod(1)*sdf[ids]
            indices.append(ids)
        for ids in indices:
            np.maximum.at(adjustment, ids, d)
    visit(vertices)
    for start in range(0, len(faces), 4096):
        t = vertices[faces[start:start+4096]]
        visit(t.mean(1))
        visit(((t+t[:, [1, 2, 0]])*.5).reshape(-1, 3))
    return sdf - adjustment, dict(max_mm=float(adjustment.max()*1000),
                                  affected=int((adjustment>0).sum()), over_mm=int((adjustment>.001).sum()))


def reference(path, expected):
    # Retain the original disconnected indices at coincident vertices. A
    # single merged vertex would make two disjoint topological fans touch.
    source = trimesh.load(path, process=False, skip_materials=True)
    v = np.asarray(source.vertices)[:, (0, 2, 1)] * [1, -1, 1]
    f = np.asarray(source.faces)
    if not np.array_equal(np.unique(v, axis=0), expected) or not igl.is_vertex_manifold(f).all():
        raise ValueError("reference body correspondence lost")
    raw = v.copy()
    adj = igl.adjacency_matrix(f).astype(float)
    mean = diags(1./np.array(adj.sum(1)).ravel()) @ adj
    counts = []
    for step in range(13):
        hits = remesh_self_intersections(v, f, detect_only=True)[2]
        counts.append(len(hits))
        if not len(hits):
            break
        if step == 12:
            raise ValueError("collision reference still intersects")
        ids = np.unique(f[hits.ravel()])
        delta = .1 * ((mean @ v)[ids]-v[ids])
        v[ids] += delta/np.maximum(1., np.linalg.norm(delta, axis=1, keepdims=True)/.00025)
    d = np.linalg.norm(v-raw, axis=1)
    if d.max() > .002 or not igl.is_vertex_manifold(f).all():
        raise ValueError("reference correction outside the two millimetre budget")
    record = dict(method="local-fan-relaxation-v1", source=digest(path), intersection_pairs=counts,
                  changed=int((d>0).sum()), max_mm=float(d.max()*1000), mean_mm=float(d.mean()*1000))
    return v, f, record


def prepare(v, f, n, out, source, repair):
    mesh = trimesh.Trimesh(v, f, process=False)
    if not mesh.is_volume or not np.isfinite(v).all():
        raise ValueError("clearance field requires a closed outward-oriented body")
    v = np.ascontiguousarray(v, dtype="<f8")
    f = np.ascontiguousarray(f, dtype="<i4")
    grid = np.arange(n)-(n-1)/2
    axis = grid*(1.92/n)
    x, z = np.meshgrid(axis, .86-axis)
    values = []
    fn = igl.SignedDistanceType.SIGNED_DISTANCE_TYPE_PSEUDONORMAL
    depth = axis[n//4:n*3//4]
    # Chunk for machines without a large volume memory budget.
    for rows in np.array_split(depth, 8):
        q = np.concatenate([np.stack([x, np.full_like(x, y), z], -1).reshape(-1, 3) for y in rows])
        result = igl.signed_distance(q, v, f, fn)[0]
        if not np.isfinite(result).all():
            raise ValueError("non-finite signed distance")
        values.append(result.astype("<f4"))
    sdf = np.concatenate(values)
    if not (sdf.min() < 0 < sdf.max()):
        raise ValueError("no valid volume sampled")
    sdf, correction = compensate(sdf, v, f, n)
    inputs = {"body.f64": v, "triangles.i32": f, "distance.f32": sdf}
    for name, data in inputs.items():
        data.tofile(out/name)
    meta = dict(format="outfit-collider-v1", side=n, vertices=len(v), faces=len(f), units="m",
                center=[0., 0., .86], extent=[1.92, .96, 1.92], parent=source, repair=repair,
                digest=digest(out/"body.f64"), subvoxel_correction=correction,
                files={k: digest(out/k) for k in inputs})
    atomic_bytes(out/"manifest.json", json.dumps(meta, indent=2).encode())
    print(meta)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("out", type=Path)
    p.add_argument("--data", type=Path, default=DATA)
    p.add_argument("--side", type=int, default=160, choices=range(64, 385, 16))
    a = p.parse_args()
    source = json.loads((a.data/"index.json").read_text())
    path = a.data/"body.npz"
    if digest(path) != source["body"] or source["units"] != "m" or a.out.exists():
        raise ValueError("unexpected reference or destination")
    a.out.parent.mkdir(parents=True, exist_ok=True)
    base = "upstream/neutral_body/mean_all.obj"
    verify(ROOT/base, json.loads(LOCK.read_text())["files"][base])
    with np.load(path, allow_pickle=False) as data, TemporaryDirectory(dir=a.out.parent) as tmp:
        dest = Path(tmp)/"template"
        dest.mkdir()
        v, f, repair = reference(ROOT/base, data["v"])
        prepare(v, f, a.side, dest, source["body"], repair)
        dest.rename(a.out)


if __name__ == "__main__":
    main()
