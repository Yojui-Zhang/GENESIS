"""Compare axial second differences of codec error at patch edges and interior."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np


def measure(reference, prediction, stride):
    side = len(reference)
    dx = 2 / (side - 1)
    error = (prediction - reference) / dx
    total = np.zeros(2)
    count = np.zeros(2, dtype=int)
    edge = np.isin(np.arange(1, side-1) % stride, (0, stride-1))
    for axis in range(3):
        near = np.abs(np.moveaxis(reference, axis, 0)[1:-1]) <= dx
        delta = np.abs(np.diff(np.moveaxis(error, axis, 0), n=2, axis=0))
        for i, mask in enumerate((edge, ~edge)):
            values = delta[near & mask[:, None, None]]
            total[i] += values.sum(dtype=np.float64)
            count[i] += values.size
    if not count.all():
        raise ValueError("insufficient near-surface samples")
    return total / count


def main():
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    p.add_argument("fields", nargs="+")
    args = p.parse_args()
    index = (args.root/"scores.json").read_bytes()
    if json.loads(index)["split"] != "val":
        p.error("validation study only")
    paths = sorted(args.root.glob("*/sampled.f32"))
    if len(paths) != len(json.loads(index)["cases"]):
        p.error("incomplete reconstruction trial")
    result = dict(source=hashlib.sha256(index).hexdigest(), n=len(paths), fields={})
    for name in args.fields:
        rows = []
        for path in paths:
            ref, pred = (np.fromfile(f, "<f4").reshape((64,)*3)
                         for f in (path, path.with_name(name+".f32")))
            rows.append([measure(ref, pred, stride) for stride in (4, 8)])
        result["fields"][name] = {}
        for stride, pair in zip((4, 8), np.transpose(rows, (1, 2, 0))):
            edge, inside = pair
            result["fields"][name][stride] = dict(edge=edge.mean(), interior=inside.mean(),
                                                  edge_higher=int((edge > inside).sum()))
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
