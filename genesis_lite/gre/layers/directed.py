"""Read native GXD1 labels without materialising a dense volume."""
from dataclasses import dataclass
from pathlib import Path
import struct
import hashlib

import numpy as np

HIT = np.dtype([("edge", "<u4"), ("bin", "<u2"), ("normal", "<i2", (3,))])


@dataclass
class DirectedEdges:
    side: int
    # One row per active edge: start x, y, z and positive axis.
    edges: np.ndarray
    # CSR offsets index the ordered hits on each edge.
    offsets: np.ndarray
    fraction: np.ndarray
    normal: np.ndarray

    @classmethod
    def read(cls, path: Path, max_events: int = 1_000_000, *, sha256: str | None = None) -> "DirectedEdges":
        with path.open("rb") as f:
            head = f.read(12)
            if len(head) != 12 or head[:4] != b"GXD1":
                raise ValueError("invalid GXD1 header")
            side, count = struct.unpack_from("<II", head, 4)
            if not (4 <= side <= 513 and 0 < count <= min(3_000_000, max_events)):
                raise ValueError("invalid GXD1 budget")
            data = np.fromfile(f, dtype=HIT, count=count)
            if len(data) != count or f.read(1):
                raise ValueError("invalid GXD1 length")
        if sha256 is not None:
            digest = hashlib.sha256(head)
            digest.update(data)
            if digest.hexdigest() != sha256:
                raise ValueError("GXD1 digest mismatch")
        edge = data["edge"]
        key = (edge.astype(np.int64) << 16) + data["bin"]
        if edge.max() >= 3*side**3 or np.any(np.diff(key) <= 0):
            raise ValueError("unordered or out-of-domain hits")
        col, t = np.divmod(edge, side)
        axis, ij = np.divmod(col, side*side)
        i, j = np.divmod(ij, side)
        if (np.any(t >= side-1) or np.any(np.minimum(i, j) == 0) or np.any(np.maximum(i, j) >= side-1)):
            raise ValueError("outer edge")
        normals = data["normal"].astype(np.float64)/32767
        if (np.any(np.abs((normals**2).sum(1)-1) >= .00006) or
                np.any(normals[np.arange(count), axis] == 0)):
            raise ValueError("invalid directed normal")
        offsets = np.r_[0, np.flatnonzero(edge[1:] != edge[:-1])+1, count]
        idx = offsets[:-1]
        d = axis[idx]
        rows = np.arange(len(idx))
        edges = np.empty((len(idx), 4), np.int32)
        edges[rows, d] = t[idx]
        edges[rows, (d+1)%3] = i[idx]
        edges[rows, (d+2)%3] = j[idx]
        edges[:, 3] = d
        fraction = (data["bin"].astype(np.float32)+.5)/65536
        return cls(side, edges, offsets, fraction, normals.astype(np.float32))
