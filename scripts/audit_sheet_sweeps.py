"""B38. Known clearance and between-frame crossings on frozen garment QEF paths."""
import argparse
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from time import monotonic

import numpy as np

from audit_qef_samples import B33, replay
from genesis_lite.gre.data import digest
from genesis_lite.io import atomic_bytes
from probe_patch_qef import apply, measured_positions

CHECK = Path("build/runtime/bin/genesis-check")


def run(folder, start):
    try:
        p = subprocess.run([CHECK, folder, "--sheet-from", start, "--clearance", ".001"],
                           capture_output=True, text=True, timeout=120)
    except subprocess.TimeoutExpired:
        return {"status": "UNVERIFIED", "incomplete": "timeout"}
    if p.returncode == 1:
        return {"status": "REJECTED", "error": p.stderr.strip()}
    result = json.loads(p.stdout)
    if (result["format"] != "sheet-clearance-v1" or
            p.returncode != {"PASS": 0, "FAIL": 2, "UNVERIFIED": 3}[result["status"]]):
        raise ValueError("unexpected native result")
    return result


def evaluate(folder, a, b, faces):
    n, m = len(a), len(faces)
    links = [dict(id="garment", first_vertex=0, first_face=0, vertices=n, faces=m),
             dict(id="probe", first_vertex=n, first_face=m, vertices=4, faces=2)]
    (folder/"report.json").write_text(json.dumps(dict(links=links, meters_per_unit=1)))
    lo, hi = np.minimum(a.min(0), b.min(0)), np.maximum(a.max(0), b.max(0))
    y, z = lo[1:]-.01
    u, v = hi[1:]+.01
    origin = .75*a[0, 0]+.25*b[0, 0]
    speed = 8*(hi[0]-lo[0]+.01)
    triangles = np.vstack((faces+1, n+np.array([[1, 2, 3], [1, 3, 4]])))

    def write(path, t, safe=False):
        x = lo[0]-.002 if safe else origin+speed*(t-.25)
        plane = [[x, y, z], [x, u, z], [x, u, v], [x, y, v]]
        with path.open("w") as f:
            np.savetxt(f, np.vstack(((1-t)*a+t*b, plane)), fmt="v %.17g %.17g %.17g")
            np.savetxt(f, triangles, fmt="f %d %d %d")

    start, end = folder/"start.obj", folder/"mesh.obj"
    result = {}
    for safe in (True, False):
        write(start, 0, safe)
        write(end, 1, safe)
        result["safe" if safe else "cross"] = run(folder, start)
    for t in (0., .5, 1.):
        write(end, t)
        result[str(t)] = run(folder, end)
    return result


def main():
    parser = argparse.ArgumentParser()
    for key in ("base", "control", "out"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("new report required")
    binary, start, cases = digest(CHECK), monotonic(), []
    with TemporaryDirectory(dir=args.out.parent) as tmp:
        for row, _, _, _, top, old, moves in replay(args.base, args.control):
            new, status = apply(old, moves, measured_positions(top), 2/(top.edges.side-1))
            if top.edges.side != 64 or status != "measured":
                raise ValueError("changed QEF control")
            results = evaluate(Path(tmp), old.vertices*row["scale"], new.vertices*row["scale"], old.faces)
            ok = all(v["status"] == ("FAIL" if k == "cross" else "PASS") for k, v in results.items())
            cases.append(dict(id=row["id"], seed=row["seed"], passed=ok, results=results))
    if digest(CHECK) != binary or len(cases) != 60:
        raise ValueError("changed checker or cohort")
    report = dict(binary=binary, control=B33, cases=cases, seconds=monotonic()-start,
                  passed=all(c["passed"] for c in cases))
    atomic_bytes(args.out, json.dumps(report, indent=2, allow_nan=False).encode())
    if not report["passed"]:
        raise SystemExit("B38 failed, see report")


if __name__ == "__main__":
    main()
