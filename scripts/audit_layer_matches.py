"""B26. Compare observation-only proposals against separately indexed source triangles."""
import argparse
from collections import Counter
import json
from pathlib import Path
from time import monotonic

import numpy as np

from genesis_lite.gre.data import digest
from genesis_lite.io import atomic_bytes
if __package__:
    from .audit_indexed_seams import hit_face, local_labels, source_geometry
    from .audit_nested_paths import observations
else:
    from audit_indexed_seams import hit_face, local_labels, source_geometry
    from audit_nested_paths import observations


def choose(scores):
    order = np.argsort(scores)
    if not len(order) or not np.isfinite(scores[order[0]]):
        return None
    if len(order) > 1 and scores[order[1]]-scores[order[0]] <= 1e-10:
        return None
    return int(order[0])


def second_sample(delta, n, mask, first):
    """B31 observability only. Even a coplanar triple may span unrelated objects."""
    if first is None:
        return None, "missing_first"
    other = mask.copy()
    other[first] = False
    if not other.any():
        return None, "missing_second"
    lengths = np.linalg.norm(delta, axis=1)
    cross = np.cross(delta[first], delta)
    twice = np.linalg.norm(cross, axis=1)
    other &= (lengths >= .05) & (lengths[first] >= .05)
    other &= (twice >= .25*lengths[first]*lengths) & (abs(cross@n) >= .99*twice)
    if not other.any():
        return None, "geometry"
    index = choose(np.where(other, -.5*twice, np.inf))
    return index, "tie" if index is None else "triangle"


def propose(point, axis, normal, extra, directions, *, triangle=False):
    """No link, identity or edit permission follows from a point match."""
    if len(extra) > 4096:
        raise ValueError("supplement budget")
    delta = extra-point
    dist = np.linalg.norm(delta, axis=1)
    near = (abs(delta) <= 1.25).all(axis=1)
    n = normal.astype(float)/np.linalg.norm(normal)
    m = directions.astype(float)
    scaled = m*32767
    quant = np.sign(scaled)*np.floor(abs(scaled)+.5)
    zero = quant[:, axis] == 0
    quant[zero, axis] = np.sign(scaled[zero, axis])
    plane = (quant == np.rint(normal.astype(float)*32767)).all(axis=1)
    m /= np.linalg.norm(m, axis=1, keepdims=True)
    height = abs(np.einsum("ij,ij->i", delta, m))
    plane &= height <= 1.5/65536+1e-7
    residual = np.maximum(height, abs(delta@n))
    tangent = (m@n >= .8) & (residual <= .2*dist)
    first = choose(np.where(near & plane, dist, np.inf))
    if triangle:
        second, reason = second_sample(delta, n, near & plane, first)
        return dict(first=first, second=second, reason=reason)
    return dict(A=choose(np.where(near, dist, np.inf)),
                B=first,
                C=choose(np.where(near & tangent, residual+.1*dist, np.inf)))


def inspect(root, nested, row, case, triangle=False):
    name, seed = row["id"], row["seed"]
    folder = nested/f"{seed}-{name}"/"local"
    top, labels, sizes, points, axes, extra, directions, new_axes = observations(
        root/f"{seed}-64"/name, folder, row, case)
    small = np.flatnonzero((sizes[labels] > 1) & (labels != sizes.argmax()))
    choices = {i: propose(points[i], axes[i], top.edges.normal[i], extra, directions, triangle=triangle) for i in small}
    vertices, faces, _ = source_geometry(root, row)
    tri = vertices[faces]
    results = []
    for label in np.unique(labels[small]):
        members = small[labels[small] == label]
        low, high = points[members].min(0)-1.25, points[members].max(0)+1.25
        subset = np.flatnonzero(((tri.max(1) >= low) & (tri.min(1) <= high)).all(1))
        groups = local_labels(vertices, faces, low, high)
        local = tri[subset]
        ref = {}
        for j in np.flatnonzero(((extra >= low) & (extra <= high)).all(1)):
            ref[j] = hit_face(local, extra[j], new_axes[j], directions[j], exact=True)
        for i in members:
            parent = hit_face(local, points[i], axes[i], top.edges.normal[i])
            def score(j):
                if j is None:
                    return "abstain"
                if parent is None or ref[j] is None:
                    return "ambiguous"
                if ref[j] == parent:
                    return "face"
                return "patch" if groups[subset[parent]] == groups[subset[ref[j]]] else "other"
            if triangle:
                proposal = choices[i]
                results.append(dict(hit=int(i), label=int(label), **proposal,
                                    first_score=score(proposal["first"]), second_score=score(proposal["second"])))
                continue
            near = np.flatnonzero((abs(extra-points[i]) <= 1.25).all(1))
            available = Counter(score(j) for j in near)
            results.append(dict(hit=int(i), label=int(label), available=available, selection=choices[i],
                                scores={k: score(j) for k, j in choices[i].items()}))
    if len(results) != case["small_hits"]:
        raise ValueError("changed observation count")
    return dict(id=name, seed=seed, clear=not row["reference"]["intersection_pairs"], hits=results)


def controls(base, nested, *, pinned=False):
    hashes = [digest(base), digest(nested)]
    if pinned and hashes[1] != "1cc6cd8a3647993063879b46a5b12769f64600238679dc53a74414821cca853f":
        raise ValueError("changed B23")
    doc = json.loads(nested.read_text())
    if hashes[0] != doc["audit"] or hashes[0] != "5fe83df1d7bcee328f8c1c73f533438c75e16eb42a1613abee1f4344d23bbb93":
        raise ValueError("changed B20")
    rows = {(a["seed"], a["id"]): a for run in json.loads(base.read_text())["runs"]
            for a, _ in run["pairs"] if a["id"] in run["gains"]}
    return hashes, doc, rows


def main():
    parser = argparse.ArgumentParser()
    for key in ("base", "nested", "out"):
        parser.add_argument(key, type=Path)
    parser.add_argument("--triangle", action="store_true", help="B31 independent coplanar support")
    args = parser.parse_args()
    if args.out.exists():
        parser.error("new report required")
    start = monotonic()
    hashes, doc, rows = controls(args.base, args.nested, pinned=args.triangle)
    results = []
    for case in doc["cases"]:
        row = rows.pop((case["seed"], case["id"]))
        results.append(inspect(args.base.parent, args.nested.parent, row, case, args.triangle))
    if rows or hashes != [digest(args.base), digest(args.nested)]:
        raise ValueError("changed or incomplete cases")
    atomic_bytes(args.out, json.dumps(dict(inputs=hashes, seconds=monotonic()-start, cases=results),
                                      allow_nan=False, indent=2).encode())


if __name__ == "__main__":
    main()
