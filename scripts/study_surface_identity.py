"""R2a: audit native material dependencies and cylindrical texel aliasing offline."""
import argparse
from collections import Counter
from dataclasses import dataclass, replace
import json
from pathlib import Path
import subprocess
import time

import numpy as np
import trimesh

from genesis_lite.io import digest
from scripts.r1b.data import publish, verify

MODEL = Path("workspace/p5/attention17/deploy")
BINARY = Path("build/runtime/bin/genesis-run")
MODEL_SHA = "226310f0180895a3e2b0ee0f86b82bc87ca8c50f59f4c8735b0582476044bb97"
BINARY_SHA = "8fd7199307197db24f93d2c8986e1d10e86e58033889b3a6a511e903370aafc9"


@dataclass(frozen=True)
class Anchor:
    mesh: str
    part: str
    face: int
    bary: tuple[float, float, float]

    def resolve(self, mesh, part, triangles):
        b = np.asarray(self.bary)
        if (not self.mesh or not self.part or (self.mesh, self.part) != (mesh, part)
                or type(self.face) is not int or not 0 <= self.face < len(triangles)
                or b.shape != (3,) or not np.isfinite(b).all() or b.min() < 0
                or abs(b.sum()-1) > 1e-12):
            raise ValueError("unbound surface")
        return b @ triangles[self.face]


def aliasing(points, width):
    x, y, z = points.T
    if not np.isfinite(points).all() or width != 32 or not len(points):
        raise ValueError("bad surface input")
    s = np.clip(((.5+np.arctan2(y, x)/6.283185307)*width).astype(int), 0, width-1)
    t = np.clip(((.5-.5*z)*width).astype(int), 0, width-1)
    index = t*width+s
    radius = np.hypot(x, y)
    high, low = np.full(width**2, -np.inf), np.full(width**2, np.inf)
    np.maximum.at(high, index, radius)
    np.minimum.at(low, index, radius)
    spread = high-low
    return dict(faces=len(x), occupied=int(np.isfinite(high).sum()),
                wide=int((spread >= .1).sum()), max_span=float(spread.max()))


def generate(prompt, seed, material, views, dest):
    cmd = [BINARY, MODEL, prompt, dest, "--threads", "1", "--steps", "16", "--seed", str(seed),
           "--material", material, "--views", str(views), "--size", "128", "--coarse-only",
           "--guidance", "1.5", "--slope-offset"]
    try:
        run = subprocess.run(cmd, timeout=30, capture_output=True, text=True)
    except subprocess.TimeoutExpired:
        return dict(status="unknown", reason="timeout")
    if run.returncode:
        return dict(status="rejected" if run.returncode in (1, 2) else "unknown",
                    reason=run.stderr[:200], code=run.returncode)
    report = json.loads((dest/"report.json").read_bytes())
    maps = np.fromfile(dest/"material.f32", "<f4")
    if (maps.size != 8*32*32 or not np.isfinite(maps).all() or report["prompt"] != prompt
            or report["material_prompt"] != material or report["seed"] != seed
            or len(list(dest.glob("view_*.png"))) != views):
        raise ValueError("bad native outputs")
    return dict(status="returned", collision=report["collision"]["status"],
                diagnostic=report["diagnostic_only"], ms=report["total_ms"],
                peak_kib=report["peak_rss_kib"], mesh=digest(dest/"mesh.obj"),
                maps=digest(dest/"material.f32"), field=digest(dest/"field.f32"),
                first=digest(dest/"view_0000.png"))


def study(out):
    start = time.monotonic()
    verify(MODEL/"manifest.json", MODEL, MODEL_SHA)
    verify(BINARY, Path("build"), BINARY_SHA)
    manifest = json.loads((MODEL/"manifest.json").read_bytes())
    for name, sha in manifest["files"].items():
        verify(MODEL/name, MODEL, sha)
    out.mkdir(parents=True)
    control = aliasing(np.array([[.25, 0., 0.], [.75, 0., 0.]]), 32)
    if control["wide"] != 1:
        raise ValueError("missed analytic counterexample")
    cases, receipts = [], Counter()
    previous = None
    for prompt in ("bar stool", "table vase", "folding chair"):
        for seed in (42, 43, 44):
            folder = out/f"case{len(cases)}"
            folder.mkdir()
            rows = [generate(prompt, seed, m, n, folder/key)
                    for key, m, n in (("one","oak",1), ("four","oak",4), ("edit","steel",4))]
            receipts.update(r.get("collision", r["status"]) for r in rows)
            case = dict(prompt=prompt, seed=seed, runs=rows, passed=False)
            cases.append(case)
            if any(r["status"] != "returned" for r in rows):
                continue
            a, b, c = rows
            stable = all(a[k] == b[k] == c[k] for k in ("mesh", "field"))
            case.update(geometry=stable, same_view=a["first"] == b["first"],
                        same_maps=a["maps"] == b["maps"], edited=b["maps"] != c["maps"])
            mesh = trimesh.load_mesh(folder/"one/mesh.obj", process=False)
            triangles = mesh.triangles
            case.update(aliasing(triangles.mean(1), manifest["material"]["size"]))
            # No part annotation exists. The whole immutable mesh is the only supported part.
            point = Anchor(a["mesh"], "whole", 0, (1/3,)*3)
            p = point.resolve(a["mesh"], "whole", triangles)
            checks = [replace(point, part="other"), replace(point, mesh=previous or "0"*64)]
            previous = a["mesh"]
            rejected = 0
            for bad in checks:
                try:
                    bad.resolve(a["mesh"], "whole", triangles)
                except ValueError:
                    rejected += 1
            case["mismatch_rejected"] = rejected
            case["passed"] = (stable and case["same_view"] and case["same_maps"] and case["edited"]
                              and rejected == 2 and all(r["peak_kib"] < 1024**2 for r in rows)
                              and np.array_equal(p, point.resolve(c["mesh"], "whole", triangles)))
    verify(BINARY, Path("build"), BINARY_SHA)
    verify(MODEL/"manifest.json", MODEL, MODEL_SHA)
    report = dict(protocol="2f7e0fc", model=MODEL_SHA, binary=BINARY_SHA, control=control,
                  cases=cases, receipts=dict(receipts), seconds=time.monotonic()-start)
    publish(out/"report.json", report)
    print(receipts, [(c["passed"], c.get("wide"), c.get("occupied")) for c in cases])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    study(parser.parse_args().out)
