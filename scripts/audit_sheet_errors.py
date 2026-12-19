"""Offline B09. Attribute missing and excess arcs on the same GXD1 observations."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from functools import partial
import hashlib
import json
from pathlib import Path

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

from genesis_lite.gre.data import digest
from genesis_lite.gre.layers.directed import DirectedEdges
from genesis_lite.gre.layers.face_links import SHIFT, SurfaceTopology, read_topology, trace_links
from genesis_lite.io import atomic_bytes


def face_exposure(faces, side, vertices, triangles, pairs):
    """Conservative proxy. A grid face overlaps the intersection of two triangle AABBs."""
    exposed = np.zeros(len(faces), bool)
    if len(pairs) == 0:
        return exposed
    low = np.column_stack(np.unravel_index(faces//3, (side,)*3))
    high = low + (np.arange(3) != faces[:, None] % 3)
    tree = cKDTree((low+high)*.5)
    points = (vertices.astype(np.float32).astype(float)+1)*((side-1)*.5)-SHIFT
    boxes = points[triangles]
    lower = boxes.min(axis=1)[pairs].max(axis=1)
    upper = boxes.max(axis=1)[pairs].min(axis=1)
    for a, b in zip(lower, upper):
        ids = tree.query_ball_point((a+b)*.5, .5+max(b-a)*.5+1e-9, p=np.inf)
        if ids:
            exposed[ids] |= ((low[ids] <= b) & (high[ids] >= a)).all(axis=1)
    return exposed


def graph(hit, mate, n):
    """Only non-isolated components produce mesh patches. Keep the isolated IDs separately."""
    use = hit < mate
    adj = coo_matrix((np.ones(use.sum(), bool), (hit[use], mate[use])), shape=(n, n))
    _, labels = connected_components(adj, directed=False)
    size = np.bincount(labels)
    return labels, size


def perimeter(top, edge, normal):
    data, face, hit, _ = top
    # Each edge appears on two faces of each orthogonal axis.
    x, y, z, d = data.edges[edge[hit]].T
    high = (x*data.side+y)*data.side+z != face//3
    horizontal = d == (face % 3+1) % 3
    forward = horizontal != high
    side = np.where(horizontal, high*2, 3-2*high)
    order = side+np.where(forward, data.fraction[hit], 1-data.fraction[hit])
    enter = forward == (normal[hit, d] < 0)
    return order, enter


def arc_flags(top):
    """Per-arc eligibility in native perimeter order. Clamping preserves order and winding."""
    data, face, hit, mate = top
    stride = len(data.fraction)
    normal = np.rint(data.normal.astype(float)*32767)/32767
    edge = np.repeat(np.arange(len(data.edges)), np.diff(data.offsets))
    keys = face.astype(np.int64)*stride+hit
    first = np.flatnonzero(hit < mate)
    second = np.searchsorted(keys, face[first].astype(np.int64)*stride+mate[first])
    a, b = hit[first], mate[first]
    same = edge[a] == edge[b]
    dot = (normal[a]*normal[b]).sum(axis=1)
    block = same & (dot < -.9)
    strict = same & (((normal[a]+normal[b])**2).sum(axis=1) < .05**2)
    order, enter = perimeter(top, edge, normal)
    reversed_arc = enter[first] == enter[second]
    lo = np.minimum(order[first], order[second])
    hi = np.maximum(order[first], order[second])
    crossing = np.zeros(len(first), bool)
    # Interleaving chords are impossible in the planar, non-crossing face decoder.
    ids = face[first]
    for k in range(1, 48):
        i = np.flatnonzero(ids[k:] == ids[:-k])
        if not len(i):
            break
        j = i+k
        cross = ((lo[i] < lo[j]) & (lo[j] < hi[i])) != ((lo[i] < hi[j]) & (hi[j] < hi[i]))
        crossing[i[cross]] = crossing[j[cross]] = True
    return first, dict(orientation=reversed_arc, blocked=block, strict=strict, crossing=crossing,
                       legal=~(block | reversed_arc | crossing))


def bridge_bound(top, predicted, labels, size, first, flags):
    """Optimistic offline connectivity after adding individually admissible truth arcs."""
    data, face, hit, truth = top
    edge = np.repeat(np.arange(len(data.edges)), np.diff(data.offsets))
    order, _ = perimeter(top, edge, data.normal)
    candidate = labels[hit[first]] != labels[truth[first]]
    feasible = candidate & ~flags["orientation"] & ~flags["blocked"]
    added = predicted.copy()
    occupied = crossing = accepted = 0
    for a in first[feasible]:
        lo, hi = np.searchsorted(face, [face[a], face[a]+1])
        b = lo + np.searchsorted(hit[lo:hi], truth[a])
        if predicted[a] >= 0 or predicted[b] >= 0:
            occupied += 1
            continue
        left, right = sorted((order[a], order[b]))
        inside = (left < order[lo:hi]) & (order[lo:hi] < right)
        # A chord crosses this candidate iff its mate lies outside.
        peers = predicted[lo:hi][inside]
        if not inside[np.searchsorted(hit[lo:hi], peers[peers >= 0])].all():
            crossing += 1
            continue
        accepted += 1
        added[a], added[b] = hit[b], hit[a]
    merged, _ = graph(hit, added, len(labels))
    return dict(bridge_candidates=candidate.sum(), bridge_blocked=(candidate & ~feasible).sum(),
                bridge_occupied=occupied, bridge_crossing=crossing, bridge_accepted=accepted,
                visible_floor=len(np.unique(merged[size[labels] > 1])))


def compare_arcs(top, predicted, exposure):
    """Truth and prediction are reciprocal global mate IDs, aligned by (face, hit)."""
    data, face, hit, truth = top
    n = len(data.fraction)
    _, inverse, sizes = np.unique(face, return_inverse=True, return_counts=True)
    multi = sizes[inverse] > 2
    local = exposure[inverse]
    first, flags = arc_flags(top)
    fn = predicted[first] != truth[first]
    fp = np.flatnonzero((hit < predicted) & (predicted != truth))
    labels, size = graph(hit, predicted, n)
    ref, ref_size = graph(hit, truth, n)
    a, b = labels[hit[first]], labels[truth[first]]
    cross = (a != b) & (size[a] > 1) & (size[b] > 1)
    isolated = (size[a] == 1) | (size[b] == 1)
    if np.any((cross | isolated) & ~fn):
        raise ValueError("unmatched arc classification")
    counts = dict(faces=len(sizes), exposed_faces=exposure.sum(), pairs=len(first),
                  multi=multi[first].sum(), exposed=local[first].sum(),
                  unused_hits=(size == 1).sum(), pieces=(size > 1).sum(),
                  truth_unused=(ref_size == 1).sum(), truth_pieces=(ref_size > 1).sum(),
                  fp=len(fp), fp_multi=multi[fp].sum(), fp_exposed=local[fp].sum(),
                  fp_between_truth=(ref[hit[fp]] != ref[predicted[fp]]).sum(),
                  fn_isolated=isolated.sum())
    counts.update(bridge_bound(top, predicted, labels, size, first, flags))
    for name, mask in (("fn", fn), ("cut", cross)):
        counts[name] = mask.sum()
        counts[name+"_multi"] = (mask & multi[first]).sum()
        counts[name+"_exposed"] = (mask & local[first]).sum()
        for key, flag in flags.items():
            counts[name+"_"+key] = (mask & flag).sum()
    return {k: int(v) for k, v in counts.items()}


def audit_case(inputs, *, data_dir=None):
    from igl.copyleft.cgal import remesh_self_intersections
    from wear_samples import DATA

    folder, row = inputs[0]
    name = row["id"]
    if not name.isascii() or not name.replace("_", "").isalnum():
        raise ValueError("invalid case ID")
    folder = folder/name
    path = (data_dir or DATA)/(name+".npz")
    if digest(path) != row["source"]:
        raise ValueError("changed source")
    with np.load(path, allow_pickle=False) as src:
        v, f = src["v"].astype(float), src["f"].astype(np.int64)
    pairs = remesh_self_intersections(v, f, detect_only=True)[2]
    if len(pairs) != row["reference"]["intersection_pairs"]:
        raise ValueError("source intersections changed")
    v = (v-row["center"])/row["scale"]
    if row["payload"] is None:
        triangles = hashlib.sha256(v[f].astype("<f4")).hexdigest()
        keys = ("id", "source", "reference", "reference_pieces", "triangles", "stage", "rejected", "payload")
        if row.get("stage") != "scan" or not row.get("rejected") or row["triangles"] != triangles:
            raise ValueError("invalid scan rejection")
        for root, case in inputs:
            if (any(case[k] != row[k] for k in keys) or digest(root/name/"triangles") != triangles
                    or (root/name/"scan").exists() or (root/name/"output").exists()):
                raise ValueError("invalid scan rejection")
        return [dict(id=name, source_pairs=len(pairs), reference_pieces=row["reference_pieces"],
                     stage="scan", rejected=row["rejected"]) for _ in inputs]
    data = DirectedEdges.read(folder/"scan/crossings.bin", sha256=row["payload"])
    truth = SurfaceTopology(data, *trace_links(v, f, data, return_ids=True))
    exposed = face_exposure(np.unique(truth.face), data.side, v, f, pairs)
    results = []
    for root, case in inputs:
        if any(case[k] != row[k] for k in ("id", "source", "payload", "reference", "reference_pieces",
                                           "center", "scale")):
            raise ValueError("unmatched input")
        payload = root/name/"scan/crossings.bin"
        result = dict(id=name, source_pairs=len(pairs), reference_pieces=case["reference_pieces"])
        if "rejected" in case:
            if digest(payload) != row["payload"] or (root/name/"output").exists():
                raise ValueError("invalid rejection")
            result["rejected"] = case["rejected"]
        else:
            top = read_topology(payload, root/name/"output/predicted.gxl",
                                payload_sha=row["payload"], links_sha=case["predicted"])
            if not np.array_equal(top.face, truth.face) or not np.array_equal(top.hit, truth.hit):
                raise ValueError("incidence mismatch")
            stats = compare_arcs(truth, top.mate, exposed)
            if (stats["fn"] != case["wrong_pairs"] or stats["fp"]*2 !=
                    2*stats["fn"]+case["open_truth"]-case["open_pred"] or
                    any(stats[k] != case[k] for k in ("pieces", "unused_hits", "pairs"))):
                raise ValueError("inconsistent link or mesh counts for "+name)
            result["arcs"] = stats
        results.append(result)
    return results


def main():
    p = argparse.ArgumentParser()
    p.add_argument("out", type=Path)
    p.add_argument("scores", type=Path, nargs="+", help="paired scores.json files in the same order of IDs")
    p.add_argument("--data-dir", type=Path, help="alternate verified garment archive directory")
    args = p.parse_args()
    manifests = [digest(path) for path in args.scores]
    docs = [json.loads(path.read_text()) for path in args.scores]
    if args.out.exists() or any(doc["format"] != "directed-sheet-val-v2" or doc.get("rescan")
                                or doc["links"] or doc["boundary"] or not doc["n"]
                                or len({r["id"] for r in doc["cases"]}) != doc["n"]
                                or len(doc["cases"]) != doc["n"] for doc in docs):
        p.error("need new output directory and complete fixed-input prediction reports")
    jobs = zip(*[[(path.parent, r) for r in doc["cases"]]
                 for path, doc in zip(args.scores, docs)], strict=True)
    with ProcessPoolExecutor(4) as pool:
        cases = list(pool.map(partial(audit_case, data_dir=args.data_dir), jobs))
    common = [all("arcs" in r for r in group) for group in cases]
    runs = []
    for doc, sha, rows in zip(docs, manifests, zip(*cases), strict=True):
        totals = {}
        for key, select in (("returned", [True]*len(rows)), ("common", common),
                            ("common_clear", [ok and not r["source_pairs"] for ok, r in zip(common, rows)])):
            valid = [r["arcs"] for ok, r in zip(select, rows) if ok and "arcs" in r]
            stats = Counter()
            for item in valid:
                stats.update(item)
            totals[key] = dict(n=len(valid), **stats)
        runs.append(dict(trial=doc.get("trial"), seed=doc.get("seed"), scores=sha, model=doc["model"],
                         cases=rows, totals=totals))
        s = totals["returned"]
        print(doc.get("seed"), doc.get("trial"), *(s.get(k, 0) for k in ("n", "fn", "fp", "cut")))
    if manifests != [digest(path) for path in args.scores]:
        raise ValueError("changed scores")
    args.out.mkdir(parents=True)
    result = dict(format="sheet-errors-v1", runs=runs)
    atomic_bytes(args.out/"audit.json", json.dumps(result, indent=2, allow_nan=False).encode())


if __name__ == "__main__":
    main()
