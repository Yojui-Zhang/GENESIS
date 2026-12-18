"""Offline dense supervision for the high resolution shape decoder."""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from functools import partial
import io
import json
from pathlib import Path

import igl
import numpy as np

from genesis_lite.gre.data import digest
from genesis_lite.gre.layers.forms import records
from genesis_lite.io import atomic_bytes


def make(row: dict, *, root: Path, out: Path, side: int) -> dict:
    name = row["source"]["id"]
    source = root / name / "mesh.npz"
    target = out / (name + ".npy")
    if not source.resolve().is_relative_to(root.resolve()) or digest(source) != row["hashes"]["mesh.npz"]:
        raise ValueError("source changed")
    with np.load(source, allow_pickle=False) as z:
        vertices, faces = z["v"], z["f"]
    axis = np.linspace(-1, 1, side)
    points = np.stack(np.meshgrid(axis, axis, axis, indexing="ij"), -1).reshape(-1, 3)
    dist = igl.signed_distance(points, vertices, faces,
                               igl.SignedDistanceType.SIGNED_DISTANCE_TYPE_FAST_WINDING_NUMBER)[0]
    result = dist.reshape((side,) * 3).astype("<f4")
    if not np.isfinite(result).all():
        raise ValueError("non-finite field")
    with io.BytesIO() as stream:
        np.save(stream, result)
        atomic_bytes(target, stream.getvalue())
    return dict(id=name, sha256=digest(target), negative=int((result < 0).sum()))


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("out", type=Path)
    p.add_argument("--root", type=Path, default=Path("workspace/p2/form_data"))
    p.add_argument("--side", type=int, default=64, choices=(48, 64, 96))
    p.add_argument("--workers", type=int, default=2, choices=range(1, 7))
    a = p.parse_args()
    rows = records(a.root, "train") + records(a.root, "val")
    a.out.mkdir(parents=True)
    fn = partial(make, root=a.root, out=a.out, side=a.side)
    entries = []
    with ProcessPoolExecutor(a.workers) as pool:
        for i, row in enumerate(pool.map(fn, rows), start=1):
            entries.append(row)
            if i % 30 == 0 or i == len(rows):
                print("prepared", i, "of", len(rows), flush=True)
    meta = dict(format="form-supervision-v1", data=digest(a.root / "manifest.json"),
                side=a.side, records=entries)
    atomic_bytes(a.out / "manifest.json", json.dumps(meta, indent=2).encode())


if __name__ == "__main__":
    main()
