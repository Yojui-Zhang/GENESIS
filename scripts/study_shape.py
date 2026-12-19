"""E2a. Paired native Studio requests. These are necessary shape checks only."""
import argparse
import json
import subprocess
from pathlib import Path

import trimesh

from genesis_lite.gre.data import digest
from genesis_lite.io import atomic_bytes

PROMPTS = dict(ring="round ring with a central hole", sphere="solid sphere",
               column="tall vertical cylinder", disk="flat horizontal disk")
BIN = Path("build/runtime/bin/genesis-run")
MODEL = Path("workspace/production-wtjButX4/deploy")


def shape_checks(kind, xyz, solid, euler):
    x, y, z = map(float, xyz)
    if min(x, y, z) <= 0:
        raise ValueError("degenerate mesh")
    ratio = z / max(x, y)
    failures = []
    if not solid:
        failures.append("solid")
    if euler != (0 if kind == "ring" else 2):
        failures.append("euler")
    if ((kind == "sphere" and max(x, y, z) / min(x, y, z) > 1.2)
            or (kind == "column" and ratio < 1.5) or (kind == "disk" and ratio > .5)):
        failures.append("proportions")
    return dict(hit=not failures, failures=failures, xyz=[x, y, z], ratio=ratio, euler=int(euler))


def evaluate(kind, mesh):
    solid = mesh.is_volume and mesh.body_count == 1
    return dict(shape_checks(kind, mesh.extents, solid, mesh.euler_number), pieces=int(mesh.body_count))


def run(out, kind, seed, budget, *, binary=BIN, probe=None, prompt=None):
    path = out / f"{kind}-{seed}-{budget}"
    cmd = list(map(str, [binary, MODEL, PROMPTS[kind] if prompt is None else prompt, path, "--heun", "--views", 3,
                         "--size", 512, "--strict", "--iterations", budget,
                         "--seed", seed, "--threads", 2, "--steps", 20]))
    if probe is not None:
        cmd.extend(["--probe", probe])
    row = dict(kind=kind, seed=seed, budget=budget, argv=cmd, hit=False, status="unknown")
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    except subprocess.TimeoutExpired:
        return dict(row, reason="timeout")
    if proc.returncode:
        if proc.returncode == 2:
            row["status"] = "reject"
        return dict(row, code=proc.returncode, reason=proc.stderr)
    report = json.loads((path/"report.json").read_text())
    if report.get("probe") != probe or report["diagnostic_only"] != (probe is not None):
        return dict(row, reason="unexpected probe or publication mode")
    if report["collision"]["status"] != "PASS":
        return dict(row, reason="unverified output")
    mesh = path/"mesh.obj"
    return dict(row, **evaluate(kind, trimesh.load_mesh(mesh, process=False)), status="static_pass",
                mesh=digest(mesh), report=digest(path/"report.json"), total_ms=report["total_ms"],
                accepted=sum(step.get("accepted", False) for step in report["history"]))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("out", type=Path)
    out = p.parse_args().out
    pins = dict(line.split()[::-1] for line in Path("configs/studio_e0.sha256").read_text().splitlines())

    def verify():
        paths = [BIN, MODEL/"manifest.json", *sorted(MODEL.glob("*.onnx"))]
        if any(digest(f) != pins[str(f)] for f in paths) or len(paths) != 7:
            raise ValueError("unfrozen E0 weights or runtime")
        return {str(f):pins[str(f)] for f in paths}

    hashes = verify()
    out.mkdir(parents=True)
    rows = []
    for kind in PROMPTS:
        for seed in (17, 29, 43):
            for budget in (0, 8):
                row = run(out, kind, seed, budget)
                rows.append(row)
                print(kind, seed, budget, row["status"], row.get("failures"), row.get("accepted"), flush=True)
                if sum(f.stat().st_size for f in out.rglob("*") if f.is_file()) > 256 * 2**20:
                    raise RuntimeError("disk limit")
    verify()
    pairs = list(zip(rows[::2], rows[1::2]))
    losses = [[a["kind"], a["seed"]] for a,b in pairs if a["hit"] and not b["hit"]]
    hits = [sum(r["hit"] for r in rows[k::2]) for k in (0, 1)]
    result = dict(format="studio-shape-v1", hashes=hashes, rows=rows, hits=hits, losses=losses,
                  improved=hits[1] > hits[0] and not losses)
    atomic_bytes(out/"scores.json", json.dumps(result, allow_nan=False, indent=2).encode())
    print(hits, losses)


if __name__ == "__main__":
    main()
