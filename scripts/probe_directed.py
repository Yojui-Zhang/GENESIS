"""Offline, paired representation ceiling on the P5 validation meshes."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from functools import partial
import json
from pathlib import Path
import subprocess

import numpy as np
import trimesh

from form_quality import BIN, DATA, source_mesh
from genesis_lite.gre.data import digest
from genesis_lite.gre.layers.forms import records
from genesis_lite.gre.layers.directed import DirectedEdges
from genesis_lite.gre.layers.grid import HI
from genesis_lite.gre.layers.metrics import Intersections, layers, mesh_metrics, off_axis, views
from genesis_lite.io import atomic_bytes
from summarize_layers import paired


def rescan(binary, folder, mesh):
    triangles = folder/"audit.f32"
    mesh.triangles.astype("<f4").tofile(triangles)
    subprocess.run([binary, "scan", triangles, folder/"audit", "--side", str(HI)],
                   check=True, timeout=120)
    return Intersections.read(folder/"audit/crossings.bin")


def probe(row, *, out, binary, fine, hashes):
    name = row["source"]["id"]
    ref = source_mesh(row)
    target = off_axis(ref)
    folder = out/name
    folder.mkdir()
    reference = rescan(binary, folder, ref)
    path = fine/(name+".npy")
    if digest(path) != hashes[name]:
        raise ValueError("field changed")
    field = np.load(path, allow_pickle=False)
    if field.shape != (64,)*3 or not np.isfinite(field).all():
        raise ValueError("invalid field")
    field.clip(-12/63, 12/63).astype("<f4").tofile(folder/"field")
    ref.triangles.astype("<f4").tofile(folder/"triangles")
    result = dict(id=name, source=row["hashes"]["mesh.npz"], reference_pieces=int(ref.body_count),
                  reference_euler=int(ref.euler_number), methods={})
    for key in ("sdf", "GXR1", "GXD1"):
        dest = folder/key
        cmd = ([BIN/"genesis-inspect", "field", folder/"field", dest, "64"] if key == "sdf" else
               [binary, "encode", folder/"triangles", dest, "--side", "64", "--no-preview"])
        if key == "GXD1":
            cmd.append("--directed")
        run = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        if run.returncode:
            if run.returncode != 1 or not run.stderr.strip():
                raise RuntimeError(run)
            result["methods"][key] = dict(valid=False, match=False, f05=0, f025=0, rejected=run.stderr.strip())
            continue
        mesh = trimesh.load_mesh(dest/"mesh.obj", process=False)
        stats = mesh_metrics(ref, mesh, check_geometry=True)
        stats.update(layers(reference, rescan(binary, dest, mesh)))
        stats.update(views(target, off_axis(mesh), float(ref.extents.max())))
        log = json.loads((dest/"report.json").read_text())
        payload = folder/"field" if key == "sdf" else dest/"crossings.bin"
        if key == "GXD1":
            labels = DirectedEdges.read(payload)
            if (len(labels.fraction) != log["events"] or
                    int((np.diff(labels.offsets)>1).sum()) != log["multi_crossing_edges"]):
                raise ValueError("native and training layer counts disagree")
        stats.update(bytes=payload.stat().st_size, payload=digest(payload), mesh=digest(dest/"mesh.obj"),
                     peak_kib=log["peak_kib"], multi_edges=log.get("multi_crossing_edges"))
        result["methods"][key] = stats
    return result


def main():
    p = argparse.ArgumentParser()
    p.add_argument("out", type=Path)
    p.add_argument("--binary", type=Path, default=BIN/"genesis-crossings")
    p.add_argument("--workers", type=int, choices=range(1, 9), default=4)
    args = p.parse_args()
    fine = Path("workspace/p2/fields64")
    index = json.loads((fine/"manifest.json").read_text())
    if index["data"] != digest(DATA/"manifest.json") or index["side"] != 64:
        p.error("incompatible field data")
    sources = [args.binary, BIN/"genesis-inspect", fine/"manifest.json", DATA/"manifest.json"]
    hashes = [digest(f) for f in sources]
    args.out.mkdir(parents=True)
    job = partial(probe, binary=args.binary, out=args.out, fine=fine,
                  hashes={r["id"]: r["sha256"] for r in index["records"]})
    with ProcessPoolExecutor(args.workers) as pool:
        cases = list(pool.map(job, records(DATA, "val")))
    if hashes != [digest(f) for f in sources]:
        raise ValueError("inputs changed")
    report = dict(format="directed-val-v1", side=64, hashes=dict(zip(map(str, sources), hashes)), cases=cases)
    atomic_bytes(args.out/"scores.json", json.dumps(report, allow_nan=False).encode())
    summary = dict(hashes=report["hashes"], source=digest(args.out/"scores.json"), n=len(cases))
    for key in ("sdf", "GXR1", "GXD1"):
        rows = [r["methods"][key] for r in cases]
        def values(method, metric):
            return np.array([[r["methods"][method].get(metric, np.nan)] for r in cases], float)
        summary[key] = dict(rejected={r["id"]:r["methods"][key]["rejected"] for r in cases
                                      if "rejected" in r["methods"][key]},
                            means={m:float(np.nanmean(values(key, m))) for m in
                                   ("valid", "match", "f025", "f05", "degrees", "silhouette", "bytes",
                                    "faces", "peak_kib", "intersection_pairs", "thin", "gap", "sub_thin", "sub_gap") if any(m in x for x in rows)})
        if key != "sdf":
            summary[key]["paired_sdf"] = {m:paired(values("sdf", m), values(key, m))
                                          for m in ("match", "f025", "f05", "degrees", "silhouette")}
    atomic_bytes(args.out/"summary.json", json.dumps(summary, indent=2, allow_nan=False).encode())


if __name__ == "__main__":
    main()
