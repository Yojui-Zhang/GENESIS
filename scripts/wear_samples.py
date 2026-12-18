"""Native render and label separation. Only the three orthographic views reach image inference."""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from functools import partial
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import time
import zlib

import numpy as np

from genesis_lite.gre.data import digest
from genesis_lite.io import atomic_bytes

BIN = Path("build/runtime/bin/genesis-wear-samples")
DATA = Path("workspace/p3/drapes")
CACHE = Path("workspace/p3/wear160")


def sample(v, f, n, target=True):
    buf = struct.pack("<ii", len(v), len(f)) + v.astype("<f8", copy=False).tobytes() + f.astype("<i4", copy=False).tobytes()
    run = subprocess.run([BIN, str(n), "--target" if target else "--views-only"], input=buf, capture_output=True)
    if run.returncode:
        raise RuntimeError(run.stderr.decode()[:200])
    width = n*n*3
    if len(run.stdout) != width+(n*n*(n//2) if target else 0):
        raise ValueError("invalid camera or distance output size")
    views = np.frombuffer(run.stdout, dtype=np.uint8, count=width).reshape(3, n, n)
    return views, run.stdout[width:]


def prepare(row, *, root, out, side, supervised):
    name = row["id"]
    src = root/(name+".npz")
    if not src.resolve().is_relative_to(root.resolve()) or digest(src) != row["sha256"]:
        raise ValueError("source hash mismatch")
    with np.load(src, allow_pickle=False) as f:
        v, faces = f["v"], f["f"]
    views, label = sample(v, faces, side, target=supervised)
    paths = {}
    for ext, data in [("img", views.tobytes()), ("udf", label)]:
        if not data:
            continue
        dst = out/(name+"."+ext)
        raw = zlib.compress(data, 1)
        atomic_bytes(dst, raw)
        paths[ext] = hashlib.sha256(raw).hexdigest()
    # Retain out-of-frame designs in denominators and record the clipping.
    clipped = (np.abs((v-[0., 0., .86])/[.96, .48, .96]) >= 1).any(1)
    return dict(id=name, split=row["split"], category=row["category"], styles=row["styles"],
                source=row["sha256"], hashes=paths, cropped_vertices=int(clipped.sum()),
                body_collisions=row["source_body"], self_collisions=row["source_self"])


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--side", type=int, default=160, choices=range(64, 385, 16))
    p.add_argument("--out", type=Path, default=CACHE)
    p.add_argument("--root", type=Path, default=DATA)
    p.add_argument("--workers", type=int, default=4, choices=range(1, 9))
    p.add_argument("--test-views", action="store_true", help="Materialize sealed test images separately, no distance labels")
    a = p.parse_args()
    index = a.root/"index.json"
    doc = json.loads(index.read_text())
    if doc["format"] != "draped-garments-v1" or doc["units"] != "m":
        raise ValueError("unexpected source format")
    rows = [r for r in doc["cases"] if (r["split"] == "test") == a.test_views]
    a.out.mkdir(parents=True)
    grouping = dict(format="wear-maps-v1", dataset=digest(index), side=a.side, cameras=["front", "right", "back"],
                    center=[0., 0., .86], extent=[1.92, .96, 1.92], source=digest(BIN),
                    band_voxels=2.5, supervised=not a.test_views)
    atomic_bytes(a.out/"config.json", json.dumps(grouping, indent=2).encode())
    start = time.monotonic()
    fn = partial(prepare, root=a.root, out=a.out, side=a.side, supervised=not a.test_views)
    result = []
    with ProcessPoolExecutor(a.workers) as pool:
        for i, row in enumerate(pool.map(fn, rows), 1):
            result.append(row)
            if i % 100 == 0 or i == len(rows):
                print(i, len(rows), "seconds", round(time.monotonic()-start, 2), flush=True)
    print("cropped", sum(r["cropped_vertices"] > 0 for r in result))
    atomic_bytes(a.out/"index.json", json.dumps(dict(**grouping, cases=result), indent=2).encode())


if __name__ == "__main__":
    main()
