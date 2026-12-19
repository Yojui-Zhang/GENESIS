"""B23: compare local half-step observations with a fully sampled reference."""
import argparse
import json
from pathlib import Path
import struct
import subprocess
from time import monotonic

import numpy as np
from scipy.spatial import cKDTree

from genesis_lite.gre.data import digest
from genesis_lite.gre.layers.face_links import read_topology
from genesis_lite.io import atomic_bytes
if __package__:
    from .audit_sheet_errors import graph
else:
    from audit_sheet_errors import graph

EXE = Path("build/runtime/bin/genesis-ray-detail")
HIT = np.dtype([("t", "<f8"), ("normal", "<f4", 3)])


def mask(n, points=None):
    fine = 2*n-1
    if points is None:
        i, j = np.mgrid[1:fine-1, 1:fine-1]
        ij = (i*fine+j)[((i | j) & 1) != 0]
        return np.concatenate([ij+d*fine*fine for d in range(3)]).astype("<u4")
    center = np.floor(points*2+.5).astype(np.int64)
    out = []
    for d in range(3):
        for a in range(-2, 3):
            for b in range(-2, 3):
                i, j = center[:, (d+1)%3]+a, center[:, (d+2)%3]+b
                valid = (i > 0) & (j > 0) & (i < fine-1) & (j < fine-1) & (((i | j) & 1) != 0)
                out.append(((d*fine+i)*fine+j)[valid])
    return np.unique(np.concatenate(out)).astype("<u4")


def read(path, side, ids, report):
    if path.stat().st_size > 16+8*len(ids)+20*3000000 or digest(path) != report["supplement_sha256"]:
        raise ValueError("invalid GXS1 payload")
    raw = path.read_bytes()
    if struct.unpack_from("<4sIII", raw) != (b"GXS1", side, len(ids), report["added_hits"]):
        raise ValueError("invalid GXS1 header")
    records = {}
    offset = 16
    total = 0
    for expected in ids:
        col, count = struct.unpack_from("<II", raw, offset)
        offset += 8
        if col != expected or offset+count*20 > len(raw):
            raise ValueError("invalid column")
        records[col] = raw[offset:offset+count*20]
        offset += count*20
        total += count
    if total != report["added_hits"] or offset != len(raw):
        raise ValueError("invalid event count")
    return records


def sample(folder, src, parent, side, ids):
    folder.mkdir()
    keys = folder/"mask.bin"
    atomic_bytes(keys, ids.tobytes())
    out = folder/"scan"
    inputs = [src, parent, keys]
    hashes = [digest(p) for p in inputs]
    start = monotonic()
    cmd = [EXE, *[v for pair in zip(inputs, hashes) for v in pair], out, "3000000"]
    result = subprocess.run(cmd, text=True, capture_output=True, timeout=120)
    elapsed = monotonic()-start
    if result.returncode:
        if (result.returncode != 1 or out.exists() or result.stderr.strip() not in
                ("ambiguous coincident directed events", "ray event budget exceeded")):
            raise RuntimeError(result.stderr)
        return dict(rejected=result.stderr.strip(), seconds=elapsed), None
    report = json.loads((out/"report.json").read_text())
    if (hashes != [digest(p) for p in inputs] or digest(out/"parent.bin") != hashes[1]
            or hashes != [report[k+"_sha256"] for k in ("source", "parent", "mask")]):
        raise ValueError("changed binding")
    return dict(report, seconds=elapsed), read(out/"supplement.bin", side, ids, report)


def coordinates(records, n):
    fine = 2*n-1
    points = []
    for col, raw in records.items():
        if not raw:
            continue
        d, ij = divmod(col, fine*fine)
        i, j = divmod(ij, fine)
        hits = np.frombuffer(raw, HIT)
        t, normal = hits["t"], hits["normal"]
        if (not np.all((t > 0) & (t < n-1)) or np.any(np.diff(t) <= 1e-6)
                or not np.all(abs((normal**2).sum(1)-1) < 1e-4) or np.any(normal[:, d] == 0)):
            raise ValueError("invalid oriented hits")
        xyz = np.empty((len(t), 3))
        xyz[:, d], xyz[:, (d+1)%3], xyz[:, (d+2)%3] = t, i/2, j/2
        points.append(xyz)
    return np.vstack(points) if points else np.empty((0, 3))


def probe(root, row, out):
    name = row["id"]
    if not name.isascii() or not name.replace("_", "").isalnum():
        raise ValueError("invalid id")
    base = root/f"{row['seed']}-64"/name
    parent = base/"scan/crossings.bin"
    top = read_topology(parent, base/"output/predicted.gxl", payload_sha=row["payload"], links_sha=row["predicted"])
    n = top.edges.side
    labels, sizes = graph(top.hit, top.mate, len(top.edges.fraction))
    small = (sizes[labels] > 1) & (labels != sizes.argmax())
    if n != 64 or not small.any() or np.count_nonzero(sizes > 1) != row["pieces"]:
        raise ValueError("invalid split")
    edges = np.repeat(top.edges.edges, np.diff(top.edges.offsets), axis=0)[small]
    points = edges[:, :3].astype(float)
    points[np.arange(len(points)), edges[:, 3]] += top.edges.fraction[small]
    out.mkdir()
    result = dict(id=name, seed=row["seed"], small_hits=len(points), small_parts=len(sizes[sizes > 1])-1)
    scans = {}
    for key, ids in (("full", mask(n)), ("local", mask(n, points))):
        result[key], scans[key] = sample(out/key, base/"triangles", parent, n, ids)
    if any(r is None for r in scans.values()):
        return dict(result, passed=False)
    if any(scans["full"][c] != raw for c, raw in scans["local"].items()):
        raise ValueError("different local measurements")
    # Half-width 2 substeps plus at most half a substep rounding, in coarse units.
    nearest = cKDTree(coordinates(scans["local"], n)).query(points, p=np.inf)[0]
    missing = sum(not np.any(nearest[labels[small] == k] <= 1.25) for k in np.unique(labels[small]))
    return dict(result, missing=int(missing), uncovered=int(np.sum(nearest > 1.25)),
                passed=bool(not missing and all(result["local"][k] < result["full"][k]
                                                for k in ("columns", "added_hits"))))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("audit", type=Path)
    p.add_argument("out", type=Path)
    args = p.parse_args()
    sha, binary = digest(args.audit), digest(EXE)
    data = json.loads(args.audit.read_text())
    args.out.mkdir(parents=True)
    results = []
    for seed, run in zip((17, 29, 43), data["runs"], strict=True):
        chosen = [a for a, _ in run["pairs"] if a["id"] in run["gains"]]
        if run["seed"] != seed or len(chosen) != {17: 13, 29: 12, 43: 10}[seed]:
            raise ValueError("different B20 group")
        for row in chosen:
            results.append(probe(args.audit.parent, row, args.out/f"{seed}-{row['id']}"))
        print(seed, len(chosen), flush=True)
    if sha != digest(args.audit) or binary != digest(EXE):
        raise ValueError("input drift")
    atomic_bytes(args.out/"audit.json", json.dumps(dict(audit=sha, binary=binary, cases=results),
                 allow_nan=False, indent=2).encode())


if __name__ == "__main__":
    main()
