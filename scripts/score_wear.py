"""Per-design scoring of actual native meshes. The executable sees PNGs and its requested collider only."""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from functools import partial
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import igl
from igl.copyleft.cgal import intersect_other
import numpy as np
from PIL import Image
import trimesh

from genesis_lite.gre.data import digest
from genesis_lite.gre.wear import CATEGORIES, read_plane, records
from genesis_lite.io import atomic_bytes
from wear_samples import CACHE, DATA

BIN = Path("build/runtime/bin/genesis-drape")
BODY = Path("workspace/p3/body-fit2")
# All variants see the same framing. Unfitted outputs are also diagnosed against the body.
VARIANTS = {
    "hull": ["--hull"], "front": [], "three": [], "flat": [],
    "hull_fit": ["--hull", "--fit", "--gap-mm", "2", "--push-mm", "2", "--smooth", "6", "--iso", ".6"],
    "fit": ["--fit"], "fit0": ["--fit", "--push-mm", "0", "--gap-mm", "3", "--smooth", "8"],
    "fit8": ["--fit", "--push-mm", "8", "--gap-mm", "3", "--smooth", "8"],
    "thin": ["--fit", "--push-mm", "4", "--gap-mm", "3", "--smooth", "8", "--iso", ".63"],
    "thick": ["--fit", "--push-mm", "16", "--gap-mm", "4", "--smooth", "2"],
    "front_fit": ["--fit"], "flat_fit": ["--fit"]
}
for _n in (0, 1, 2, 4, 8):
    VARIANTS[f"ridge{_n}"] = ["--fit", "--gap-mm", "2", "--push-mm", "2", "--smooth", "6",
                              "--iso", ".6", "--refine", str(_n)]
    for _condition in ("front", "flat"):
        VARIANTS[f"{_condition}_ridge{_n}"] = VARIANTS[f"ridge{_n}"]
    if _n:
        for _prefix in ("", "front_", "flat_"):
            VARIANTS[f"{_prefix}local{_n}"] = [*VARIANTS[f"ridge{_n}"], "--local"]
            for _r in (20, 40, 65):
                VARIANTS[f"{_prefix}fair{_n}_{_r}"] = [*VARIANTS[f"ridge{_n}"], "--local", "--regularize", str(_r/100)]


def write_case(dest, x):
    # Serialize the rendered foreground and validity bit, never hidden depth.
    h = x.shape[1]
    value = x.transpose(1, 0, 2).reshape(h, -1)
    rgba = np.stack([value, value, value, (value > 0).astype(np.uint8)*255], -1)
    Image.fromarray(rgba).save(dest)


def records_for(a):
    n, rows = records(a.data, a.split)
    if a.per_class:
        items = []
        for c in CATEGORIES:
            items += [r for r in rows if r["category"] == c][:a.per_class]
        rows = items
    return n, rows


def distances(a, b, samples):
    pts, idx = trimesh.sample.sample_surface(a, samples, seed=291)
    d, face, _ = igl.point_mesh_squared_distance(pts, np.asarray(b.vertices), np.asarray(b.faces))
    cosine = np.abs((a.face_normals[idx]*b.face_normals[face]).sum(-1))
    return 1000*np.sqrt(d), np.degrees(np.arccos(cosine.clip(0, 1)))


def measure(source, mesh, samples):
    d1, n1 = distances(source, mesh, samples)
    d2, n2 = distances(mesh, source, samples)
    out = dict(mean_mm=float((d1.mean()+d2.mean())*.5),
               p95_mm=float(np.percentile(np.concatenate([d1, d2]), 95)),
               normal_deg=float((n1.mean()+n2.mean())*.5),
               area_ratio=float(mesh.area/(2*source.area)), body_count=int(mesh.body_count),
               euler=int(mesh.euler_number), volume=bool(mesh.is_volume))
    for x in (5, 10, 20):
        r, p = (d1 <= x).mean(), (d2 <= x).mean()
        out[f"f{x}"] = float(2*r*p/max(r+p, 1.e-15))
    return out


def score(row, *, a, n):
    name = row["id"]
    path = a.original/(name+".npz")
    if digest(path) != row["source"]:
        raise ValueError("reference mesh changed")
    with np.load(path, allow_pickle=False) as src:
        ground = trimesh.Trimesh(src["v"], src["f"], process=False)
    img = read_plane(a.data/(name+".img"), row["hashes"]["img"], (3, n, n))
    meta = dict(id=name, category=row["category"], cropped_vertices=row["cropped_vertices"],
                source=row["source"], observations=row["hashes"]["img"])
    cache = a.out/"observations"/(name+".json")
    if not cache.resolve().is_relative_to((a.out/"observations").resolve()):
        raise ValueError("unsafe design ID")
    if a.resume and cache.exists():
        entry = json.loads(cache.read_text())
        if (entry["protocol"] != a.frozen or any(entry["row"][k] != v for k, v in meta.items()) or
                list(entry["row"]["methods"]) != a.variant):
            raise ValueError("attempted to mix evaluation protocols")
        return entry["row"]
    cases = {}
    if a.original_contacts:
        with np.load(a.original/"body.npz", allow_pickle=False) as src:
            original = (src["v"], src["f"])
    with TemporaryDirectory(dir=a.out) as directory:
        root = Path(directory)
        write_case(root/"views.png", img)
        write_case(root/"front.png", img[:1])
        write_case(root/"flat.png", (img>12).astype(np.uint8)*204)
        for key in a.variant:
            result = root/key
            if key.startswith("front"):
                images = ["--front", root/"front.png"]
            else:
                images = ["--sheet", root/("flat.png" if key.startswith("flat") else "views.png")]
            cmd = [a.binary, a.model, result, "--no-preview", "--collider", a.collider,
                   "--threads", "1", *images, *VARIANTS[key]]
            p = subprocess.run(cmd, capture_output=True, text=True)
            if p.returncode:
                if p.returncode != 1 or not any(s in p.stderr for s in ("triangle", "manifold", "surface",
                        "volume", "face threshold", "empty mesh", "empty front", "mask", "boundary")):
                    raise RuntimeError(f"{name}/{key}/{p.returncode}: {p.stderr[:256]}")
                cases[key] = dict(status="REJECTED", reason=p.stderr.strip(), f5=0., f10=0., f20=0.)
                continue
            log = json.loads((result/"report.json").read_text())
            mesh = trimesh.load(result/"mesh.obj", process=False)
            audit = log["collision"]
            pair = audit["pairs"][0] if audit["pairs"] else {}
            info = dict(status=audit["status"], correct=(log["inferred"] or {}).get("kind") == row["category"],
                        body_penetration=bool(audit["penetrating_pairs"]), self_intersection=bool(audit["self_intersecting_links"]),
                        depth_lower_mm=pair.get("witness", {}).get("sample_depth_mm", 0.),
                        ms=log["ms"], network_ms=log["network_ms"], peak_kib=log["peak_kib"],
                        faces=log["faces"], mesh=digest(result/"mesh.obj"),
                        accepted=sum(r["accepted"] for r in log.get("refinement", {}).get("history", [])),
                        **measure(ground, mesh, a.samples))
            if a.original_contacts:
                hits = intersect_other(*original, np.asarray(mesh.vertices), np.asarray(mesh.faces), detect_only=True)
                info["original_surface_pairs"] = len(hits[0])
            if key.startswith("hull"):
                del info["correct"]
            cases[key] = info
            if a.keep:
                result.rename(a.out/(name+"-"+key))
        if a.keep:
            (root/"views.png").rename(a.out/(name+".png"))
    item = dict(**meta, methods=cases)
    atomic_bytes(cache, json.dumps(dict(protocol=a.frozen, row=item), allow_nan=False).encode())
    return item


def summarize(rows, keys):
    summary = {}
    for key in keys:
        scores = [r["methods"][key] for r in rows]
        group = dict(n=len(rows))
        for status in ("PASS", "FAIL", "UNVERIFIED", "REJECTED"):
            group[status] = sum(r["status"] == status for r in scores)
        for name in ("body_penetration", "self_intersection", "correct", "original_surface_pairs"):
            count = [r[name] for r in scores if name in r]
            if count:
                group[name] = sum(bool(v) for v in count)
        for name in ("mean_mm", "p95_mm", "normal_deg", "area_ratio", "f5", "f10", "f20", "ms",
                     "network_ms", "depth_lower_mm", "faces", "body_count", "peak_kib", "accepted"):
            values = [r[name] for r in scores if name in r]
            if values:
                group[name] = float(np.mean(values))
        group["single_component"] = sum(r.get("body_count") == 1 for r in scores)
        group["invalid_volume"] = sum(not r.get("volume", False) for r in scores)
        summary[key] = group
    return summary


def main():
    p = argparse.ArgumentParser()
    p.add_argument("model", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--binary", type=Path, default=BIN)
    p.add_argument("--data", type=Path, default=CACHE)
    p.add_argument("--original", type=Path, default=DATA)
    p.add_argument("--collider", type=Path, default=BODY)
    p.add_argument("--variant", choices=VARIANTS, nargs="+", default=["hull", "front", "three", "fit"])
    p.add_argument("--split", choices=["val", "test"], default="val")
    p.add_argument("--per-class", type=int, choices=range(1, 51))
    p.add_argument("--samples", type=int, choices=[2048, 4096, 8192], default=8192)
    p.add_argument("--workers", type=int, choices=range(1, 7), default=4)
    p.add_argument("--keep", action="store_true")
    p.add_argument("--resume", action="store_true", help="Resume identical protocol after interruption")
    p.add_argument("--original-contacts", action="store_true")
    a = p.parse_args()
    if a.split == "test" and (a.per_class or a.samples != 8192):
        p.error("test requires all designs and full sampling")
    n, rows = records_for(a)
    if len(set(a.variant)) != len(a.variant):
        p.error("duplicate variant")
    idx = json.loads((a.data/"index.json").read_text())
    if digest(a.original/"index.json") != idx["dataset"]:
        p.error("reference set changed")
    if digest(a.original/"body.npz") != json.loads((a.original/"index.json").read_text())["body"]:
        p.error("original body digest")
    a.out.mkdir(parents=True, exist_ok=a.resume)
    cfg = dict(format="wear-mesh-eval-v1", binary=digest(a.binary), data=digest(a.data/"index.json"),
               model=digest(a.model/"manifest.json"), collider=digest(a.collider/"manifest.json"),
               variants={k: VARIANTS[k] for k in a.variant}, split=a.split, original=a.original_contacts,
               samples=a.samples, subjects=[r["id"] for r in rows])
    protocol = a.out/"protocol.json"
    if a.resume:
        if a.keep or (a.out/"scores.json").exists() or json.loads(protocol.read_text()) != cfg:
            p.error("resume only an unfinished identical protocol without --keep")
    else:
        atomic_bytes(protocol, json.dumps(cfg, indent=2).encode())
    (a.out/"observations").mkdir(exist_ok=a.resume)
    a.frozen = digest(protocol)
    cases = []
    with ProcessPoolExecutor(a.workers) as pool:
        for item in pool.map(partial(score, a=a, n=n), rows):
            cases.append(item)
            print(len(cases), item["id"], *(f"{k} {v['status']} {v['f10']:.3f}" for k, v in item["methods"].items()), flush=True)
    if digest(protocol) != a.frozen or (digest(a.binary), digest(a.model/"manifest.json"), digest(a.collider/"manifest.json")) != (
            cfg["binary"], cfg["model"], cfg["collider"]):
        raise ValueError("protocol artifacts changed during evaluation")
    report = dict(**cfg, summary=summarize(cases, a.variant), cases=cases,
                  categories={c: summarize([r for r in cases if r["category"] == c], a.variant) for c in CATEGORIES})
    atomic_bytes(a.out/"scores.json", json.dumps(report, indent=2, allow_nan=False).encode())


if __name__ == "__main__":
    main()
