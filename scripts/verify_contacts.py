"""Check all prior hinge outputs against their independent CGAL triangle intersections."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from functools import partial
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from genesis_lite.gre.data import digest
from genesis_lite.io import atomic_bytes

BIN = Path("build/runtime/bin")
POSES = ("closed", "half", "open", "interval")


def run(task, *, base: Path):
    name, mode, reference = task
    parent = base / "assemblies" / name / "local24"
    pose = "open" if mode == "interval" else mode
    manifest = base / "part_full" / name / "local24.json"
    with TemporaryDirectory() as scratch:
        asset = Path(scratch) / "sample"
        cmd = [BIN / "genesis-assemble", manifest, asset, "--no-preview", "--joints",
               parent / (pose+".json"), "--max-faces", "1500000", "--max-tests", "250000000"]
        if mode == "interval":
            cmd.append("--sweep")
        p = subprocess.run(cmd, text=True, capture_output=True)
        if p.returncode:
            raise ValueError(f"{name} {mode} {p.stderr[:240]}")
        meta = json.loads((asset / "report.json").read_text())
        if (parent / pose / "mesh.obj").is_file():
            if digest(asset / "mesh.obj") != digest(parent / pose / "mesh.obj"):
                raise ValueError("replay changed")
        audit = meta["collision"]
        if not audit["meters_per_unit"] or audit["pair_count"] != 1:
            raise ValueError("unit or link mismatch")
        result = {"asset": name, "mode": mode, "manifest": digest(manifest),
                  "mesh": digest(asset / "mesh.obj"), "audit": audit, "peak_kib": meta["peak_kib"]}
        if mode != "interval":
            pair = audit["pairs"][0] if audit["pairs"] else {}
            wit = pair.get("witness", pair.get("touch", {}))
            count = sum(wit.get(k, 0) for k in ("crossing_triangle_pairs", "contact_triangle_pairs", "overlapping_faces"))
            truth = reference["methods"]["local24"]["poses"][mode]["contact_pairs"]
            result.update(cgal_surface_pairs=truth, native_surface_pairs=count, exact=count == truth,
                          source_contacts=reference["source_contact"][mode])
        else:
            accepted = audit["status"] == "PASS"
            cmd[2] = Path(scratch) / "strict"
            p = subprocess.run(cmd + ["--strict"], text=True, capture_output=True)
            if p.returncode != {"PASS": 0, "FAIL": 2, "UNVERIFIED": 3}[audit["status"]] or cmd[2].exists() != accepted:
                raise ValueError("strict mode published an invalid candidate or lost a valid one")
        print(name, mode, audit["status"], audit["probes"], result.get("exact"), flush=True)
        return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out", type=Path)
    ap.add_argument("--base", type=Path, default=Path("workspace/p2"))
    ap.add_argument("--workers", type=int, choices=range(1, 7), default=3)
    args = ap.parse_args()
    index = args.base / "assemblies" / "results.json"
    prior = json.loads(index.read_text())["cases"]
    if len(prior) != 15:
        raise ValueError("expected the complete 15-asset diagnostic cohort")
    with ThreadPoolExecutor(args.workers) as pool:
        jobs = [(name, mode, reference) for name, reference in prior.items() for mode in POSES]
        rows = list(pool.map(partial(run, base=args.base), jobs))
    summary = {}
    for mode in POSES:
        group = [r for r in rows if r["mode"] == mode]
        summary[mode] = {key: sum(r["audit"]["status"] == key for r in group)
                         for key in ("PASS", "FAIL", "UNVERIFIED")}
        summary[mode]["exact"] = sum(r.get("exact", False) for r in group) if mode != "interval" else None
    report = dict(format="native-contact-study-v1", source=digest(index), binary=digest(BIN/"genesis-assemble"),
                  data=digest(Path("configs/hinge.lock.json")), summary=summary, cases=rows)
    atomic_bytes(args.out, json.dumps(report, indent=2, allow_nan=False).encode())
    print(summary)


if __name__ == "__main__":
    main()
