"""E4a: hard contact checks with or without an upstream constraint projection."""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
from statistics import mean
import time

import numpy as np
import trimesh

from check_sections import BIN, bundle, request, run
from genesis_lite.io import digest
from study_sections import SEEDS, section_radii, write

DETAIL = "477cf8dc91e78d33d75b00bde3f8091a635454d7ebb763dc4c4179c09a427d6d"
PROFILES = (((1.6, 1.6), (0, 0)), ((2, 1.1), (0, 0)), ((2.3, 2.3), (0, 0)), ((1.1, 2), (0, 1)))
LOADS = dict(fit=(-.4, .35), adjust=(.07, .35), locked=(.07, 0), oversize=(.60, .35))


def check_receipt(result, req):
    pin = req["pin"]
    axes = req["axes"]
    target = (pin["radius"]+pin["gap"])/math.cos(math.pi/48)
    expected = [min(3, a+pin["growth"], max(a, target+.1)) if pin["guide"] else a for a in axes]
    used = result["effective_axes"]
    if (len(used) != 2 or any(abs(a-b) > 1e-12 for a, b in zip(used, expected, strict=True))
            or abs(result["gauge_radius"]-target) > 1e-12 or result["gauge_sides"] != 48):
        raise ValueError("gauge or axis constraint changed")
    tests = 0
    for audit in [result.get("coarse_check", {}).get("static"), result.get("static"), result.get("pin_check")]:
        if audit:
            if audit["max_tests"] != req.get("max_tests", 80000000)-tests:
                raise ValueError("reset work limit")
            tests += audit["triangle_tests"]
    if result["peak_kib"] > 256*1024:
        raise RuntimeError("memory cap")
    if result["status"] == "PASS" and (result["pin_check"]["verified_pairs"] != 1
            or not all(a["status"] == "PASS" for a in (result["static"], result["pin_check"]))):
        raise ValueError("missing gauge evidence")
    return tests


def evaluate(folder, req):
    r = run(folder, req)
    dest = folder/"candidate"
    out = dict(status=r["status"], reason=r.get("reason"), effective=r["effective_axes"],
               tests=check_receipt(r, req), field=r["field_sha256"], report=digest(dest/"report.json"),
               ms=r["elapsed_ms"], peak_kib=r["peak_kib"], queries=r["coarse_queries"]+r["detail_queries"])
    if r["status"] == "PASS":
        mesh = trimesh.load_mesh(dest/"mesh.obj", process=False)
        rays = section_radii(mesh, req["center"], 64)
        if rays is None:
            raise ValueError("gauge clearance without complete bore section")
        a, b = r["effective_axes"]
        theta = np.arange(64)*2*math.pi/64
        expected = 1/np.hypot(np.cos(theta)/a, np.sin(theta)/b)
        out.update(mesh=r["mesh_sha256"], gauge=r["gauge_sha256"],
                   radial=float(np.abs(rays[:, 0]-expected).mean()), thickness=float(np.diff(rays).min()))
    return out


def compare(rows):
    stats = {}
    for arm in ("verify", "guide"):
        valid = [r[arm] for r in rows if r[arm]["status"] == "PASS"]
        stats[arm] = dict(counts={k: dict(Counter(r[arm]["status"] for r in rows if r["load"] == k))
                                   for k in LOADS}, peak=max(r[arm]["peak_kib"] for r in rows),
                          ms=mean(r[arm]["ms"] for r in rows),
                          radial=mean(r["radial"] for r in valid) if valid else None)
    errors = []
    for r in rows:
        u, a, k = r["verify"], r["guide"], r["load"]
        if (a["status"] == "UNVERIFIED" or (u["status"] == "PASS" and a["status"] != "PASS")
                or (k == "fit" and a["status"] != "PASS")
                or (k in ("locked", "oversize") and "PASS" in (a["status"], u["status"]))
                or (k in ("fit", "locked") and a["field"] != u["field"])
                or a["queries"] != u["queries"]):
            errors.append(r["id"])
    gain = (stats["guide"]["counts"]["adjust"].get("PASS", 0)
            - stats["verify"]["counts"]["adjust"].get("PASS", 0))
    return dict(**stats, errors=errors, gain=gain, advance=not errors and gain > 0 and len(rows) == 48)


def study(root, out):
    path = root/"e3b-shared/scores.json"
    if digest(path) != DETAIL or not json.loads(path.read_bytes())["advance"]:
        raise ValueError("missing qualified detail comparison")
    binary = digest(BIN)
    out.mkdir()
    start = time.monotonic()
    rows, summary = [], {}
    for seed in SEEDS:
        for height in ("flat", "tall", 12):
            for i, (axes, center) in enumerate(PROFILES):
                for key, (delta, growth) in LOADS.items():
                    name = f"{seed}-{height}-{i}-{key}"
                    pin = dict(radius=round(min(axes)+delta, 2), gap=.06, growth=growth)
                    req = request(seed, height, axes, center, detail="adaptive")
                    path = out/name
                    path.mkdir()
                    entry = dict(id=name, request=req, pin=pin, load=key)
                    for arm in ("verify", "guide"):
                        payload = req | {"pin": pin | {"guide": arm == "guide"}}
                        entry[arm] = evaluate(path/arm, payload)
                    rows.append(entry)
                    write(path/"result.json", entry)
            if sum(p.stat().st_size for p in out.rglob("*") if p.is_file()) > 1020*2**20:
                raise RuntimeError("disk limit")
        summary[seed] = compare([r for r in rows if r["request"]["seed"] == seed])
        print(seed, summary[seed], flush=True)
    if binary != digest(BIN):
        raise ValueError("section executable changed")
    write(out/"scores.json", dict(format="section-gauge-v1", manifest=bundle(), binary=binary, source=DETAIL,
                                  rows=rows, results=summary, advance=all(r["advance"] for r in summary.values()),
                                  seconds=time.monotonic()-start))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    study(args.root, args.out)
