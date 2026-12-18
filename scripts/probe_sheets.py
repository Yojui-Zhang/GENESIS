"""Directed open-sheet round trips. Full geometry is known, no image inference."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from functools import partial
import json
from pathlib import Path
import subprocess

import igl
import numpy as np
import trimesh

from form_quality import BIN
from genesis_lite.gre.data import digest
from genesis_lite.gre.layers.metrics import audit
from genesis_lite.gre.wear import CATEGORIES, records
from genesis_lite.io import atomic_bytes
from wear_samples import CACHE, DATA

EXE = BIN/"genesis-crossings"


def sample(a, b):
    pts, idx = trimesh.sample.sample_surface(a, 8192, seed=291)
    d, face, _ = igl.point_mesh_squared_distance(pts, np.asarray(b.vertices), np.asarray(b.faces))
    cos = (a.face_normals[idx]*b.face_normals[face]).sum(-1)
    return np.sqrt(d)*1000, cos


def probe(row, *, out, side):
    name = row["id"]
    path = DATA/(name+".npz")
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
    cmd = [EXE, "encode", folder/"triangles", folder/"output", "--side", str(side),
           "--directed", "--sheet", "--no-preview"]
    run = subprocess.run(cmd, text=True, capture_output=True, timeout=120)
    if run.returncode:
        if run.returncode != 1 or not run.stderr.strip():
            raise RuntimeError(run)
        return dict(result, rejected=run.stderr.strip())
    dest = folder/"output"
    log = json.loads((dest/"report.json").read_text())
    mesh = trimesh.load_mesh(dest/"mesh.obj", process=False)
    mesh.vertices = mesh.vertices*scale+center
    d1, c1 = sample(ref, mesh)
    d2, c2 = sample(mesh, ref)
    r, p = (d1 <= 5).mean(), (d2 <= 5).mean()
    result.update(audit(mesh), pieces=int(mesh.body_count), boundary_edges=log["boundary_edges"],
                  bytes=(dest/"crossings.bin").stat().st_size, payload=digest(dest/"crossings.bin"),
                  reversed=float((np.r_[c1,c2]<0).mean()), p95_mm=float(np.percentile(np.r_[d1,d2],95)),
                  f5=float(2*p*r/max(p+r,1.e-15)), area_ratio=float(mesh.area/ref.area))
    return result


def main():
    p = argparse.ArgumentParser()
    p.add_argument("out", type=Path)
    p.add_argument("--side", type=int, default=64, choices=(64, 96, 128))
    a = p.parse_args()
    _, rows = records(CACHE, "val")
    chosen = [r for c in CATEGORIES for r in [x for x in rows if x["category"] == c][:4]]
    a.out.mkdir(parents=True)
    binary = digest(EXE)
    with ProcessPoolExecutor(4) as pool:
        cases = list(pool.map(partial(probe, out=a.out, side=a.side), chosen))
    if digest(EXE) != binary:
        raise ValueError("binary changed")
    summary = dict(format="directed-sheet-val-v1", side=a.side, binary=binary, n=len(cases),
                   f5=float(np.mean([r["f5"] for r in cases])), rejected=sum("rejected" in r for r in cases),
                   clean=sum("rejected" not in r and not r["intersection_pairs"] and
                             not r["nonmanifold_vertices"] and r["pieces"] == r["reference_pieces"] for r in cases))
    print(summary)
    atomic_bytes(a.out/"scores.json", json.dumps(dict(summary, cases=cases), indent=2, allow_nan=False).encode())


if __name__ == "__main__":
    main()
