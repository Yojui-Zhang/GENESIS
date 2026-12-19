"""B39/B40: analytic narrow crossings and safe controls under linear deformation."""
import argparse
from itertools import product
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from time import monotonic

import numpy as np

from genesis_lite.gre.data import digest
from genesis_lite.io import atomic_bytes

BASE = "77cd003a739299f50d485dbe2967383e43c53378325e2d99bc67b5153eff1437"


def fixture(folder, drift, reverse, tau, gap, same):
    square = np.array([[-1., -1.], [1., -1.], [1., 1.], [-1., 1.]])
    faces = np.array([[1, 2, 3], [1, 3, 4]])
    links = [dict(id="a", first_vertex=0, first_face=0, vertices=8, faces=4)] if same else [
        dict(id=name, first_vertex=i*4, first_face=i*2, vertices=4, faces=2) for i, name in enumerate("ab")]
    (folder/"report.json").write_text(json.dumps(dict(links=links)))
    for t, name in enumerate(("start.obj", "mesh.obj")):
        a = square @ [[1+.15*t, .1*t], [0., 1-.1*t]]
        b = square @ [[1-.1*t, 0.], [-.2*t, 1+.1*t]]
        z = drift*t
        heights = [z]*4 + [z+(2*gap if tau is None else t-tau)]*4
        with (folder/name).open("w") as f:
            np.savetxt(f, np.column_stack((np.vstack((a, b)), heights)), fmt="v %.17g %.17g %.17g")
            np.savetxt(f, np.vstack((faces, 4+(faces[:, ::-1] if reverse else faces))), fmt="f %d %d %d")


def run(exe, folder, same, gap, tau):
    cmd = [exe, folder, "--sheet-from", folder/"start.obj", "--clearance", str(gap)]
    if same:
        cmd.append("--sheet-self")
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    except subprocess.TimeoutExpired:
        return dict(status="UNVERIFIED", reason="timeout", passed=False)
    if p.returncode == 1:
        return dict(status="REJECTED", reason=p.stderr.strip(), passed=False)
    result = json.loads(p.stdout)
    if p.returncode != {"PASS": 0, "FAIL": 2, "UNVERIFIED": 3}[result["status"]]:
        raise ValueError("inconsistent status")
    rows = result["self" if same else "pairs"]
    row = rows[0]
    passed = result["status"] == row["status"] == "PASS"
    if tau is not None:
        hit = row.get("witness", {})
        passed = (result["status"] == row["status"] == "FAIL" and
                  abs(hit["t"]-tau) < gap and hit["distance_upper_bound"] < gap)
    return dict(result, passed=passed)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    parser.add_argument("--baseline", action="store_true")
    parser.add_argument("--same", action="store_true")
    args = parser.parse_args()
    if args.out.exists() or (args.baseline and args.same):
        parser.error("new report required, B38 has no same-layer mode")
    exe = Path("workspace/p25/genesis-check-b38" if args.baseline else "build/runtime/bin/genesis-check")
    binary = digest(exe)
    if args.baseline and binary != BASE:
        raise ValueError("changed B38 binary")
    start, cases = monotonic(), []
    with TemporaryDirectory(dir=args.out.parent) as tmp:
        for drift, reverse, gap, tau in product((0, 2), (False, True), (.001, .00001, .000001),
                                                (None, 1/3, 2/7, 5/11, 8/13)):
            fixture(Path(tmp), drift, reverse, tau, gap, args.same)
            result = run(exe, Path(tmp), args.same, gap, tau)
            cases.append(dict(drift=drift, reverse=reverse, gap=gap, tau=tau, result=result))
    if digest(exe) != binary:
        raise ValueError("changed checker")
    report = dict(binary=binary, same=args.same, cases=cases, seconds=monotonic()-start,
                  passed=all(c["result"]["passed"] for c in cases))
    atomic_bytes(args.out, json.dumps(report, indent=2, allow_nan=False).encode())
    if not report["passed"]:
        raise SystemExit("unconfirmed control, see report")


if __name__ == "__main__":
    main()
