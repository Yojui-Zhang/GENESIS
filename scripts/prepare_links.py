"""Training-only source slice targets for open garments."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from functools import partial
import json
from pathlib import Path
import subprocess

import numpy as np

from genesis_lite.gre.data import digest
from genesis_lite.gre.layers.face_links import write_links
from genesis_lite.gre.wear import CATEGORIES, records
from genesis_lite.io import atomic_bytes
from wear_samples import CACHE, DATA

EXE = Path("build/runtime/bin/genesis-crossings")


def encode(row, *, out):
    name = row["id"]
    path = DATA/(name+".npz")
    if digest(path) != row["source"]:
        raise ValueError("changed garment")
    with np.load(path, allow_pickle=False) as src:
        v, f = src["v"].astype(float), src["f"]
    v = (v-(v.min(0)+v.max(0))/2)*1.8/np.ptp(v, axis=0).max()
    folder = out/name
    folder.mkdir()
    v[f].astype("<f4").tofile(folder/"triangles")
    result = dict(id=name, source=row["source"], category=row["category"])
    cmd = [EXE, "scan", folder/"triangles", folder/"scan", "--side", "64", "--directed"]
    run = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    if run.returncode:
        if run.returncode == 1 and run.stderr.strip():
            return dict(result, rejected=run.stderr.strip())
        raise RuntimeError(run)
    payload = folder/"scan/crossings.bin"
    label = folder/"links.bin"
    try:
        write_links(v, f, payload, label)
    except ValueError as exc:
        return dict(result, rejected=str(exc))
    return dict(result, payload=digest(payload), links=digest(label))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("out", type=Path)
    p.add_argument("--per-class", type=int, default=20)
    a = p.parse_args()
    _, train = records(CACHE, "train")
    if a.per_class < 1:
        p.error("positive sample count required")
    chosen = [r for c in CATEGORIES for r in [x for x in train if x["category"] == c][:a.per_class]]
    binary = digest(EXE)
    a.out.mkdir(parents=True)
    with ProcessPoolExecutor(4) as pool:
        cases = list(pool.map(partial(encode, out=a.out), chosen))
    if digest(EXE) != binary:
        raise ValueError("binary changed")
    index = dict(format="sheet-links-v1", split="train", side=64, binary=binary, cases=cases)
    atomic_bytes(a.out/"manifest.json", json.dumps(index, indent=2, allow_nan=False).encode())
    print(len(cases), "training garments,", sum("rejected" in r for r in cases), "rejected")


if __name__ == "__main__":
    main()
