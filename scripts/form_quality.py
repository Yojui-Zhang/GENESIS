"""Offline native gray views and diagnostic 3-D distances. Never queried by a sampler."""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from functools import partial
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import igl
import numpy as np
import trimesh

from genesis_lite.gre.data import digest
from genesis_lite.gre.layers.forms import records
from genesis_lite.gre.layers.metrics import audit
from genesis_lite.io import atomic_bytes

DATA = Path("workspace/p2/form_data")
BIN = Path("build/runtime/bin")
RAY_SIDE = 24


def rays() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    # The four yaw rotations are permutations of exactly the same six cameras.
    axis = np.arange(1-RAY_SIDE, RAY_SIDE, 2)
    a, b = np.meshgrid(axis, axis)
    bases = []
    for normal in range(3):
        for direction in [-1, 1]:
            grid = np.stack([np.full_like(a, direction*2*RAY_SIDE), a, b], -1)
            bases.append(np.roll(grid, normal, axis=-1).reshape(-1, 3))
    origins = np.concatenate(bases)
    index = {tuple(p): i for i, p in enumerate(origins)}
    orders = []
    x, y, z = origins.T
    for _ in range(4):
        orders.append([index[p] for p in zip(x, y, z)])
        x, y = -y, x
    directions = -np.sign(origins)*(np.abs(origins) == 2*RAY_SIDE)
    return origins / RAY_SIDE, directions.astype(float), np.asarray(orders)


ORIGINS, DIRECTIONS, ORDERS = rays()


def projection(mesh: trimesh.Trimesh) -> np.ndarray:
    """Two numbers per ray, coverage and depth relative to the asset origin."""
    tree = igl.AABB()
    v, f = np.asarray(mesh.vertices), np.asarray(mesh.faces)
    tree.init(v, f)
    face, d, _ = tree.intersect_ray_first(v, f, ORIGINS, DIRECTIONS)
    hit = face >= 0
    return np.stack([hit*.5, np.where(hit, d-2., 0.)], -1).astype("<f4")


def inspect_mesh(mesh: trimesh.Trimesh, *, check: bool = True) -> dict:
    extra = audit(mesh) if check else {}
    complete = bool(mesh.is_watertight and mesh.is_winding_consistent and
                    (mesh.area_faces >= 5.e-13).all() and mesh.volume > 0 and not any(extra.values()))
    labels = trimesh.graph.connected_component_labels(mesh.face_adjacency, node_count=len(mesh.faces))
    areas = np.bincount(labels, weights=mesh.area_faces)
    frac = float(areas.max()/max(mesh.area, 1.e-12))
    return dict(**extra, valid=complete, pieces=len(areas), euler=int(mesh.euler_number),
                faces=len(mesh.faces), watertight=bool(mesh.is_watertight),
                area=float(mesh.area), volume=float(mesh.volume), extents=mesh.extents.tolist(),
                one_body=bool(complete and len(areas)==1), largest_fraction=frac,
                dominant=bool(complete and frac >= .995))


def source_mesh(row: dict, root: Path = DATA) -> trimesh.Trimesh:
    path = root / row["source"]["id"] / "mesh.npz"
    if not path.resolve().is_relative_to(root.resolve()) or digest(path) != row["hashes"]["mesh.npz"]:
        raise ValueError("bad reference")
    with np.load(path, allow_pickle=False) as data:
        return trimesh.Trimesh(data["v"], data["f"], process=False)


def render(row: dict, root: Path, out: Path, binary: Path) -> dict:
    mesh = source_mesh(row, root)
    sample = row["source"]
    dest = out / sample["id"]
    with TemporaryDirectory(dir=out) as tmp:
        path = Path(tmp) / "triangles.f32"
        np.asarray(mesh.triangles, dtype="<f4").tofile(path)
        subprocess.run([binary, "triangles", path, dest], check=True)
    np.save(dest / "projection.npy", projection(mesh))
    return dict(id=sample["id"], label=sample["object"], split=sample["split"],
                source=sample["sha256"], mesh=digest(dest / "mesh.obj"),
                projection=digest(dest / "projection.npy"), **inspect_mesh(mesh))


class Gallery:
    def __init__(self, root: Path, split: str):
        items = []
        data = []
        refs = json.loads((root / "results.json").read_text())
        if refs["format"] != "form-reference-v1":
            raise ValueError("bad reference gallery")
        for row in refs["cases"]:
            if row["split"] != split:
                continue
            path = root / row["id"] / "projection.npy"
            if not path.resolve().is_relative_to(root.resolve()) or digest(path) != row["projection"]:
                raise ValueError("untrusted descriptor")
            items.append(row)
            data.append(np.load(path, allow_pickle=False))
        self.items = items
        self.projections = np.stack(data).reshape(len(data), -1)
        self.norms = (self.projections**2).sum(axis=1)

    def nearest(self, descriptor: np.ndarray, exclude: str = "") -> dict:
        rotated = descriptor[ORDERS].reshape(4, -1)
        d2 = self.norms[None, :] + (rotated**2).sum(axis=1, keepdims=True)
        d2 -= 2 * (rotated @ self.projections.T)
        if exclude:
            d2[:, [r["id"] == exclude for r in self.items]] = np.inf
        yaw, idx = np.unravel_index(d2.argmin(), d2.shape)
        row = self.items[idx]
        err = np.square(rotated[yaw] - self.projections[idx]).mean()
        return dict(id=row["id"], label=row["label"], yaw=int(yaw), rms=float(np.sqrt(err)))


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("out", type=Path)
    p.add_argument("--split", nargs="+", default=["train", "val"], choices=("train", "val", "test", "unseen"))
    p.add_argument("--root", type=Path, default=DATA)
    p.add_argument("--bin", type=Path, default=BIN)
    p.add_argument("--workers", type=int, default=2, choices=range(1, 6))
    a = p.parse_args()
    if len(set(a.split)) != len(a.split):
        p.error("duplicated splits")
    a.out.mkdir(parents=True)
    sources = [r for k in a.split for r in records(a.root, k)]
    binary = a.bin / "genesis-inspect"
    fn = partial(render, root=a.root, out=a.out, binary=binary)
    cases = []
    with ProcessPoolExecutor(a.workers) as pool:
        for i, rec in enumerate(pool.map(fn, sources), 1):
            cases.append(rec)
            if i%30 == 0 or i == len(sources):
                print(i, len(sources), flush=True)
    report = dict(format="form-reference-v1", binary=digest(binary), data=digest(a.root / "manifest.json"),
                  cases=cases, split=a.split)
    atomic_bytes(a.out / "results.json", json.dumps(report, allow_nan=False, indent=2).encode())


if __name__ == "__main__":
    main()
