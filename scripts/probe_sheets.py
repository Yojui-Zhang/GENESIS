"""Directed open-sheet round trips. Full geometry is known, no image inference."""
import argparse
import hashlib
from concurrent.futures import ProcessPoolExecutor
from functools import partial
import json
from pathlib import Path
import subprocess
from time import monotonic

import igl
import numpy as np
import trimesh

from form_quality import BIN
from genesis_lite.gre.data import digest
from genesis_lite.gre.layers.metrics import audit, open_boundary_metrics
from genesis_lite.gre.layers.face_links import read_topology, trace_links, write_boundary, write_links
from genesis_lite.gre.wear import CATEGORIES, records
from genesis_lite.io import atomic_bytes
from wear_samples import CACHE, DATA

EXE = BIN/"genesis-crossings"
SCAN_REJECTIONS = {"ambiguous coincident directed events", "unresolved directed layers",
                   "edge event budget exceeded", "ray event budget exceeded", "no surface intersections"}


def sample(a, b):
    pts, idx = trimesh.sample.sample_surface(a, 8192, seed=291)
    d, face, _ = igl.point_mesh_squared_distance(pts, np.asarray(b.vertices), np.asarray(b.faces))
    cos = (a.face_normals[idx]*b.face_normals[face]).sum(-1)
    return np.sqrt(d)*1000, cos


def score_links(payload: Path, payload_sha: str, pred: Path, truth: np.ndarray, fixed: bool) -> dict:
    """Compare GXL1 ranks after decoding. Count each undirected arc once."""
    top = read_topology(payload, pred, payload_sha=payload_sha, links_sha=digest(pred))
    ranks = np.fromfile(pred, np.uint8, offset=36)
    if fixed and not np.array_equal(ranks == 255, truth == 255):
        raise ValueError("changed open ends")
    starts = np.r_[0, np.flatnonzero(np.diff(top.face))+1]
    base = np.repeat(starts, np.diff(np.r_[starts, len(truth)]))
    pairs = np.flatnonzero((truth != 255) & (np.arange(len(truth)) < base+truth))
    a, b = top.hit[pairs], top.hit[base[pairs]+truth[pairs]]
    edge = np.repeat(np.arange(len(top.edges.edges)), np.diff(top.edges.offsets))
    normal = top.edges.normal.astype(float)
    returns = (edge[a] == edge[b]) & ((normal[a]*normal[b]).sum(1) < -.9)
    return dict(predicted=digest(pred), open_truth=int((truth == 255).sum()),
                open_pred=int((ranks == 255).sum()),
                open_correct=int(((truth == 255) & (ranks == 255)).sum()),
                wrong_pairs=int(np.sum(ranks[pairs] != truth[pairs])),
                  pairs=len(pairs), blocked_pairs=int(returns.sum()),
                  recovered=int(np.sum(returns & (ranks[pairs] == truth[pairs]))))


def probe(row, *, out, side, links, boundary, model, sha, fan, rims, rescan, rim_condition=None,
          data_dir=None, measure_boundary=False):
    name = row["id"]
    path = (data_dir or DATA)/(name+".npz")
    if digest(path) != row["source"]:
        raise ValueError("changed garment")
    with np.load(path, allow_pickle=False) as src:
        ref = trimesh.Trimesh(src["v"], src["f"], process=False)
    folder = out/name
    folder.mkdir()
    center = ref.bounds.mean(axis=0)
    scale = float(ref.extents.max()/.9/2)
    ((ref.triangles-center)/scale).astype("<f4").tofile(folder/"triangles")
    result = dict(id=name, source=row["source"], category=row["category"], reference=audit(ref),
                  reference_pieces=int(ref.body_count), scale=scale, center=center.tolist(), f5=0.)
    dest = folder/"output"
    scan = folder/"scan"
    start = monotonic()
    scan_run = subprocess.run([EXE, "scan", folder/"triangles", scan, "--side", str(side), "--directed"],
                              text=True, capture_output=True, timeout=120)
    result["scan_wall_ms"] = (monotonic()-start)*1000
    if scan_run.returncode:
        # Preserve pre-decode geometry refusals in the denominator. An execution
        # error or partial publication must still abort the experiment.
        reason = scan_run.stderr.strip()
        if scan_run.returncode != 1 or reason not in SCAN_REJECTIONS or scan.exists() or dest.exists():
            raise RuntimeError(scan_run)
        return dict(result, rejected=reason, stage="scan", payload=None, triangles=digest(folder/"triangles"))
    payload = scan/"crossings.bin"
    result.update(payload=digest(payload), bytes=payload.stat().st_size)
    cmd = [EXE, "decode", payload, dest, "--directed", "--sheet", "--no-preview"]
    if rescan:
        cmd = [EXE, "encode", folder/"triangles", dest, "--side", str(side),
               "--directed", "--sheet", "--no-preview", "--rescan"]
    if links:
        labels = folder/"links.bin"
        write_links((ref.vertices-center)/scale, ref.faces, payload, labels)
        result.update(links=digest(labels), link_bytes=labels.stat().st_size)
        result["bytes"] += result["link_bytes"]
        cmd.extend(["--links", labels])
    elif boundary:
        mask = folder/"boundary.bin"
        try:
            truth = write_boundary((ref.vertices-center)/scale, ref.faces, payload, mask)
        except ValueError as error:
            return dict(result, rejected=f"boundary extraction failed {error}")
        result.update(boundary=digest(mask), boundary_bytes=mask.stat().st_size)
        result["bytes"] += mask.stat().st_size
        cmd.extend(["--boundary", mask, "--boundary-sha", result["boundary"]])
    if not links and not boundary:
        cmd.append("--trace-links")
    if rims:
        cmd.append("--rim-tips")
    if fan:
        cmd.append("--fan-guard")
    if model:
        cmd.extend(["--link-model", model, "--link-sha", sha])
    if rim_condition:
        cmd.extend(rim_condition(payload, folder, ref, center, scale))
    start = monotonic()
    run = subprocess.run(cmd, text=True, capture_output=True, timeout=120)
    result["decode_wall_ms"] = (monotonic()-start)*1000
    if run.returncode:
        if run.returncode != 1 or not run.stderr.strip():
            raise RuntimeError(run)
        return dict(result, rejected=run.stderr.strip())
    log = json.loads((dest/"report.json").read_text())
    result.update(ms=log["ms"], peak_kib=log["peak_kib"])
    for key in ("rim_spec_sha256", "rim_model_sha256", "rim_eligible", "rim_added", "rim_denied"):
        if key in log:
            result[key] = log[key]
    if (log.get("link_model_sha256") != sha or log["explicit_links"] != links
            or log["explicit_boundary"] != boundary):
        raise ValueError("wrong decoder")
    if rescan:
        payload = dest/"crossings.bin"
        coarse = dest/"coarse.bin" if log["rescan"] == "selected" else payload
        if digest(coarse) != result["payload"]:
            raise ValueError("changed coarse input")
        result.update(rescan=log["rescan"], coarse_payload=result["payload"],
                      coarse_bytes=result["bytes"], side=log["side"],
                      payload=digest(payload), bytes=payload.stat().st_size,
                      rescan_reason=log.get("rescan_reason"))
    if rims:
        result.update(rim_completed=log["rim_completed"], rim_unresolved=log["rim_unresolved"])
    if "fold_proposed" in log:
        result.update(fold_proposed=log["fold_proposed"], fold_unsupported=log["fold_unsupported"])
    if fan:
        result.update({key: log[key] for key in ("fan_added", "fan_removed", "fan_unresolved", "fan_rollback")})
    if boundary:
        if log["boundary_sha256"] != result["boundary"]:
            raise ValueError("wrong boundary")
    if not links:
        if not boundary:
            # Reference connectivity is computed only after inference has exited.
            from genesis_lite.gre.layers.directed import DirectedEdges
            truth = trace_links((ref.vertices-center)/scale, ref.faces, DirectedEdges.read(payload))
        result.update(score_links(payload, result["payload"], dest/"predicted.gxl", truth, boundary))
    mesh = trimesh.load_mesh(dest/"mesh.obj", process=False)
    mesh.vertices = mesh.vertices*scale+center
    d1, c1 = sample(ref, mesh)
    d2, c2 = sample(mesh, ref)
    r, p = (d1 <= 5).mean(), (d2 <= 5).mean()
    if measure_boundary:
        result.update(open_boundary_metrics(ref, mesh, d1, d2))
    result.update(audit(mesh), pieces=int(mesh.body_count), boundary_edges=log["boundary_edges"],
                  unused_hits=log["unused_hits"], unpaired=log["unpaired_face_hits"],
                  reversed=float((np.r_[c1,c2]<0).mean()), p95_mm=float(np.percentile(np.r_[d1,d2],95)),
                  f5=float(2*p*r/max(p+r,1.e-15)), area_ratio=float(mesh.area/ref.area))
    return result


def scores(rows):
    if not rows:
        return dict(n=0)
    valid = [r for r in rows if "rejected" not in r and not r["intersection_pairs"]
             and not r["nonmanifold_vertices"] and r["pieces"] == r["reference_pieces"]]
    return dict(n=len(rows), clean=len(valid), rejected=sum("rejected" in r for r in rows),
                f5=sum(r["f5"] for r in rows)/len(rows),
                legal_f5=sum(r["f5"] for r in valid)/len(rows))


def clearance_flags(*_):
    return ["--rim-clearance"]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("out", type=Path)
    p.add_argument("--side", type=int, default=64, choices=(64, 96, 128))
    p.add_argument("--offset", type=int, default=0, help="Skip this many validation assets per class")
    confirmation = p.add_mutually_exclusive_group()
    confirmation.add_argument("--support-confirm", action="store_true", help="Frozen B07 fixed-input cohort")
    confirmation.add_argument("--fold-confirm", action="store_true", help="Frozen B06 fixed-input cohort")
    confirmation.add_argument("--rescan-confirm", action="store_true", help="Frozen B05 rescan cohort")
    confirmation.add_argument("--confirm", action="store_true", help="Frozen WP-C B04 cohort")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--link-model", type=Path)
    p.add_argument("--boundary", action="store_true", help="Use only source open ends")
    mode.add_argument("--links", action="store_true", help="Use source slice connectivity for an oracle trial")
    p.add_argument("--fan-guard", action="store_true")
    p.add_argument("--rim-clearance", action="store_true")
    p.add_argument("--rim-tips", action="store_true")
    p.add_argument("--rescan", action="store_true", help="Retry two-hit fragments from raw geometry")
    a = p.parse_args()
    if a.rim_clearance and (not a.rim_tips or a.rescan):
        p.error("clearance requires fixed inputs and rim tips")
    if a.rescan and not a.rim_tips:
        p.error("rescan requires rim tips")
    if a.rim_tips and not a.fan_guard:
        p.error("rim tips require fan guard")
    if a.fan_guard and (a.boundary or not a.link_model):
        p.error("fan guard requires structured energy without source boundary")
    if a.boundary and a.links:
        p.error("boundary and explicit links are mutually exclusive")
    _, rows = records(CACHE, "val")
    if (a.fold_confirm or a.support_confirm) and a.rescan:
        p.error("fixed-input cohort forbids rescan")
    if a.confirm or a.rescan_confirm or a.fold_confirm or a.support_confirm:
        if a.offset or a.side != 64 or a.boundary or a.links:
            p.error("confirmation requires 64 samples per axis and no source labels")
        a.offset = 12
    counts = (6, 6, 6, 1, 1) if a.confirm else (4,)*5
    if a.rescan_confirm or a.fold_confirm or a.support_confirm:
        a.offset = 30 if a.support_confirm else 24 if a.fold_confirm else 18
        counts = (6, 6, 6, 0, 0)
    chosen = [r for c, n in zip(CATEGORIES, counts, strict=True)
              for r in [x for x in rows if x["category"] == c][a.offset:a.offset+n]]
    if a.offset < 0 or len(chosen) != sum(counts):
        p.error("incomplete validation group")
    cohort = hashlib.sha256(json.dumps([(r["id"], r["source"]) for r in chosen],
                                       separators=(",", ":")).encode()).hexdigest()
    if a.confirm and cohort != "3f85804c0a78f2a99f128a25487cb71e0b3d35ed399ba1fea909973d3fcb63cd":
        p.error("changed confirmation cohort")
    if a.rescan_confirm and cohort != "714d97d3bd1a1d232c1e22aa60f1d8c57370b3108a540d5ed9239716a25445a6":
        p.error("changed rescan cohort")
    if a.fold_confirm and cohort != "d40d77750530891eb72c78df6b2b2c3961acc2190da7991ff13eef9fa40c6413":
        p.error("changed fold cohort")
    if a.support_confirm and cohort != "40704d203d8c596d6692cdef4b8ca8829bc8387fbb40779bde8087d7602831d4":
        p.error("changed support cohort")
    sha = None
    if a.link_model:
        report = json.loads(a.link_model.with_name("report.json").read_text())
        sha = report["native"]
        if report["format"] == "GLE3" and not a.fan_guard:
            p.error("GLE3 needs --fan-guard")
        if a.fan_guard and report["format"] not in ("GLE2", "GLE3"):
            p.error("fan guard requires structured energy")
        if report["format"] not in ("GLE1", "GLE2", "GLE3") or digest(a.link_model) != sha:
            p.error("invalid link model export")
    a.out.mkdir(parents=True)
    binary = digest(EXE)
    with ProcessPoolExecutor(4) as pool:
        cases = list(pool.map(partial(probe, out=a.out, side=a.side, links=a.links, boundary=a.boundary,
                                      model=a.link_model, sha=sha, fan=a.fan_guard, rims=a.rim_tips, rescan=a.rescan,
                                      rim_condition=clearance_flags if a.rim_clearance else None), chosen))
    if digest(EXE) != binary:
        raise ValueError("binary changed")
    if a.link_model and digest(a.link_model) != sha:
        raise ValueError("model changed")
    summary = dict(format="directed-sheet-val-v2", offset=a.offset, cohort=cohort, side=a.side, links=a.links, boundary=a.boundary,
                   binary=binary, model=sha, fan_guard=a.fan_guard, rim_tips=a.rim_tips, rescan=a.rescan, **scores(cases),
                   source_clear=scores([r for r in cases if not r["reference"]["intersection_pairs"]]))
    summary["rim_clearance"] = a.rim_clearance
    print(summary)
    atomic_bytes(a.out/"scores.json", json.dumps(dict(summary, cases=cases), indent=2, allow_nan=False).encode())


if __name__ == "__main__":
    main()
