"""B25. Offline source topology diagnostic. Never used by candidate selection."""
import argparse
import hashlib
import json
from pathlib import Path
from time import monotonic

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

from genesis_lite.gre.data import digest
from genesis_lite.gre.layers.face_links import SHIFT, read_topology
from genesis_lite.io import atomic_bytes


def local_labels(vertices, faces, low, high):
    """Shared indexed edges must have positive length inside the query box."""
    edges = np.sort(faces[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2), axis=1)
    order = np.lexsort(edges.T)
    unique, start, count = np.unique(edges[order], axis=0, return_index=True, return_counts=True)
    start = start[count == 2]
    p, q = vertices[unique[count == 2]].transpose(1, 0, 2)
    delta = q-p
    lo, hi = np.zeros(len(p)), np.ones(len(p))
    keep = np.any(delta != 0, axis=1)
    for d in range(3):
        u = delta[:, d]
        fixed = u == 0
        keep &= ~fixed | ((p[:, d] >= low[d]) & (p[:, d] <= high[d]))
        t = np.where(fixed, 1., u)
        a, b = (low[d]-p[:, d])/t, (high[d]-p[:, d])/t
        lo = np.where(fixed, lo, np.maximum(lo, np.minimum(a, b)))
        hi = np.where(fixed, hi, np.minimum(hi, np.maximum(a, b)))
    idx = start[keep & (lo < hi)]
    adj = coo_matrix((np.ones(len(idx)), (order[idx]//3, order[idx+1]//3)), shape=(len(faces),)*2)
    return connected_components(adj, directed=False)[1]


def hit_face(tri, point, axis, normal, *, exact=False):
    """Replay projected intersection and the one-bin displacement allowance."""
    p = tri[:, 0]
    e, f = tri[:, 1]-p, tri[:, 2]-p
    a, b = (axis+1)%3, (axis+2)%3
    det = e[:, a]*f[:, b]-f[:, a]*e[:, b]
    valid = abs(det) >= 1e-15
    x, y = point[a]-p[:, a], point[b]-p[:, b]
    divisor = np.where(valid, det, 1.)
    u = (x*f[:, b]-y*f[:, a])/divisor
    v = (y*e[:, a]-x*e[:, b])/divisor
    t = p[:, axis]+u*e[:, axis]+v*f[:, axis]
    tolerance = 1e-10 if exact else 1.5/65536
    ids = np.flatnonzero(valid & (u >= 0) & (v >= 0) & (u+v <= 1)
                         & (np.floor(t) == np.floor(point[axis]))
                         & (abs(t-point[axis]) <= tolerance))
    if len(ids) != 1:
        return None
    i = ids[0]
    n = np.cross(e[i], f[i])
    if np.linalg.norm(n) <= 1e-15:
        return None
    n = (n/np.linalg.norm(n)).astype(np.float32).astype(float)*32767
    if exact:
        return i if np.array_equal((n/32767).astype(np.float32), normal) else None
    quant = np.sign(n)*np.floor(abs(n)+.5)
    if quant[axis] == 0:
        quant[axis] = np.sign(n[axis])
    return i if np.array_equal(quant, np.rint(normal.astype(float)*32767)) else None


def source_geometry(root, row):
    from probe_rim_clearance import VALIDATION

    folder = root/f"{row['seed']}-64"/row["id"]
    src = VALIDATION/(row["id"]+".npz")
    if digest(src) != row["source"]:
        raise ValueError("source changed")
    with np.load(src, allow_pickle=False) as data:
        vertices = ((data["v"].astype(float)-row["center"])/row["scale"]).astype("<f4")
        faces = data["f"].astype(np.int64)
    if not 0 < len(faces) <= 2000000 or vertices[faces].tobytes() != (folder/"triangles").read_bytes():
        raise ValueError("different source triangles")
    top = read_topology(folder/"scan/crossings.bin", folder/"output/predicted.gxl",
                        payload_sha=row["payload"], links_sha=row["predicted"])
    vertices = (vertices.astype(float)+1)*((top.edges.side-1)*.5)-SHIFT
    return vertices, faces, top


def inspect(root, row, paths):
    from audit_sheet_errors import graph
    vertices, faces, top = source_geometry(root, row)
    tri = vertices[faces]
    labels, sizes = graph(top.hit, top.mate, len(top.edges.fraction))
    main = sizes.argmax()
    edges = np.repeat(top.edges.edges, np.diff(top.edges.offsets), axis=0)
    points = edges[:, :3].astype(float)
    points[np.arange(len(edges)), edges[:, 3]] += top.edges.fraction
    results = []
    for label in np.flatnonzero(sizes > 1):
        if label == main:
            continue
        small = labels == label
        low, high = points[small].min(0)-1.25, points[small].max(0)+1.25
        near = ((points >= low) & (points <= high)).all(1)
        ids = np.flatnonzero(near & ((labels == main) | small))
        subset = np.flatnonzero(((tri.max(1) >= low) & (tri.min(1) <= high)).all(1))
        local = tri[subset]
        hits = [hit_face(local, points[i], edges[i, 3], top.edges.normal[i]) for i in ids]
        reachable = None
        if None not in hits:
            groups = local_labels(vertices, faces, low, high)[subset[hits]]
            target = np.unique(groups[small[ids]])
            reachable = bool(len(target) == 1 and target[0] in groups[~small[ids]])
        results.append(dict(label=int(label), paths=paths[str(label)], indexed=reachable,
                            ambiguous=hits.count(None), small=int(small.sum()), main=int((~small[ids]).sum())))
    return results


def main():
    parser = argparse.ArgumentParser()
    for key in ("base", "paths", "out"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("new output path required")
    start = monotonic()
    sources = [digest(args.base), digest(args.paths)]
    cases_digest = "96b719c2d4e729ea5ecf42e516adebf1983da4d05d197fc270008dac179928e8"
    paths = json.loads(args.paths.read_text())["cases"]
    if (sources[0] != "5fe83df1d7bcee328f8c1c73f533438c75e16eb42a1613abee1f4344d23bbb93"
            or hashlib.sha256(json.dumps(paths, sort_keys=True).encode()).hexdigest() != cases_digest):
        parser.error("expected original B20 observations and B24 path counts")
    rows = {(a["seed"], a["id"]): a for r in json.loads(args.base.read_text())["runs"]
            for a, _ in r["pairs"] if a["id"] in r["gains"]}
    cases = []
    for case in paths:
        row = rows.pop((case["seed"], case["id"]))
        cases.append(dict(id=row["id"], seed=row["seed"], clear=case["clear"],
                          parts=inspect(args.base.parent, row, case["paths"])))
    if rows or sources != [digest(args.base), digest(args.paths)]:
        raise ValueError("inconsistent reports")
    atomic_bytes(args.out, json.dumps(dict(inputs=sources, seconds=monotonic()-start, cases=cases),
                                      allow_nan=False, indent=2).encode())


if __name__ == "__main__":
    main()
