from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
import io
import numpy as np
from scipy.ndimage import distance_transform_edt
from skimage.measure import marching_cubes
from ..io import atomic_bytes
from ..world.mesh import Mesh


def validate_field(field: np.ndarray, *, solid: bool = False) -> np.ndarray:
    a = np.asarray(field, dtype=np.float32)
    if a.ndim != 3 or len(set(a.shape)) != 1 or a.shape[0] < 8 or not np.isfinite(a).all():
        raise ValueError('expected finite cubic signed field, at least 8 samples per axis')
    if solid:
        if not (a.min() < 0 < a.max()):
            raise ValueError('empty or full implicit geometry')
        if any(np.any(np.take(a, [0, -1], axis=i) <= 0) for i in range(3)):
            raise ValueError('surface intersects field boundary')
    return a


def signed_distance(inside: np.ndarray) -> np.ndarray:
    mask = np.asarray(inside, dtype=bool)
    if mask.ndim != 3 or len(set(mask.shape)) != 1 or not mask.any() or mask.all():
        raise ValueError('occupancy must contain both inside and outside')
    dx = 2 / (len(mask) - 1)
    return ((distance_transform_edt(~mask) - distance_transform_edt(mask) - np.where(mask, -0.5, 0.5)) * dx).astype(np.float32)


def save_field(path: Path, field: np.ndarray) -> None:
    buf = io.BytesIO(); np.save(buf, validate_field(field), allow_pickle=False)
    atomic_bytes(path, buf.getvalue())


def load_field(path: Path, max_voxels: int = 128**3) -> np.ndarray:
    if max_voxels < 512 or path.stat().st_size > max_voxels * 4 + 4096:
        raise ValueError('field file exceeds configured byte budget')
    a = np.load(path, allow_pickle=False, mmap_mode='r')
    if a.size > max_voxels:
        raise ValueError('field exceeds configured voxel budget')
    return validate_field(a).copy()


def mesh_from_field(field: np.ndarray, max_faces: int = 500_000) -> Mesh:
    a = validate_field(field, solid=True)
    dx = 2 / (len(a) - 1)
    vertices, faces, _, _ = marching_cubes(a, level=0., spacing=(dx,)*3, gradient_direction='ascent', allow_degenerate=False)
    if len(faces) > max_faces:
        raise ValueError('mesh exceeds face budget')
    vertices -= 1.
    # Closed surfaces must have outward winding for downstream culling and normals.
    tri = vertices[faces]
    volume = np.einsum('ij,ij->i', tri[:, 0], np.cross(tri[:, 1], tri[:, 2])).sum()/6
    if volume < 0:
        faces = faces[:, ::-1]
    return Mesh(vertices=vertices.tolist(), faces=faces.tolist())


def topology(mesh: Mesh) -> dict[str, int | float]:
    v = np.asarray(mesh.vertices); f = np.asarray(mesh.faces)
    edges = np.sort(np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]]), axis=1)
    _, counts = np.unique(edges, axis=0, return_counts=True)
    area = np.linalg.norm(np.cross(v[f[:, 1]]-v[f[:, 0]], v[f[:, 2]]-v[f[:, 0]]), axis=1)/2
    return {'vertices': len(v), 'faces': len(f), 'boundary_edges': int((counts == 1).sum()), 'nonmanifold_edges': int((counts > 2).sum()), 'degenerate_faces': int((area < 1e-12).sum()), 'area': float(area.sum())}
