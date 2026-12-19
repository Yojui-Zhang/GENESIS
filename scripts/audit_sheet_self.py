"""B41: nonincident face clearance on the frozen B33 linear QEF trajectories."""
import argparse
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from time import monotonic

import numpy as np

from audit_qef_samples import B33, replay
from audit_sheet_sweeps import CHECK
from genesis_lite.gre.data import digest
from genesis_lite.io import atomic_bytes
from probe_patch_qef import apply, measured_positions


def audit(folder, start):
    cmd = [CHECK, folder, "--sheet-from", start, "--sheet-self", "--clearance", "1e-5",
           "--max-tests", "5000000"]
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
    except subprocess.TimeoutExpired:
        return dict(status="UNVERIFIED", incomplete="timeout")
    if p.returncode == 1:
        return dict(status="REJECTED", error=p.stderr.strip())
    r = json.loads(p.stdout)
    if (r["scope"] != "inter-layer-and-nonincident-self" or len(r["self"]) != 1 or r["pairs"]
            or p.returncode != {"PASS": 0, "FAIL": 2, "UNVERIFIED": 3}[r["status"]]):
        raise ValueError("invalid self report")
    return r


def evaluate(folder, old, new, scale):
    meta = dict(links=[dict(id="garment", first_vertex=0, first_face=0,
                            vertices=len(old.vertices), faces=len(old.faces))], meters_per_unit=1)
    (folder/"report.json").write_text(json.dumps(meta))
    target, start = folder/"mesh.obj", folder/"start.obj"
    results = {}
    for key, mesh in [("before", old), ("after", new)]:
        with target.open("w") as out:
            np.savetxt(out, mesh.vertices*scale, fmt="v %.17g %.17g %.17g")
            np.savetxt(out, mesh.faces+1, fmt="f %d %d %d")
        results[key] = audit(folder, target)
        if key == "before":
            target.replace(start)
    results["motion"] = audit(folder, start)
    return results


def main():
    parser = argparse.ArgumentParser()
    for key in ("base", "control", "out"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("new report required")
    binary, begin, cases = digest(CHECK), monotonic(), []
    with TemporaryDirectory(dir=args.out.parent) as tmp:
        for row, _, _, _, top, old, moves in replay(args.base, args.control):
            new, status = apply(old, moves, measured_positions(top), 2/(top.edges.side-1))
            if status != "measured" or top.edges.side != 64:
                raise ValueError("changed candidate")
            results = evaluate(Path(tmp), old, new, row["scale"])
            cases.append(dict(seed=row["seed"], id=row["id"], **results))
    if digest(CHECK) != binary or len(cases) != 60:
        raise ValueError("changed checker or cohort")
    statuses = [(c["before"]["status"], c["after"]["status"], c["motion"]["status"]) for c in cases]
    passed = any(a == "PASS" for a, _, _ in statuses) and all(
        a in ("FAIL", "PASS") and b in ("FAIL", "PASS") and
        s == ("FAIL" if a == "FAIL" else "PASS") and (a == "FAIL" or b == "PASS")
        for a, b, s in statuses)
    report = dict(binary=binary, control=B33, seconds=monotonic()-begin, cases=cases, passed=passed)
    atomic_bytes(args.out, json.dumps(report, indent=2, allow_nan=False).encode())
    if not passed:
        raise SystemExit("B41 not confirmed, see report")


if __name__ == "__main__":
    main()
