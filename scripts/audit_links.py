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


def audit(root, row):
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
    return dict(hits=len(topology.edges.fraction), **{k: info[k] for k in (
        "grid_faces", "open_ends", "orientation_faces", "blocked_faces",
        "crossing_faces", "conflicting_faces")})


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("index", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    index = json.loads(args.index.read_text())
    if index["format"] not in ("sheet-links-v1", "directed-sheet-val-v2"):
        parser.error("unsupported manifest")
    binary = digest(EXE)
    totals = Counter()
    cases = []
    for row in index["cases"]:
        stats = audit(args.index.parent, row)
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
