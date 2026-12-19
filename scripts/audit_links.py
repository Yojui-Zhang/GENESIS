"""Check sparse incidence IDs against indexed slices and native eligibility."""
import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np

from genesis_lite.gre.data import digest
from genesis_lite.gre.layers.face_links import read_topology, trace_links
from genesis_lite.io import atomic_bytes
from prepare_links import DATA, EXE


def check_candidates(top, exported, counts, folds):
    """Rebuild eligible pairs in perimeter order independently of C++."""
    from audit_sheet_errors import arc_flags, perimeter

    data, face, hit, mate = top
    _, group, size = np.unique(face, return_inverse=True, return_counts=True)
    first, flags = arc_flags(top)
    mask = flags["strict" if folds else "blocked"]
    conflicts = np.unique(group[first[mask | flags["orientation"] | flags["crossing"]]])
    if len(conflicts) != counts["conflicting_faces"]:
        raise ValueError("conflict union mismatch")
    edge = np.repeat(np.arange(len(data.edges)), np.diff(data.offsets))
    normal = np.rint(data.normal.astype(float)*32767)/32767
    order, enter = perimeter(top, edge, normal)
    perm = np.lexsort((order, group))
    rank = np.arange(len(hit)) - np.repeat(size.cumsum()-size, size)
    valid = ~np.isin(group, conflicts)
    expected = []
    for diff in range(1, size.max()):
        idx = np.flatnonzero(valid[:-diff] & (group[:-diff] == group[diff:]))
        a, b = perm[idx], perm[idx+diff]
        u, v = normal[hit[a]], normal[hit[b]]
        blocked = (((u+v)**2).sum(1) < .05**2 if folds else (u*v).sum(1) < -.9)
        keep = (enter[a] != enter[b]) & ~((edge[hit[a]] == edge[hit[b]]) & blocked)
        g = group[idx]
        expected.append(np.column_stack((mate[a] == hit[b], g+1, size[g], rank[idx], rank[idx+diff]))[keep])
    def sorted_rows(x):
        return x[np.lexsort(x.T)]
    if not np.array_equal(sorted_rows(np.concatenate(expected)), sorted_rows(exported[:, -5:])):
        raise ValueError("native pair rank, eligibility or label mismatch")
    return len(exported)


def audit(root, row, structured=False):
    folder = root/row["id"]
    payload, labels = folder/"scan/crossings.bin", folder/"links.bin"
    source = DATA/(row["id"]+".npz")
    if digest(source) != row["source"]:
        raise ValueError("changed source")
    topology = read_topology(payload, labels, payload_sha=row["payload"], links_sha=row["links"])
    with np.load(source, allow_pickle=False) as src:
        v = src["v"].astype(float)
        center = (v.min(0)+v.max(0))/2
        scale = np.ptp(v, axis=0).max()/1.8
        traced = trace_links((v-center)/scale, src["f"], topology.edges, return_ids=True)
    if any(not np.array_equal(x, y) for x, y in zip(topology[1:], traced)):
        raise ValueError("source incidence mismatch")
    with TemporaryDirectory() as tmp:
        out = Path(tmp)/"examples"
        subprocess.run([EXE, "examples", payload, out, "--directed", "--sheet", "--links", labels],
                       check=True, timeout=120)
        info = json.loads((out/"report.json").read_text())
    if (info["grid_faces"] != 1+np.count_nonzero(np.diff(topology.face))
            or info["open_ends"] != np.count_nonzero(topology.mate == -1)):
        raise ValueError("native incidence counts disagree")
    extra = {}
    if structured:
        from train_links import examples
        for folds, name in [(False, "gle2"), (True, "gle3")]:
            pairs, counts = examples(row, root=root, structured=True, folds=folds)
            extra[name] = check_candidates(topology, pairs, counts, folds)
    return dict(hits=len(topology.edges.fraction), **extra, **{k: info[k] for k in (
        "grid_faces", "open_ends", "orientation_faces", "blocked_faces",
        "crossing_faces", "conflicting_faces")})


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("index", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--structured", action="store_true")
    args = parser.parse_args()
    index = json.loads(args.index.read_text())
    if index["format"] not in ("sheet-links-v1", "directed-sheet-val-v2"):
        parser.error("unsupported manifest")
    binary = digest(EXE)
    totals = Counter()
    cases = []
    for row in index["cases"]:
        stats = audit(args.index.parent, row, args.structured)
        totals.update(stats)
        cases.append(dict(id=row["id"], **stats))
    if not cases or digest(EXE) != binary:
        raise ValueError("empty audit or changed binary")
    args.out.mkdir(parents=True)
    result = dict(format="link-audit-v1", binary=binary, index=digest(args.index),
                  totals=totals, cases=cases)
    atomic_bytes(args.out/"audit.json", json.dumps(result, indent=2).encode())
    print(len(cases), totals)


if __name__ == "__main__":
    main()
