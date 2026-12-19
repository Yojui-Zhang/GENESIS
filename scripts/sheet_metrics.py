"""Shared offline sheet measurements, without importing training backends."""
from pathlib import Path

import igl
import numpy as np
import trimesh

from genesis_lite.gre.layers.face_links import SHIFT

EXE = Path("build/runtime/bin/genesis-crossings")
VALIDATION = Path("workspace/p3/drapes-b01-val")


def sample(a, b):
    pts, idx = trimesh.sample.sample_surface(a, 8192, seed=291)
    d, face, _ = igl.point_mesh_squared_distance(pts, np.asarray(b.vertices), np.asarray(b.faces))
    cos = (a.face_normals[idx]*b.face_normals[face]).sum(-1)
    return np.sqrt(d)*1000, cos


def measured_positions(top):
    """Replay native order-preserving sub-grid clamping before matching each used hit."""
    data = top.edges
    fraction = data.fraction.astype(float)
    eps = max(.0003, data.side*2e-6)
    freq = np.diff(data.offsets)
    for i in np.flatnonzero(freq > 1):
        start, end = data.offsets[i:i+2]
        previous = 0.
        for k in range(start, end):
            previous = fraction[k] = min(max(fraction[k], previous+eps), 1-(end-k)*eps)
    hits = np.repeat(data.edges, freq, axis=0)
    xyz = hits[:, :3].astype(float)
    xyz[np.arange(len(hits)), hits[:, 3]] += fraction.clip(eps, 1-eps)
    used = np.unique(top.hit[top.mate >= 0])
    return (xyz[used]+SHIFT)*2/(data.side-1)-1


def boundary(mesh):
    return mesh.edges_unique[np.bincount(mesh.edges_unique_inverse) == 1]
