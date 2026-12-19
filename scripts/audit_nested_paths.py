"""B24. Candidate paths are offline evidence only. Never infer layer identity."""
import argparse
import json
from pathlib import Path
from time import monotonic

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

from genesis_lite.gre.data import digest
from genesis_lite.gre.layers.face_links import read_topology
from genesis_lite.io import atomic_bytes
if __package__:
    from .probe_nested_rays import graph, HIT, read, coordinates
else:
    from probe_nested_rays import graph, HIT, read, coordinates


def path_counts(points, normals, labels, main, extra, directions):
    """Count distinct components of new samples touching each old pair."""
    if len(extra) > 4096:
        return dict(unknown="sample budget")
    xyz = np.vstack((extra, points))
    unit = np.vstack((directions, normals)).astype(float)
    length = np.linalg.norm(unit, axis=1)
    if not np.isfinite(xyz).all() or not np.isfinite(length).all() or (length < 1e-8).any():
        raise ValueError("invalid observations")
    unit /= length[:, None]
    tree = cKDTree(xyz)
    m = len(extra)
    counts = tree.query_ball_point(extra, .8, return_length=True)
    if counts.sum()-m > 400000:
        return dict(unknown="pair budget")
    i = np.repeat(np.arange(m), counts)
    j = np.fromiter((j for row in tree.query_ball_point(extra, .8) for j in row), dtype=int)
    i, j = i[i < j], j[i < j]
    if len(i) > 200000:
        return dict(unknown="pair budget")
    delta = xyz[j]-xyz[i]
    distance = np.linalg.norm(delta, axis=1)
    def dot(a, b):
        return np.einsum("ij,ij->i", a, b)
    keep = ((distance > 0) & (dot(unit[i], unit[j]) >= .8)
            & (abs(dot(delta, unit[i])) <= .2*distance)
            & (abs(dot(delta, unit[j])) <= .2*distance))
    a, b = i[keep], j[keep]
    internal = b < m
    adj = coo_matrix((np.ones(internal.sum()), (a[internal], b[internal])), shape=(m, m))
    _, groups = connected_components(adj, directed=False)
    touch = {label: set() for label in np.unique(labels)}
    for node, old in zip(a[~internal], b[~internal]-m):
        touch[labels[old]].add(groups[node])
    paths = {str(k): len(v & touch[main]) for k, v in touch.items() if k != main}
    return dict(paths=paths, candidates=len(i), edges=len(a), complete=bool(paths) and all(paths.values()))


def observations(base, folder, row, case):
    parent = base/"scan/crossings.bin"
    top = read_topology(parent, base/"output/predicted.gxl",
                        payload_sha=row["payload"], links_sha=row["predicted"])
    report = case["local"]
    mask = folder/"mask.bin"
    if (not case["passed"] or row["payload"] != report["parent_sha256"]
            or digest(mask) != report["mask_sha256"] or digest(base/"triangles") != report["source_sha256"]):
        raise ValueError("changed B23 observation")
    records = read(folder/"scan/supplement.bin", top.edges.side, np.fromfile(mask, "<u4"), report)
    extra = coordinates(records, top.edges.side)
    directions = np.frombuffer(b"".join(records.values()), HIT)["normal"]
    labels, sizes = graph(top.hit, top.mate, len(top.edges.fraction))
    edge = np.repeat(top.edges.edges, np.diff(top.edges.offsets), axis=0)
    points = edge[:, :3].astype(float)
    points[np.arange(len(edge)), edge[:, 3]] += top.edges.fraction
    axes = np.repeat(np.asarray(list(records), dtype=int)//(2*top.edges.side-1)**2,
                     [len(raw)//HIT.itemsize for raw in records.values()])
    return top, labels, sizes, points, edge[:, 3], extra, directions, axes


def inspect(base, folder, row, case):
    top, labels, sizes, points, _, extra, directions, _ = observations(base, folder, row, case)
    used = sizes[labels] > 1
    return path_counts(points[used], top.edges.normal[used], labels[used], sizes.argmax(), extra, directions)


def main():
    parser = argparse.ArgumentParser()
    for name in ("base", "nested", "out"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("new report path required")
    start = monotonic()
    sha = digest(args.nested)
    doc = json.loads(args.nested.read_text())
    if digest(args.base) != doc["audit"] or doc["audit"] != "5fe83df1d7bcee328f8c1c73f533438c75e16eb42a1613abee1f4344d23bbb93":
        raise ValueError("changed B20")
    rows = {(a["seed"], a["id"]): a for run in json.loads(args.base.read_text())["runs"]
            for a, _ in run["pairs"] if a["id"] in run["gains"]}
    results = []
    for case in doc["cases"]:
        seed, name = case["seed"], case["id"]
        row = rows.pop((seed, name))
        result = inspect(args.base.parent/f"{seed}-64"/name, args.nested.parent/f"{seed}-{name}"/"local", row, case)
        results.append(dict(id=name, seed=seed, clear=not row["reference"]["intersection_pairs"], **result))
    if rows or digest(args.nested) != sha:
        raise ValueError("changed or incomplete controls")
    atomic_bytes(args.out, json.dumps(dict(nested=sha, seconds=monotonic()-start, cases=results),
                                      indent=2, allow_nan=False).encode())


if __name__ == "__main__":
    main()
