"""E3b. A fixed local neural budget on frozen E2l and E2m cases."""
import argparse
from collections import Counter
import json
from pathlib import Path
from statistics import mean
import time

import numpy as np
import trimesh

from check_sections import BIN, bundle, cases, run
from genesis_lite.io import digest
from study_sections import SEEDS, section_radii, write

CONTROL = "3a95fa0988b144ea96d6f8f8b858e0c8cdfef30bfa6bd09b5aafabb1aa2fd0a7"
POLICIES = ("coarse", "uniform", "adaptive")


def measure(folder, request, ref, field):
    result = run(folder, request)
    if result["field_sha256"] != field or result["peak_kib"] > 256*1024:
        raise ValueError("changed coarse field or memory exceeded")
    row = {k: result[k] for k in ("status", "peak_kib", "elapsed_ms", "detail_queries")}
    row.update(report=digest(folder/"candidate/report.json"), hit=False, score=0.)
    if result["status"] != "PASS":
        row["reason"] = result["reason"]
        return row
    fine = request["detail"] != "coarse"
    if (result["coarse_queries"] != 576 or result["detail_queries"] != 576*fine
            or result["samples_per_axis"] != (70 if fine else 24) or result["faces"] > 100000
            or result.get("blocks", 0) > 7000):
        raise ValueError("detail budget mismatch")
    mesh = trimesh.load_mesh(folder/"candidate/mesh.obj", process=False)
    rays = section_radii(mesh, request["center"], 64)
    x, y, z = result["span"]
    h = request["height"]
    aspect = z/max(x, y) >= 1.5 if h == "tall" else z/max(x, y) <= .5 if h == "flat" else abs(z-h) <= .5
    row.update(mesh=result["mesh_sha256"], faces=result["faces"], blocks=result.get("blocks", 0),
               aspect=aspect, topology=bool(mesh.is_volume and mesh.body_count == 1 and mesh.euler_number == 0))
    if rays is None:
        row["reason"] = "unpaired section hits"
        return row
    axes = np.asarray(request["axes"])
    theta = np.arange(64)*2*np.pi/64
    expected = 1/np.hypot(np.cos(theta)/axes[0], np.sin(theta)/axes[1])
    error = np.abs(rays[:, 0]-expected)
    diameter = rays[[0, 16], 0]+rays[[32, 48], 0]
    hit = bool(aspect and row["topology"] and ref["clear"] and not ref["wall_missing"] and not ref["spill"])
    row.update(hit=hit, radial=float(error.mean()), diameter=float(np.abs(diameter-2*axes).mean()),
               thickness=float(np.diff(rays, axis=1).min()),
               score=float(np.maximum(0, 1-error).mean()) if hit else 0.)
    return row


def compare(rows):
    common = [r for r in rows if all(r[k]["hit"] for k in POLICIES)]
    result = dict(n=len(rows), common=len(common))
    for k in POLICIES:
        valid = [r[k] for r in rows if r[k]["status"] == "PASS"]
        result[k] = dict(hits=sum(r[k]["hit"] for r in rows), score=mean(r[k]["score"] for r in rows),
                         counts=dict(Counter(r[k]["status"] for r in rows)),
                         queries=sum(r[k]["detail_queries"] for r in rows),
                         peak_kib=max(r[k]["peak_kib"] for r in rows),
                         ms=mean(r[k]["elapsed_ms"] for r in rows),
                         faces=mean(r["faces"] for r in valid) if valid else None,
                         thickness=min((r[k]["thickness"] for r in common), default=None),
                         **{m: mean(r[k][m] for r in common) if common else None for m in ("radial", "diameter")})
    result["lost"] = [r["id"] for r in rows if not r["adaptive"]["hit"] and
                      (r["uniform"]["hit"] or r["coarse"]["hit"])]
    result["unsafe"] = [r["id"] for r in rows if r["adaptive"]["status"] != "PASS" and
                        any(r[k]["status"] == "PASS" for k in ("coarse", "uniform"))]
    result["regressions"] = [r["id"] for r in common if r["adaptive"]["radial"] > r["uniform"]["radial"]]
    a, u = result["adaptive"], result["uniform"]
    result["advance"] = (bool(common) and not result["lost"] and not result["unsafe"]
                         and a["score"] > u["score"] and a["radial"] < u["radial"]
                         and a["queries"] == u["queries"])
    return result


def study(root, out):
    control = root/"e2n/scores.json"
    if digest(control) != CONTROL:
        raise ValueError("E2n changed")
    before = json.loads(control.read_bytes())
    binary = digest(BIN)
    out.mkdir()
    start = time.monotonic()
    rows = []
    for (req, _, ref), baseline in zip(cases(root), before["rows"], strict=True):
        if req != baseline["request"]:
            raise ValueError("request order changed")
        if req["profile"] != "scaled":
            continue
        name = baseline["id"]
        path = out/name
        path.mkdir()
        entry = dict(id=name, request=req)
        for policy in POLICIES:
            entry[policy] = measure(path/policy, req | dict(detail=policy), ref, baseline["field"])
        if (entry["coarse"]["status"] != baseline["status"]
                or entry["coarse"].get("mesh") != baseline["mesh"]):
            raise ValueError("changed E2n replay")
        if (entry["uniform"]["hit"] and entry["adaptive"]["hit"]
                and entry["uniform"]["blocks"] != entry["adaptive"]["blocks"]):
            raise ValueError("unpaired blocks")
        rows.append(entry)
        write(path/"result.json", entry)
        if len(rows) % 15 == 0:
            print(len(rows), round(time.monotonic()-start, 2), flush=True)
            if sum(p.stat().st_size for p in out.rglob("*") if p.is_file()) > 2000*2**20:
                raise RuntimeError("disk cap")
    if digest(BIN) != binary or len(rows) != 153:
        raise ValueError("binary changed or incomplete cohort")
    summary = {s: compare([r for r in rows if r["request"]["seed"] == s]) for s in SEEDS}
    write(out/"scores.json", dict(format="section-detail-v1", baseline=CONTROL, manifest=bundle(), binary=binary,
                                  rows=rows, results=summary, seconds=time.monotonic()-start,
                                  advance=all(r["advance"] for r in summary.values())))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    study(args.root, args.out)
