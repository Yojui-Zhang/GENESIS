"""Paired G2 reconstruction diagnosis. Geometry is supplied to the encoder, never to a text sampler."""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import subprocess
import time

import numpy as np
import torch
import trimesh

from form_quality import source_mesh
from prepare_fine_forms import make
from summarize_layers import paired
from genesis_lite.gre.data import digest
from genesis_lite.gre.layers.forms import records
from genesis_lite.gre.layers.global_forms import BAND, SIDE, fine_batch, load_shape_codec
from genesis_lite.gre.layers.metrics import mesh_metrics, off_axis, views
from genesis_lite.io import atomic_bytes

BIN = Path("build/runtime/bin/genesis-inspect")
KEYS = ("valid", "match", "one_body", "mean_pct", "p95_pct", "degrees", "f025", "f05", "f1",
        "silhouette", "view_depth_pct", "pieces", "faces")


def corrections(field):
    """Exploratory validation controls in voxel units. No access to target geometry."""
    dx = 2/(SIDE-1)
    slope = np.sqrt(sum(a*a for a in np.gradient(field)))/dx
    curvature = sum(np.roll(field, 1, i)+np.roll(field, -1, i)-2*field for i in range(3))/dx
    for i in range(1, 5):
        yield f"uniform{i}", field-i*.125*dx
    for i, (amplitude, threshold, scale) in enumerate(((.35, .95, .6), (.45, 1., .65))):
        shift = amplitude*np.clip((threshold-slope)/scale, 0, 1)
        yield f"slope{i}", field-shift*dx
    for i, (amplitude, threshold, scale) in enumerate(((.35, 0., 1.25), (.375, .25, 1.1), (.45, .3, 1.5))):
        shift = amplitude*np.clip((curvature-threshold)/scale, 0, 1)
        yield f"curvature{i}", field-shift*dx


def score_one(task):
    root, path, row, keys = task
    target = source_mesh(row, root)
    reference = off_axis(target)
    methods = {}
    for key in keys:
        folder = path/key
        proc = subprocess.run([BIN, "field", path/(key+".f32"), folder, str(SIDE)], capture_output=True,
                              text=True, timeout=90)
        if proc.returncode:
            error = proc.stderr.strip()
            if proc.returncode != 1 or not error:
                raise RuntimeError(f"native evaluation failure: {proc.returncode} {error}")
            methods[key] = dict(valid=False, match=False, one_body=False, f025=0., f05=0., f1=0.,
                                rejected=error[:200])
            continue
        mesh = trimesh.load_mesh(folder/"mesh.obj", process=False)
        result = mesh_metrics(target, mesh, check_geometry=True)
        result.update(views(reference, off_axis(mesh), float(target.extents.max())))
        result.update(one_body=result["valid"] and result["pieces"] == 1, mesh=digest(folder/"mesh.obj"))
        methods[key] = result
    return dict(id=path.name, label=row["source"]["object"], source=row["hashes"]["mesh.npz"],
                reference_pieces=row["pieces"], reference_euler=row["euler"], methods=methods)


def fields(root, high, rows, split, out, pool):
    if split == "val":
        return fine_batch(root, high, split, torch.device("cpu"))
    # Derive the same metric samples from the held-out source only inside this evaluation.
    from functools import partial
    fn = partial(make, root=root, out=out, side=SIDE)
    paths = [out/(item["id"]+".npy") for item in pool.map(fn, rows)]
    return torch.from_numpy(np.stack([np.load(p, allow_pickle=False) for p in paths])[:, None]).clamp(-BAND, BAND)


def compare(cases, base, new):
    def values(keys, metric):
        return np.array([[row["methods"][k].get(metric, np.nan) for k in keys] for row in cases], float)
    return {k: paired(values(base, k), values(new, k)) for k in KEYS}


@torch.inference_mode()
def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    parser.add_argument("--root", type=Path, default=Path("workspace/p2/form_data"))
    parser.add_argument("--fine", type=Path, default=Path("workspace/p2/fields64"))
    parser.add_argument("--split", choices=["val", "test", "unseen"], default="val")
    parser.add_argument("--base", nargs="+", type=Path, required=True)
    parser.add_argument("--candidate", nargs="+", type=Path)
    parser.add_argument("--study-offsets", action="store_true", help="Validation only, one candidate")
    parser.add_argument("--workers", type=int, choices=range(1, 9), default=4)
    a = parser.parse_args()
    if a.study_offsets and (a.split != "val" or len(a.candidate or []) != 1):
        parser.error("offset study requires one validation candidate")
    torch.set_num_threads(1)
    rows = records(a.root, a.split)
    data, fine = digest(a.root/"manifest.json"), digest(a.fine/"manifest.json")
    config = dict(format="codec-reconstruction-v1", split=a.split, data=data, fine=fine, binary=digest(BIN),
                  models={}, cases=[])
    keys = {"base": [], "candidate": []}
    models, train = {}, None
    for role, paths in (("base", a.base), ("candidate", a.candidate or [])):
        for path in paths:
            model = load_shape_codec(path)
            ckpt = torch.load(path, weights_only=True, map_location="cpu")
            cfg = ckpt["config"]
            key = role+str(cfg["seed"])
            if train is None:
                train = cfg
            if (cfg["data"] != data or cfg["fine"] != fine or key in models or
                    any(cfg.get(k) != train.get(k) for k in ("indices", "subset"))):
                raise ValueError("mismatched dataset, subset or repeated training seed")
            keys[role].append(key)
            models[key] = model
            config["models"][key] = dict(sha256=digest(path), format=ckpt["format"], epoch=ckpt["epoch"],
                                         parameters=sum(p.numel() for p in model.parameters()))
    if a.candidate and [k[4:] for k in keys["base"]] != [k[9:] for k in keys["candidate"]]:
        raise ValueError("align the paired training seeds")
    a.out.mkdir(parents=True)
    start = time.monotonic()
    with ProcessPoolExecutor(a.workers) as pool:
        target = fields(a.root, a.fine, rows, a.split, a.out, pool)
        pending = []
        for i, x in enumerate(target.split(4)):
            decoded = {k: model(x).numpy()[:, 0] for k, model in models.items()}
            for j, field in enumerate(x.numpy()[:, 0]):
                row = rows[4*i+j]
                folder = a.out/row["source"]["id"]
                folder.mkdir()
                field.astype("<f4").tofile(folder/"sampled.f32")
                for key, volume in decoded.items():
                    f = volume[j].copy()
                    # The native text decoder also seals only the outer domain before extraction.
                    for axis in range(3):
                        np.swapaxes(f, 0, axis)[[0, -1]] = BAND
                    f.astype("<f4").tofile(folder/(key+".f32"))
                methods = ["sampled", *models]
                if a.study_offsets:
                    source = folder/(keys["candidate"][0]+".f32")
                    for label, adjusted in corrections(np.fromfile(source, "<f4").reshape((SIDE,)*3)):
                        adjusted.astype("<f4").tofile(folder/(label+".f32"))
                        methods.append(label)
                task = a.root, folder, row, methods
                pending.append(pool.submit(score_one, task))
        for job in pending:
            result = job.result()
            atomic_bytes(a.out/result["id"]/"scores.json", json.dumps(result, allow_nan=False).encode())
            config["cases"].append(result)
    if config["binary"] != digest(BIN) or data != digest(a.root/"manifest.json"):
        raise ValueError("evaluation inputs changed")
    config["seconds"] = time.monotonic()-start
    config["summary"] = {k: {p: float(np.mean(vals)) for p in KEYS
                             if (vals := [r["methods"][k][p] for r in config["cases"] if p in r["methods"][k]])}
                         for k in config["cases"][0]["methods"]}
    if a.candidate:
        config["paired"] = compare(config["cases"], keys["base"], keys["candidate"])
    atomic_bytes(a.out/"scores.json", json.dumps(config, allow_nan=False).encode())
    print(json.dumps(config["summary"], indent=2))


if __name__ == "__main__":
    main()
