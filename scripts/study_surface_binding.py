"""R2b independent numerical replay of the native static surface probe."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import time

import numpy as np

from genesis_lite.io import digest
from scripts.r1b.data import publish, verify

BIN = Path("build/r2/runtime/genesis-binding-probe")
SOURCE = Path("workspace/reuse/r1cd.1EVSIbRN/r2a")
INDEX = Path("docs/results_reuse/r2a.json")
DENIED = ["locked", "asset", "revision", "part", "layer", "range", "negative", "sum", "nan"]


def fixture(root):
    rows = []
    for x in (.25, .75):
        for y, z in [(-x, -.5), (x, -.5), (x, .5), (-x, .5)]:
            rows.append(f"v {x} {y} {z}")
    rows.extend(["f 1 2 3", "f 1 3 4", "f 5 6 7", "f 5 7 8"])
    with (root/"mesh.obj").open("x") as f:
        f.write("\n".join(rows)+"\n")
    with (root/"material.f32").open("xb") as f:
        np.full(8192, .375, "<f4").tofile(f)


def oracle(obj, maps):
    vertices, faces = [], []
    for line in obj.read_text().splitlines():
        tag, *values = line.split()
        if tag == "v":
            vertices.append(list(map(float, values)))
        elif tag == "f":
            faces.append(list(map(int, values)))
        else:
            raise ValueError("unexpected OBJ")
    triangles = np.array(vertices)[np.array(faces)-1]
    p = triangles.mean(axis=1)
    a, b, c = triangles.transpose(1, 0, 2)
    n = np.cross(b-a, c-a)
    n /= np.linalg.norm(n, axis=1)[:, None]
    x, y, z = p.T
    k = (np.clip((16+32*np.arctan2(y, x)/6.283185307).astype(int), 0, 31)
         + 32*np.clip((16-16*z).astype(int), 0, 31))
    rgb = np.fromfile(maps, "<f4").reshape(8, -1)[:3, k].T.astype(float)
    rows = []
    for i in range(4):
        base = rgb.copy()
        if i == 3:
            base[0] = [1, 0, 0]
        shade = .2 + .8*np.maximum(0, (-1 if i == 2 else 1)*n[:, :1])
        rows.append(np.column_stack((p, n, k, x if i == 1 else y, z, base, base*shade)))
    return np.stack(rows)


def run_case(out, profile, asset, root, mesh, maps):
    obj, field = root/"mesh.obj", root/"material.f32"
    verify(obj, root, mesh, 2 << 20)
    verify(field, root, maps, 32768)
    expected = oracle(obj, field)
    count = expected.shape[1]
    runs = []
    for budget in (0, 4 << 20, 1):
        dest = out/f"{asset}-{budget}"
        cmd = [BIN, profile, asset, obj, mesh, field, maps, dest]
        start = time.monotonic()
        env = dict(os.environ, GENESIS_SHARED_BYTES=str(budget), GENESIS_ORT_THREADS="1")
        subprocess.run(cmd, check=True, timeout=10, env=env)
        elapsed = time.monotonic()-start
        log = json.loads((dest/"report.json").read_bytes())
        samples = dest/"samples.f64"
        data = np.fromfile(samples, "<f8").reshape(expected.shape)
        error = float(np.max(np.abs(data-expected)))
        shared = budget > 1
        passed = (error <= 1e-9 and log["denied"] == DENIED
                  and log["revision"] == f"{mesh}-{profile}-v1"
                  and log["locked"] == count-1
                  and log["calls"] == count*(1 if shared else 4)
                  and (0 < log["bytes"] <= budget if shared else log["bytes"] == 0)
                  and elapsed <= 10 and 0 < log["peak_kib"] <= 256*1024
                  and np.array_equal(data[0, 1:], data[3, 1:])
                  and not np.array_equal(data[0, 0, 9:12], data[3, 0, 9:12])
                  and not np.array_equal(data[0, :, 7], data[1, :, 7])
                  and not np.array_equal(data[0, :, 12:], data[2, :, 12:]))
        if profile != "whole":
            passed &= np.array_equal(data[0, :2, 6], data[0, 2:, 6])
        runs.append(dict(budget=budget, passed=bool(passed), error=error, ms=elapsed*1000,
                         sha=digest(samples), **log))
    ok = all(r["passed"] for r in runs) and len({r["sha"] for r in runs}) == 1
    return dict(asset=asset, mesh=mesh, maps=maps, faces=count, runs=runs, passed=ok)


def study(out):
    start = time.monotonic()
    out.mkdir()
    fixture(out)
    cases = [run_case(out, p, p, out, digest(out/"mesh.obj"), digest(out/"material.f32"))
             for p in ("parts", "layers")]
    for i, case in enumerate(json.loads(INDEX.read_bytes())["cases"]):
        source = case["runs"][0]
        cases.append(run_case(out, "whole", f"case{i}", SOURCE/f"case{i}"/"one",
                              source["mesh"], source["maps"]))
    elapsed = time.monotonic()-start
    size = sum(p.stat().st_size for p in out.rglob("*") if p.is_file())
    ok = len(cases) == 11 and all(c["passed"] for c in cases) and elapsed <= 180 and size < (256 << 20)
    publish(out/"results.json", dict(binary=digest(BIN), index=digest(INDEX), cases=cases,
                                     seconds=elapsed, artifact_bytes=size, passed=ok))
    return ok


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    raise SystemExit(0 if study(parser.parse_args().out) else 1)
