"""Verify the historical Household lineage and freeze a new asset-level challenge."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

import numpy as np
import torch

from genesis_lite.gre.layers.forms import PROMPTS, records
from genesis_lite.gre.layers.global_forms import PATCH_CODEC, PATCH_FLOW
from genesis_lite.gre.layers.subsets import selection
from genesis_lite.io import digest
from scripts.fetch_household import CONFIG, LOCK, ROOT, sources

PIN = Path("configs/r1b.json")
DATA = Path("workspace/p2/form_data")
FINE = Path("workspace/p2/fields64")
AUDIT = Path("workspace/p2/reference/results.json")
CODEC = Path("workspace/p4/patches17/best.pt")
BASE = Path("workspace/p5/attention17/best.pt")
PRODUCTION = Path("workspace/production-wtjButX4/train/production.pt")
CELL = Path("workspace/p2/study/wide17/best.pt")
FEEDBACK = Path("workspace/p2/study/feedback17/best.pt")
# Geometry/part terms only, counted in the captions that actually reach the model.
TERMS = frozenset("""
    arms armrests backrest base circular cross curved cylindrical drawer edge flat four
    frame handle handles holders legs lid open rectangular rim round rounded seat shape
    shelf shelves sides single slatted spout square three tiered top two vertical
""".split())


def publish(path: Path, data: dict):
    """Link a complete JSON file once. Never replace a prior receipt or follow its link."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=path.parent) as folder:
        tmp = Path(folder) / "data.json"
        tmp.write_text(json.dumps(data, allow_nan=False, sort_keys=True, indent=2) + "\n")
        path.hardlink_to(tmp)


def verify(path: Path, root: Path, expected: str, limit: int = 64 << 20):
    if (not path.resolve(strict=True).is_relative_to(root.resolve()) or path.is_symlink()
            or not path.is_file() or path.stat().st_size > limit or digest(path) != expected):
        raise ValueError(f"untrusted input {path}")


def pinned():
    manifest = json.loads(PIN.read_bytes())
    if manifest["schema"] != "g2-r1b-inputs-v1":
        raise ValueError("unsupported R1b inputs")
    for name, key in manifest["sha256"].items():
        verify(Path(name), Path("."), key)
    return manifest["sha256"]


def normalized(s):
    return " ".join(re.findall(r"\w+", s.casefold()))


def terms(row):
    return (set(normalized(row["caption"]).split()) - set(row["object"].split())) & TERMS


def near_edges(fields, threshold=.96):
    """Soft Dice on normalized 32³ fields, invariant to all eight training poses."""
    pitch = 2. / (fields.shape[-1] - 1)
    mask = np.clip(.5 - fields.astype(np.float32) / pitch, 0., 1.)
    flat = mask.reshape(len(mask), -1)
    sq = np.einsum("ij,ij->i", flat, flat)
    if not np.isfinite(sq).all() or np.any(sq <= 0):
        raise ValueError("empty or invalid occupancy")
    best = np.zeros((len(mask), len(mask)), dtype=np.float32)
    for k in range(8):
        other = np.rot90(mask, k % 4, axes=(1, 2))
        if k >= 4:
            other = np.flip(other, 1)
        np.maximum(best, flat @ other.reshape(len(mask), -1).T, out=best)
    score = 2 * best / (sq[:, None] + sq[None, :])
    return list(zip(*np.nonzero(np.triu(score >= threshold, k=1))))


def components(rows, pairs):
    parent = list(range(len(rows)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def merge(i, j):
        left, right = find(i), find(j)
        parent[max(left, right)] = min(left, right)

    seen = {}
    for i, r in enumerate(rows):
        for key in ("id", "source", "image_seed", "sha256", "caption"):
            value = normalized(r[key]) if key == "caption" else r[key]
            merge(i, seen.setdefault((key, value), i))
    for i, j in pairs:
        merge(i, j)
    groups = defaultdict(list)
    for i, r in enumerate(rows):
        groups[find(i)].append(r)
    return list(groups.values())


def partition(groups, clean_ids, previous_prompts):
    """Only the historical test/unseen pool may enter. Reserve whole clusters before use."""
    train = [r for group in groups for r in group if r["id"] in clean_ids]
    vocab = set().union(*(terms(r) for r in train))
    classes = {r["object"] for r in train}
    known = {(r["object"], term) for r in train for term in terms(r)}
    buckets = defaultdict(list)
    excluded = {}
    mixed_dev = 0
    for group in groups:
        pool = [r for r in group if r["split"] in ("test", "unseen")]
        if {r["split"] for r in group} >= {"train", "val"}:
            mixed_dev += 1
        if not pool:
            continue
        reason = None
        if len(pool) != len(group):
            reason = "development overlap"
        elif any(normalized(r["caption"]) in previous_prompts for r in pool):
            reason = "reused prompt"
        elif len({r["object"] for r in pool}) > 1:
            reason = "mixed family"
        if reason:
            excluded.update({r["id"]: reason for r in pool})
            continue
        # One deterministic representative per connected component.
        r = min(pool, key=lambda item: item["id"])
        excluded.update({other["id"]: "same cluster" for other in pool if other != r})
        obj = r["object"]
        fresh = sorted(t for t in terms(r) & vocab if (obj, t) not in known)
        if (obj not in classes) != (r["split"] == "unseen"):
            raise ValueError("label leakage")
        group = "family" if obj not in classes else "composition" if fresh else "iid"
        key = (group, obj if group == "family" else "")
        buckets[key].append(dict(id=r["id"], group=group, label=obj, terms=fresh,
                                 source=r["source"], mesh=r["sha256"]))
    trial, reserve = [], []
    for _, items in sorted(buckets.items()):
        items.sort(key=lambda r: sha256(("G2-R1b-reserve/v1/" + r["id"]).encode()).digest())
        n = max(1, len(items) // 5)
        reserve.extend(r["id"] for r in items[:n])
        trial.extend(items[n:])
    return dict(cases=trial, reserve=reserve, excluded=excluded, mixed_dev=mixed_dev)


def audit():
    pins = pinned()
    cfg = json.loads(CONFIG.read_bytes())
    for name, sha in cfg["metadata"].items():
        verify(ROOT / name, ROOT, sha, 16 << 20)
    lock = json.loads(LOCK.read_bytes())
    rows = lock["records"]
    if (cfg["license"] != "CC-BY-4.0" or lock["config"] != digest(CONFIG)
            or json.loads((ROOT / "sources.json").read_bytes()) != lock
            or sources(cfg) != [{k: v for k, v in r.items() if k != "sha256"} for r in rows]):
        raise ValueError("unverified teacher source")
    data = json.loads((DATA / "manifest.json").read_bytes())
    if (data["source"] != digest(LOCK) or [r["source"] for r in data["records"]] != rows
            or any("rejected" in r for r in data["records"])):
        raise ValueError("unpaired coarse data")
    metadata = {v["id"]: v for v in map(json.loads, (ROOT / "metadata.jsonl").read_text().splitlines())}
    fields, prompts = [], set()
    for r in data["records"]:
        s = r["source"]
        p = metadata[s["id"]]["provenance"]
        if p["mesh_seed"] != s["image_seed"] or p["prompt"] in prompts:
            raise ValueError("unresolved teacher lineage")
        prompts.add(p["prompt"])
        verify(ROOT / s["path"], ROOT, s["sha256"], 24 << 20)
        for file in ("mesh.npz", "field.npy"):
            verify(DATA / s["id"] / file, DATA, r["hashes"][file], 32 << 20)
        x = np.load(DATA / s["id"] / "field.npy", allow_pickle=False)
        if x.shape != (32,) * 3 or x.dtype != np.float32 or not np.isfinite(x).all():
            raise ValueError("invalid coarse field")
        fields.append(x)
    labels = {k: records(DATA, k) for k in ("train", "val", "test", "unseen")}
    fine = json.loads((FINE / "manifest.json").read_bytes())
    if (fine["format"] != "form-supervision-v1" or fine["side"] != 64 or
            fine["data"] != digest(DATA / "manifest.json") or
            [r["id"] for r in fine["records"]] != [r["source"]["id"] for r in labels["train"] + labels["val"]]):
        raise ValueError("unpaired fine data")
    for r in fine["records"]:
        verify(FINE / (r["id"] + ".npy"), FINE, r["sha256"], 2 << 20)
    indices = selection(DATA, AUDIT, "clean")
    clean = {labels["train"][i]["source"]["id"] for i in indices}
    common = dict(data=fine["data"], fine=digest(FINE / "manifest.json"), width=32, batch=16,
                  subset="clean", indices=indices, seed=17)
    for path, expected in [(CODEC, dict(format=PATCH_CODEC, epochs=280)),
                           (BASE, dict(format=PATCH_FLOW, epochs=320, codec=digest(CODEC),
                                       prompts=digest(PROMPTS), region_attention=True))]:
        item = torch.load(path, map_location="cpu", weights_only=True)
        if (item["format"] != expected["format"] or item["width"] != 32 or
                item["config"] != dict(**common, **expected, device="cuda")):
            raise ValueError("incompatible historical checkpoint")
    old = {normalized(r["prompt"]) for name in pins if name.startswith("workspace/p5/test")
           for r in json.loads(Path(name).read_bytes())["cases"]}
    edges = near_edges(np.stack(fields))
    groups = components(rows, edges)
    plan = partition(groups, clean, old)
    counts = Counter(r["group"] for r in plan["cases"])
    return dict(schema="g2-r1b-split-v1", inputs=digest(PIN), counts=dict(counts),
                historical={k: len(rs) for k, rs in labels.items()}, train_indices=indices,
                near_pairs=len(edges), clusters=len(groups), old_prompts=len(old), **plan)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("output", type=Path)
    args = p.parse_args()
    manifest = audit()
    publish(args.output, manifest)
    print(digest(args.output), manifest["counts"], "near", manifest["near_pairs"],
          "clusters", manifest["clusters"], "mixed_dev", manifest["mixed_dev"],
          "reserve", len(manifest["reserve"]), "excluded", Counter(manifest["excluded"].values()))
