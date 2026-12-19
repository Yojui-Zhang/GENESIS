"""B10/B11. Compare open surface reconstructions with identical learned face links."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from functools import partial
import hashlib
import json
from pathlib import Path
import statistics
import subprocess
import time

import numpy as np
from scipy.spatial import cKDTree

from compare_sheet_fans import clean
from compare_sheet_models import compare
from genesis_lite.gre.data import digest
from genesis_lite.gre.layers.face_links import SHIFT, read_topology
from genesis_lite.gre.wear import CATEGORIES, records
from genesis_lite.io import atomic_bytes
from probe_sheets import CACHE, EXE, probe, scores

GROUPS = {
    "dev": ("val", slice(42), 152, "c89b1e4d8220d2c2c5eff74a49b1c0e3085038d6573d93b81d6d3e036c264f72"),
    "confirm": ("val", slice(42, None), 21, "8375e474a563d6529c483babf40de5f18708f2661e9f8b86d717be61062cbc86"),
    "stress": ("train", slice(100, 140), 200, "56ac29659d54c12df56d3c89e2ab9199187e4f3c2e932382ee2d9c1deded519a"),
}
VALIDATION = Path("workspace/p3/drapes-b01-val")
VALIDATION_SHA = "6dd113560dd41a9e91a3a1bb584cddb1b92ec299cfeabf3db3c5b57677410ed8"


def cohort(group, training):
    if group == "batch01":
        index = VALIDATION/"index.json"
        if digest(index) != VALIDATION_SHA:
            raise ValueError("changed validation index")
        rows = json.loads(index.read_text())["cases"]
        if (len(rows) != 173 or any(r["split"] != "val" for r in rows)
                or {r["id"] for r in rows}.intersection(r["id"] for r in training)
                or {r["sha256"] for r in rows}.intersection(r["source"] for r in training)):
            raise ValueError("invalid batch split")
        return [dict(r, source=r["sha256"]) for r in rows], VALIDATION_SHA
    split, subset, size, sha = GROUPS[group]
    _, rows = records(CACHE, split)
    chosen = [r for c in CATEGORIES for r in [x for x in rows if x["category"] == c][subset]]
    ids = [(r["id"], r["source"]) for r in chosen]
    if (len(ids) != size or hashlib.sha256(json.dumps(ids, separators=(",", ":")).encode()).hexdigest() != sha
            or {r["id"] for r in training}.intersection(x for x, _ in ids)
            or {r["source"] for r in training}.intersection(y for _, y in ids)):
        raise ValueError("changed or overlapping B10 cohort")
    return chosen, sha


def measured_positions(top):
    """Replay native order-preserving sub-grid clamping before matching each used hit."""
    data = top.edges
    fraction = data.fraction.astype(float)
    eps = max(.0003, data.side*2e-6)
    freq = np.diff(data.offsets)
    for i in np.flatnonzero(freq > 1):
        start, end = data.offsets[i:i+2]
        previous = 0.
        for k in range(start, end):
            previous = fraction[k] = min(max(fraction[k], previous+eps), 1-(end-k)*eps)
    hits = np.repeat(data.edges, freq, axis=0)
    xyz = hits[:, :3].astype(float)
    xyz[np.arange(len(hits)), hits[:, 3]] += fraction.clip(eps, 1-eps)
    used = np.unique(top.hit[top.mate >= 0])
    return (xyz[used]+SHIFT)*2/(data.side-1)-1


def positions(folder, points):
    count = json.loads((folder/"report.json").read_text())["vertices"]
    vertices = np.loadtxt(folder/"mesh.obj", usecols=(1, 2, 3), max_rows=count)
    dist, index = cKDTree(vertices).query(points)
    if len(np.unique(index)) != len(points) or np.any(dist > 1e-10):
        raise ValueError("missing or displaced hit")
    return vertices[index]


def check_replay(folder, case, reference, flag):
    dest = folder/"output"
    payload, labels = folder/"scan/crossings.bin", dest/"predicted.gxl"
    top = read_topology(payload, labels, payload_sha=case["payload"], links_sha=case["predicted"])
    xyz = measured_positions(top)
    if (len(xyz)+case["unused_hits"] != len(top.edges.fraction)
            or not np.array_equal(positions(dest, xyz), positions(reference, xyz))):
        raise ValueError("changed measured hits")
    replay = folder/"replay"
    subprocess.run([EXE, "decode", payload, replay, "--directed", "--sheet", "--no-preview",
                    "--links", labels, "--rim-tips", flag], check=True, timeout=120)
    if digest(replay/"mesh.obj") != case["mesh"]:
        raise ValueError("different geometry in GXL1 replay")
    return len(xyz)


def paired(row, *, out, model, sha, contour, data_dir):
    run = partial(probe, row, side=64, links=False, boundary=False, model=model, sha=sha,
                  fan=True, rims=True, rescan=False, data_dir=data_dir, measure_boundary=contour)
    flag = "--rim-contour" if contour else "--rim-clearance"
    before = run(out=out/"base", rim_condition=(lambda *_: ["--rim-clearance"]) if contour else None)
    after = run(out=out/"tips", rim_condition=lambda *_: [flag])
    if any(before.get(k) != after.get(k) for k in ("payload", "triangles", "stage", "rejected")):
        raise ValueError("changed observation or rejection")
    name = row["id"]
    folder = out/"tips"/name
    if "rejected" in before:
        if any((out/trial/name/"output").exists() for trial in ("base", "tips")):
            raise ValueError("rejected asset was published")
        return before, after
    if any(before[k] != after[k] for k in ("predicted", "pieces", "unused_hits", "unpaired")):
        raise ValueError("clearance changed topology")
    previous = out/"base"/name/"output"
    before["mesh"] = digest(previous/"mesh.obj")
    after["mesh"] = digest(folder/"output/mesh.obj")
    log = json.loads((folder/"output/report.json").read_text())
    key = "rim_contour" if contour else "rim_clearance"
    state = after[key[4:]] = log[key]
    if contour:
        if any(before[k] != after[k] for k in ("boundaries", "irregular", "rim_unresolved")):
            raise ValueError("changed boundary topology")
        if (state == "unresolved") != bool(before["rim_unresolved"]):
            raise ValueError("incorrect contour trigger")
        if state == "selected":
            after.update(contour_tips=log["rim_contour_tips"], contour_edges=log["rim_contour_edges"])
    elif (log["rim_clearance_before"] != before["rim_unresolved"] or
          (state == "not_needed") != (before["rim_unresolved"] == 0)):
        raise ValueError("incorrect clearance trigger")
    if state == "selected":
        if not contour and after["rim_unresolved"] >= before["rim_unresolved"]:
            raise ValueError("no reduction in unresolved rims")
        after["replayed_hits"] = check_replay(folder, after, previous, flag)
    elif state not in ("not_needed", "fallback", "unresolved") or before["mesh"] != after["mesh"]:
        raise ValueError("changed fallback")
    if state == "fallback":
        after["reason"] = log[key+"_reason"]
    return before, after


def summary(cases):
    ok = [r for r in cases if "rejected" not in r]
    detail = {}
    if ok and "boundary_f5" in ok[0]:
        measured = [r["boundary_f5"] for r in ok if r["boundary_f5"] is not None]
        detail = dict(boundary_n=len(measured), boundary_f5=statistics.mean(measured) if measured else None,
                      empty_reference=sum(not r["reference_boundaries"] for r in ok),
                      empty_predicted=sum(not r["boundaries"] for r in ok),
                      area_error=statistics.mean(abs(r["area_ratio"]-1) for r in ok),
                      **{k: statistics.mean(r[k] for r in ok) for k in ("precision5", "recall5", "f1")})
    return dict(**scores(cases), nonmanifold=sum(r["nonmanifold_vertices"] for r in ok),
                fragments=sum(r["pieces"] != r["reference_pieces"] for r in ok),
                unused=sum(r["unused_hits"] for r in ok), intersections=sum(r["intersection_pairs"] for r in ok),
                peak_kib=max((r["peak_kib"] for r in ok), default=None),
                ms=statistics.median(r["ms"] for r in ok) if ok else None,
                mean_p95_mm=statistics.mean(r["p95_mm"] for r in ok) if ok else None,
                reversed=statistics.mean(r["reversed"] for r in ok) if ok else None, **detail)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("out", type=Path)
    p.add_argument("model", type=Path)
    p.add_argument("manifest", type=Path)
    p.add_argument("--group", required=True, choices=(*GROUPS, "batch01"))
    p.add_argument("--contour", action="store_true", help="B11, baseline already includes B10 clearance")
    p.add_argument("--seed", required=True, type=int, choices=(17, 29, 43))
    args = p.parse_args()
    if args.contour and args.group not in ("dev", "batch01"):
        p.error("B11 requires the preregistered development or batch01 cohort")
    weights = json.loads(args.model.with_name("report.json").read_text())
    training = json.loads(args.manifest.read_text())
    if (weights["format"] != "GLE2" or weights["seed"] != args.seed or digest(args.model) != weights["native"]
            or digest(args.manifest) != weights["manifest"] or training["format"] != "sheet-links-v1"
            or training["split"] != "train" or len(training["cases"]) != 100):
        p.error("incorrect model or training manifest")
    rows, cohort_sha = cohort(args.group, training["cases"])
    binary = digest(EXE)
    args.out.mkdir(parents=True)
    for name in ("base", "tips"):
        (args.out/name).mkdir()
    start = time.monotonic()
    with ProcessPoolExecutor(4) as pool:
        run = partial(paired, out=args.out, model=args.model, sha=weights["native"], contour=args.contour,
                      data_dir=VALIDATION if args.group == "batch01" else None)
        pairs = list(pool.map(run, rows))
    if digest(EXE) != binary or digest(args.model) != weights["native"] or digest(args.manifest) != weights["manifest"]:
        raise ValueError("binary, model or training set changed")
    results = []
    for i, name in enumerate(("base", "tips")):
        cases = [pair[i] for pair in pairs]
        clear = [r for r in cases if not r["reference"]["intersection_pairs"]]
        doc = dict(format="directed-sheet-val-v2", cohort=cohort_sha, group=args.group, seed=args.seed, trial=name,
                   offset=(GROUPS[args.group][1].start or 0) if args.group in GROUPS else 0,
                   side=64, model=weights["native"], binary=binary,
                   manifest=weights["manifest"], links=False, boundary=False, fan_guard=True, rim_tips=True,
                   rescan=False, rim_clearance=args.contour or bool(i), rim_contour=args.contour and bool(i),
                   **summary(cases), source_clear=summary(clear), cases=cases)
        atomic_bytes(args.out/name/"scores.json", json.dumps(doc, indent=2, allow_nan=False).encode())
        results.append(doc)
    stats = compare(*results)
    key = "contour" if args.contour else "clearance"
    stats.update(seconds=time.monotonic()-start, decisions=Counter(b.get(key, "rejected") for a, b in pairs),
                 gains_by_id=[b["id"] for a, b in pairs if clean(b) and not clean(a)],
                 losses_by_id=[b["id"] for a, b in pairs if clean(a) and not clean(b)],
                 replayed_hits=sum(b.get("replayed_hits", 0) for a, b in pairs),
                 new_intersections=sum(b["intersection_pairs"] > a["intersection_pairs"]
                                       for a, b in pairs if "rejected" not in a))
    if args.contour:
        a, b = (r["source_clear"] for r in results)
        stats["clear_delta"] = {k: b[k]-a[k] for k in ("f5", "boundary_f5", "precision5", "recall5", "f1")}
        stats["new_nonmanifold"] = sum(y["nonmanifold_vertices"] > x["nonmanifold_vertices"]
                                       for x, y in pairs if "rejected" not in x)
        delta = stats["clear_delta"]
        stats["passes"] = (not (b["rejected"] or stats["new_intersections"] or stats["new_nonmanifold"]
                                 or stats["losses"]) and b["f5"] >= .98 and delta["f5"] >= .0015
                           and delta["boundary_f5"] >= .02 and delta["precision5"] >= -.001)
    atomic_bytes(args.out/"comparison.json", json.dumps(stats, indent=2, allow_nan=False).encode())
    print(args.group, args.seed, stats["gains"], stats["losses"], stats["new_intersections"],
          stats["decisions"], stats["replayed_hits"], flush=True)


if __name__ == "__main__":
    main()
