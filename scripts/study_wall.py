"""E4b: preserve hole and pin, compare explicit local support to a locked outer body."""
import argparse
from collections import Counter
import json
from pathlib import Path
from statistics import mean
import time

import numpy as np
import trimesh

from check_sections import BIN, bundle, request, run
from genesis_lite.io import digest
from study_gauge import check_receipt
from study_sections import SEEDS, section_radii, write

CONTROL = "4936b8afac53cb8183078bfd611e1addb5563901eadae44f54badf6785312eb9"
PROFILES = (((2.9, 1.2), (1, 0)), ((2.9, 1.2), (-1, 0)), ((1.2, 2.9), (0, 1)),
            ((1.2, 2.9), (0, -1)), ((2.9, 1.2), (0, 0)), ((2, 1.1), (1, 0)))
ARMS = dict(verify=(False, 1), locked=(True, 0), support=(True, 1))


def read_field(folder):
    return np.fromfile(folder/"candidate/coarse.f32", "<f4").reshape(24, 24, 24)


def check_region(before, after, axes, center):
    changed = np.any(before.view(np.uint32) != after.view(np.uint32), -1)
    if not any(center):
        if changed.any():
            raise ValueError("centered edit changed")
        return 0
    x, y = np.mgrid[:24, :24]-11.5
    dx, dy = center  # all shifted probes are one pitch
    a, b = axes if dx else axes[::-1]
    forward = dx*x+dy*y-1
    lateral = np.abs(dx*y-dy*x)
    region = (forward > 0) & (forward < a+.75+1+2) & (lateral < b+.75+1)
    if changed[~region].any():
        raise ValueError("support escaped declared region")
    return int(changed.sum())


def evaluate(path, req):
    r = run(path, req)
    tests = check_receipt(r, req)
    if r["effective_axes"] != req["axes"] or r["support"]["max_shift"] > req["wall"]["allowance"]:
        raise ValueError("unrequested change")
    result = dict(status=r["status"], reason=r.get("reason"), field=r["field_sha256"],
                  peak=r["peak_kib"], ms=r["elapsed_ms"], report=digest(path/"candidate/report.json"),
                  support=r["support"], tests=tests)
    if r["status"] == "PASS":
        mesh = trimesh.load_mesh(path/"candidate/mesh.obj", process=False)
        rays = section_radii(mesh, req["center"], 64)
        actual = np.column_stack((r["section"]["inner"], r["section"]["outer"]))
        if rays is None or not np.allclose(rays, actual, atol=1e-5, rtol=0):
            raise ValueError("native section mismatch")
        thickness = float(np.diff(rays).min())
        if thickness < req["wall"]["minimum"]:
            raise ValueError("inadequate thickness")
        theta = np.arange(64)*np.pi/32
        a, b = req["axes"]
        expected = 1/np.hypot(np.cos(theta)/a, np.sin(theta)/b)
        result.update(mesh=r["mesh_sha256"], radial=float(np.abs(rays[:, 0]-expected).mean()),
                      thickness=thickness, span=r["span"])
    return result


def compare(rows):
    valid = [r for r in rows if all(r[k]["status"] == "PASS" for k in ARMS)]
    lost = [r["id"] for r in rows if r["verify"]["status"] == "PASS" and r["support"]["status"] != "PASS"]
    stats = dict(common=len(valid), lost=lost)
    for arm in ARMS:
        stats[arm] = dict(counts=dict(Counter(r[arm]["status"] for r in rows)),
                          radial=mean(r[arm]["radial"] for r in valid) if valid else None,
                          ms=mean(r[arm]["ms"] for r in rows), peak=max(r[arm]["peak"] for r in rows))
    stats["changed"] = sum(r["changed"] > 0 for r in rows)
    stats["largest_span_change"] = max((max(abs(np.subtract(r["support"]["span"], r["verify"]["span"])))
                                        for r in valid), default=None)
    a, b = stats["verify"], stats["support"]
    stats["advance"] = (len(rows) == 18 and not lost and bool(valid) and b["radial"] <= a["radial"]+.01
                        and b["counts"].get("PASS", 0) > a["counts"].get("PASS", 0)
                        and not b["counts"].get("UNVERIFIED"))
    return stats


def study(root, out):
    baseline = root/"e4a/scores.json"
    if digest(baseline) != CONTROL or not json.loads(baseline.read_bytes())["advance"]:
        raise ValueError("unexpected gauge baseline")
    start = time.monotonic()
    binary = digest(BIN)
    out.mkdir()
    rows = []
    pin = dict(radius=.7, gap=.06, growth=0, guide=False)
    for seed in SEEDS:
        for height in ("flat", "tall", 12):
            for i, (axes, center) in enumerate(PROFILES):
                req = request(seed, height, axes, center, pin=pin, detail="adaptive")
                name = f"{seed}-{height}-{i}"
                entry = dict(id=name, request=req)
                path = out/name
                path.mkdir()
                for arm, (guide, allowance) in ARMS.items():
                    wall = dict(minimum=.75, guide=guide, allowance=allowance)
                    entry[arm] = evaluate(path/arm, req | dict(wall=wall))
                for k in ("field", "status", "mesh"):
                    if entry["locked"].get(k) != entry["verify"].get(k):
                        raise ValueError("locked result changed")
                before, after = read_field(path/"verify"), read_field(path/"support")
                entry["changed"] = check_region(before, after, axes, center)
                entry["added"] = int(((before >= 0) & (after < 0)).sum())
                if ((before < 0) & (after >= 0)).any():
                    raise ValueError("support removed material")
                write(path/"result.json", entry)
                rows.append(entry)
        if sum(p.stat().st_size for p in out.rglob("*") if p.is_file()) > 1020*2**20:
            raise RuntimeError("disk budget")
        print(seed, round(time.monotonic()-start, 2), flush=True)
    if digest(BIN) != binary:
        raise ValueError("binary changed")
    summary = {s: compare([r for r in rows if r["request"]["seed"] == s]) for s in SEEDS}
    write(out/"scores.json", dict(format="section-wall-v1", source=CONTROL, manifest=bundle(), binary=binary,
                                  rows=rows, results=summary, advance=all(r["advance"] for r in summary.values()),
                                  seconds=time.monotonic()-start))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    study(args.root, args.out)
