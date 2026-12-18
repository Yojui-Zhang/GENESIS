"""GarmentCodeData v2 split-preserving materialization. No textures or external executables."""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import io
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

import numpy as np
import pyarrow.parquet as pq
import trimesh
import yaml

from fetch_garments import ROOT, LOCK, verify
from genesis_lite.gre.data import digest
from genesis_lite.io import atomic_bytes

DATA = Path("workspace/p3/drapes")
SPLITS = {"training": "train", "validation": "val", "test": "test"}
SAFE = getattr(yaml, "CSafeLoader", yaml.SafeLoader)


def canonical(mesh, factor: float):
    # Y up / +Z toward viewer to GENESIS Z up / -Y toward viewer.
    v = np.asarray(mesh.vertices, dtype=np.float64)[:, (0, 2, 1)] * factor
    v[:, 1] *= -1
    if len(v) > 200000 or not np.isfinite(v).all() or np.abs(v).max() > 5:
        raise ValueError("unsupported scale or nonfinite vertex")
    f = np.asarray(mesh.faces, dtype=np.int32)
    if not (0 < len(f) <= 400000 and f.shape[1] == 3 and 0 <= f.min() <= f.max() < len(v)):
        raise ValueError("invalid garment face range")
    # UV seams have multiple indices for a shared vertex. Weld only exact coordinates.
    _, first, inv = np.unique(v, axis=0, return_index=True, return_inverse=True)
    v, f = v[first], inv.ravel()[f].astype(np.int32)
    u, w = v[f[:, 1]]-v[f[:, 0]], v[f[:, 2]]-v[f[:, 0]]
    if np.any((np.cross(u, w)**2).sum(-1) < 1.e-24):
        raise ValueError("degenerate after seam merge")
    return np.ascontiguousarray(v), f, len(mesh.vertices)-len(v)


def split_index(path):
    index = {}
    prefix = "garments_5000_0/default_body/"
    for key, entries in json.loads(path.read_text()).items():
        for name in entries:
            if name.startswith(prefix):
                ident = name[len(prefix):]
                if ident in index or not re.fullmatch("rand_[0-9A-Z]{10}", ident):
                    raise ValueError("ambiguous source or split overlap")
                index[ident] = SPLITS[key]
    return index


def write(path, v, f):
    with path.open("xb") as handle:
        np.savez(handle, v=v, f=f)
    return digest(path)


def build(dest: Path, source=ROOT):
    cfg = json.loads(LOCK.read_text())
    for name, item in cfg["files"].items():
        verify(source / name, item)
    upstream = source / "upstream"
    meta = yaml.load((upstream / "batch_properties/garments_5000_0/default_body/"
                      "dataset_properties_default_body.yaml").read_text(), Loader=SAFE)
    stats = meta["sim"]["stats"]
    styles = meta["generator"]["stats"]["garment_types"]
    failures = {k: set(v) for k, v in stats["fails"].items()}
    splits = split_index(upstream / "GarmentCodeData_v2_official_train_valid_test_data_split.json")
    body = trimesh.load(upstream / "neutral_body/mean_all.obj", process=False, skip_materials=True)
    v, f, _ = canonical(body, 1.)
    solid = trimesh.Trimesh(v, f, process=False)
    if not solid.is_volume or solid.body_count != 1:
        raise ValueError("reference body is not a single orientable solid")
    body_sha = write(dest / "body.npz", v, f)
    archive = pq.ParquetFile(source / "default_body/batch-00.parquet")
    seen, hashes, geometry = set(), set(), {}
    rows, skipped = [], []
    for batch in archive.iter_batches(batch_size=48, use_threads=False):
        for item in batch.to_pylist():
            if item["kind"] != "sim_mesh":
                continue
            ident = item["element"]
            if (item["batch"] != 0 or item["body"] != "default" or ident in seen or
                    not re.fullmatch("rand_[0-9A-Z]{10}", ident) or
                    hashlib.sha256(item["data"]).hexdigest() != item["sha256"]):
                raise ValueError("garment source verification failed")
            seen.add(ident)
            errors = [k for k, v in failures.items() if ident in v]
            if ident not in splits or errors:
                skipped.append(dict(id=ident, errors=errors or ["outside_official_split"]))
                continue
            if item["sha256"] in hashes:
                raise ValueError("duplicate mesh file")
            hashes.add(item["sha256"])
            m = trimesh.load(io.BytesIO(item["data"]), file_type="ply", process=False)
            try:
                v, f, seams = canonical(m, .01)
            except ValueError as e:
                skipped.append(dict(id=ident, errors=[str(e)]))
                continue
            h = hashlib.sha256(v.tobytes()).hexdigest()
            if h in geometry:
                raise ValueError(f"duplicate geometry {ident}/{geometry[h]}")
            geometry[h] = ident
            if stats["face_count"][ident] != len(f):
                raise ValueError("face count mismatch")
            row = dict(id=ident, split=splits[ident], category=styles[ident]["main"],
                       styles=styles[ident]["styles"], source=item["sha256"],
                       source_body=stats["body_collisions"].get(ident),
                       source_self=stats["self_collisions"].get(ident), seams_welded=seams,
                       vertices=len(v), faces=len(f), sha256=write(dest / (ident+".npz"), v, f))
            rows.append(row)
            if len(rows) % 250 == 0:
                print("prepared", len(rows), flush=True)
    missing = sorted(set(splits) - seen)
    counts = {k: dict(Counter(r["category"] for r in rows if r["split"] == k)) for k in SPLITS.values()}
    summary = dict(format="draped-garments-v1", units="m", source=digest(LOCK), license=cfg["license"],
                   body=body_sha, raw=len(seen), split=len(splits), missing=missing,
                   counts=counts, skipped=len(skipped), selected=len(rows))
    print(json.dumps(summary, ensure_ascii=False)[:800])
    rows.sort(key=lambda r: r["id"])
    atomic_bytes(dest/"index.json", json.dumps(dict(**summary, cases=rows, rejected=skipped),
                 indent=2, allow_nan=False).encode())


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path, default=DATA)
    a = p.parse_args()
    if a.out.exists():
        raise FileExistsError(a.out)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=a.out.parent) as temp:
        dest = Path(temp)/"data"
        dest.mkdir()
        build(dest)
        dest.rename(a.out)


if __name__ == "__main__":
    main()
