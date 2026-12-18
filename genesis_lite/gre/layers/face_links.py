"""Trace source triangle slices into training labels for directed grid-face arcs."""
from pathlib import Path
from typing import NamedTuple
import hashlib

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

from .directed import DirectedEdges
from ...io import atomic_bytes

SHIFT = np.array([.00001713, .00002933, .00004377])


def spans(low, high):
    begin = np.floor(low).astype(np.int64)
    count = np.floor(high).astype(np.int64)-begin
    if count.sum() > 4_000_000:
        raise ValueError("slice budget exceeded")
    row = np.repeat(np.arange(len(low)), count)
    level = np.arange(len(row)) + (begin+1-count.cumsum()+count)[row]
    return row, level


def trace_plane(v, f, q, n, hits):
    # Each intersected triangle spans one segment on each plane. Join its
    # endpoints by indexed mesh edge and plane, never by spatial proximity.
    order = np.argsort(v[f, q], axis=1)
    lo, mid, hi = np.take_along_axis(f, order, axis=1).T
    row, level = spans(v[lo, q], v[hi, q])
    low, middle, high = lo[row], mid[row], hi[row]
    below = v[middle, q] < level
    a = np.r_[low, np.where(below, middle, low)]
    b = np.r_[high, np.where(below, high, middle)]
    k = np.tile(level, 2)
    node = (a.astype(np.int64)*len(v)+b)*n+k
    _, node, counts = np.unique(node, return_inverse=True, return_counts=True)
    if np.any(counts > 2):
        raise ValueError("nonmanifold source edge")
    frac = (k-v[a, q])/(v[b, q]-v[a, q])
    pt = v[a]+frac[:, None]*(v[b]-v[a])
    start, stop = np.split(pt, 2)
    delta = stop-start
    # Split the path at every grid edge. Each cut has two independent ends.
    cuts = []
    for d in ((q+1)%3, (q+2)%3):
        across = 3-q-d
        seg, line = spans(np.minimum(start[:, across], stop[:, across]),
                          np.maximum(start[:, across], stop[:, across]))
        t = (line-start[seg, across])/delta[seg, across]
        axial = start[seg, d]+delta[seg, d]*t
        i, j = (level[seg], line) if (d+1)%3 == q else (line, level[seg])
        index = np.lexsort((axial, j, i))
        ids = np.flatnonzero(hits[:, 3] == d)
        if (len(index) != len(ids) or not np.array_equal(i[index], hits[ids, (d+1)%3])
                or not np.array_equal(j[index], hits[ids, (d+2)%3])
                or np.any(np.abs(axial[index]-hits[ids, d]) > 1.51/65536)):
            raise ValueError("source slice disagrees with directed samples")
        hit = np.empty_like(ids)
        hit[index] = ids
        p = hits[hit, :3].astype(np.int64)
        p[:, across] -= (delta[seg, across] > 0)
        before = ((p[:, 0]*n+p[:, 1])*n+p[:, 2])*3+q
        after = before + np.sign(delta[seg, across]).astype(int)*3*n**(2-across)
        cuts.append((seg, t, hit, before, after))
    seg, t, hit, before, after = (np.concatenate(x) for x in zip(*cuts))
    idx = np.lexsort((t, seg))
    seg, hit = seg[idx], hit[idx]
    m = len(hit)
    # Connect consecutive cuts on each segment and the uncut stretches across
    # triangles. Open ends are exactly components with one boundary vertex.
    left, right = np.split(node, 2)
    cut = np.arange(m)+len(counts)
    first, size = np.unique(seg, return_counts=True)
    offsets = size.cumsum()
    src = np.r_[left, cut+m]
    dst = np.r_[right, np.roll(cut, -1)]
    dst[first] = cut[offsets-size]
    dst[len(left)+offsets-1] = right[first]
    total = len(counts)+2*m
    graph = coo_matrix((np.ones(len(src), np.int8), (src, dst)), shape=(total, total))
    _, component = connected_components(graph, directed=False)
    ends = component[len(counts):]
    mate = np.full(2*m, -1, dtype=int)
    order = ends.argsort()
    pairs = np.flatnonzero(np.diff(ends[order]) == 0)
    if np.any(np.diff(pairs) == 1):
        raise ValueError("branched slice")
    l, r = order[pairs], order[pairs+1]
    face = np.r_[before[idx], after[idx]]
    if not np.array_equal(face[l], face[r]):
        raise ValueError("inconsistent grid face")
    ids = np.tile(hit, 2)
    mate[l], mate[r] = ids[r], ids[l]
    return face, ids, mate


def trace_links(vertices, faces, data, *, return_ids=False):
    n = data.side
    v = (np.asarray(vertices, np.float32).astype(float)+1)*((n-1)*.5)-SHIFT
    if not ((v > 0) & (v < n-1)).all():
        raise ValueError("out of bounds")
    hits = np.repeat(data.edges, np.diff(data.offsets), axis=0).astype(float)
    hits[np.arange(len(hits)), hits[:, 3].astype(int)] += data.fraction
    parts = [trace_plane(v, np.asarray(faces), q, n, hits) for q in range(3)]
    face, ids, mate = (np.concatenate(x) for x in zip(*parts))
    idx = np.lexsort((ids, face))
    face, ids, mate = face[idx], ids[idx], mate[idx]
    if np.any((np.diff(face) == 0) & (np.diff(ids) == 0)):
        raise ValueError("duplicate incidence")
    starts = np.r_[0, np.flatnonzero(np.diff(face))+1]
    sizes = np.diff(np.r_[starts, len(ids)])
    if sizes.max() > 96:
        raise ValueError("face budget")
    if return_ids:
        return face, ids, mate
    keys = face*len(hits)+ids
    paired = mate >= 0
    partner = np.searchsorted(keys, face[paired]*len(hits)+mate[paired])
    labels = np.full(len(ids), 255, dtype=np.uint8)
    labels[paired] = partner-np.repeat(starts, sizes)[paired]
    return labels


def write_links(vertices, faces, payload: Path, dest: Path):
    data = DirectedEdges.read(payload)
    labels = trace_links(vertices, faces, data)
    atomic_bytes(dest, b"GXL1"+hashlib.sha256(payload.read_bytes()).digest()+labels.tobytes())


def incidences(data: DirectedEdges):
    """Return sparse (grid face ID, hit ID) in GXL1 wire order."""
    n = data.side
    x, y, z, axis = np.repeat(data.edges, np.diff(data.offsets), axis=0).T
    cell = (x*n+y)*n+z
    faces = []
    for q in ((axis+1)%3, (axis+2)%3):
        stride = np.array([n*n, n, 1], np.int32)[3-axis-q]
        faces.extend((3*cell+q, 3*(cell-stride)+q))
    face = np.concatenate(faces)
    hit = np.tile(np.arange(len(axis), dtype=np.int32), 4)
    order = np.lexsort((hit, face))
    return face[order], hit[order]


class SurfaceTopology(NamedTuple):
    edges: DirectedEdges
    face: np.ndarray
    hit: np.ndarray
    mate: np.ndarray  # Global hit ID or -1 for an open end, scoped by face.

    def positions(self, center, scale: float):
        """Undo scan normalization in source units, before native mesh clamping."""
        center = np.asarray(center, dtype=float)
        if center.shape != (3,) or not np.isfinite(center).all() or not 0 < scale < np.inf:
            raise ValueError("invalid source frame")
        d = self.edges
        hits = np.repeat(d.edges, np.diff(d.offsets), axis=0)
        xyz = hits[:, :3].astype(float)
        xyz[np.arange(len(hits)), hits[:, 3]] += d.fraction
        return ((xyz+SHIFT)*(2/(d.side-1))-1)*scale+center


def read_topology(payload: Path, links: Path, *, payload_sha: str, links_sha: str) -> SurfaceTopology:
    """Bind source labels to exact directed hits. No physics or mesh approval."""
    data = DirectedEdges.read(payload, sha256=payload_sha)
    count = 4*len(data.fraction)
    with links.open("rb") as stream:
        raw = stream.read(37+count)
    if (len(raw) != 36+count or raw[:36] != b"GXL1"+bytes.fromhex(payload_sha)
            or hashlib.sha256(raw).hexdigest() != links_sha):
        raise ValueError("invalid GXL1 binding")
    face, hit = incidences(data)
    starts = np.r_[0, np.flatnonzero(np.diff(face))+1]
    sizes = np.diff(np.r_[starts, count])
    if sizes.max() > 96:
        raise ValueError("face budget")
    ranks = np.frombuffer(raw, np.uint8, offset=36)
    paired = np.flatnonzero(ranks != 255)
    base = np.repeat(starts, sizes)[paired]
    other = base+ranks[paired]
    if (np.any(other >= count) or np.any(other == paired)
            or np.any(face[other] != face[paired]) or np.any(ranks[other] != paired-base)):
        raise ValueError("invalid reciprocal link")
    mate = np.full(count, -1, dtype=np.int32)
    mate[paired] = hit[other]
    return SurfaceTopology(data, face, hit, mate)


def write_boundary(vertices, faces, payload: Path, dest: Path) -> np.ndarray:
    """Encode one open bit per incidence. Return mates only for offline scoring."""
    with payload.open("rb") as stream:
        hasher = hashlib.sha256()
        for chunk in iter(lambda: stream.read(65536), b""):
            hasher.update(chunk)
    sha = hasher.digest()
    data = DirectedEdges.read(payload, sha256=sha.hex())
    labels = trace_links(vertices, faces, data)
    bits = np.packbits(labels == 255, bitorder="little")
    atomic_bytes(dest, b"GXB1"+sha+bits.tobytes())
    return labels
