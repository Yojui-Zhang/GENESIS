"""Offline fixed-label and retrieval probes. No selected renders, no prompts sent to a service."""
from __future__ import annotations

import argparse
from collections import defaultdict
from itertools import combinations
import json
import os
from pathlib import Path
import time

os.environ.update(USE_TF="0", USE_FLAX="0", HF_HUB_OFFLINE="1")
import numpy as np
from PIL import Image
import torch
from torch.nn import functional as F

from fetch_clip_eval import ROOT, LOCK, inspect
from form_quality import Gallery, ORDERS
from genesis_lite.gre.data import digest
from genesis_lite.gre.layers.forms import PROMPTS
from genesis_lite.io import atomic_bytes

TEMPLATES = ("a photo of a {}", "a gray 3D model of a {}", "a 3D rendering of a {}")


class Evaluator:
    def __init__(self, device: str):
        from transformers import CLIPModel, CLIPProcessor
        self.device = device
        self.source = inspect()
        self.model = CLIPModel.from_pretrained(ROOT, local_files_only=True, weights_only=True).to(device).eval()
        self.processor = CLIPProcessor.from_pretrained(ROOT, local_files_only=True, use_fast=True)
        self.names = list(json.loads(PROMPTS.read_text()))
        prompts = [template.format(name) for name in self.names for template in TEMPLATES]
        batch = self.processor(text=prompts, padding=True, return_tensors="pt").to(device)
        data = F.normalize(self.model.get_text_features(**batch), dim=-1)
        self.labels = F.normalize(data.reshape(len(self.names), len(TEMPLATES), -1).mean(1), dim=-1)

    def scores(self, roots: list[Path]) -> np.ndarray:
        images = []
        for directory in roots:
            for i in range(4):
                with Image.open(directory / f"view_{i:04d}.png") as img:
                    images.append(img.convert("RGB"))
        inputs = self.processor(images=images, return_tensors="pt").to(self.device)
        features = F.normalize(self.model.get_image_features(**inputs), dim=-1)
        return ((features @ self.labels.T).reshape(len(roots), 4, -1).mean(1)).cpu().numpy()


def summarize(cases: list[dict], paths: dict[str, np.ndarray]) -> dict:
    counts = {"n": len(cases), "rejected": sum("rejected" in r for r in cases),
              "invalid": sum(not r["valid"] for r in cases), "one_body": sum(r["one_body"] for r in cases),
              "dominant": sum(r["dominant"] for r in cases), "fallback": sum(bool(r.get("fallback")) for r in cases)}
    for key in ("clip_top1", "clip_top3", "nearest_train_label", "nearest_val_label"):
        counts[key] = sum(r.get(key, False) and r["valid"] for r in cases) / len(cases)
    for key in ("clip_cos", "clip_rank", "largest_fraction", "ms", "total_ms", "peak_kib", "pieces", "faces",
                "train_rms", "val_rms", "area", "volume"):
        values = [r[key] for r in cases if key in r]
        if values:
            counts[key] = float(np.mean(values))
            counts["median_" + key] = float(np.median(values))
    groups: dict[str, list] = defaultdict(list)
    for row in cases:
        if row["id"] in paths:
            groups[row["label"]].append(row)
    distances = []
    for group in groups.values():
        for r, s in combinations(group, 2):
            a, b = paths[r["id"]], paths[s["id"]]
            distances.append(float(np.sqrt(((a[ORDERS]-b)**2).mean(axis=(1,2)).min())))
    if distances:
        counts["diversity_pairs"] = len(distances)
        counts["same_label_rms"] = float(np.mean(distances))
        counts["identical_pairs"] = sum(d < 1.e-6 for d in distances)
    return counts


def key(row: dict) -> str:
    if "wording" not in row:
        return row["split"]
    return f"{row['split']}.{row['wording']}.s{row['steps']}.i{row['iterations']}.g{row['guidance']:g}.o{row['offset']:g}"


def evaluate(trial: Path, gallery: dict, scorer: Evaluator, batch: int) -> None:
    start = time.monotonic()
    index = trial / "results.json"
    config = json.loads(index.read_text())
    if config["format"] not in {"native-form-trial-v1", "form-reference-v1"}:
        raise ValueError("unsupported trial")
    cases = config["cases"]
    valid = [r for r in cases if "rejected" not in r]
    paths = {}
    for i in range(0, len(valid), batch):
        chunk = valid[i:i+batch]
        for row in chunk:
            path = trial / row["id"] / "projection.npy"
            if path.resolve().parent.parent != trial.resolve() or digest(path) != row["projection"]:
                raise ValueError("unauthenticated projection")
            x = np.load(path, allow_pickle=False)
            paths[row["id"]] = x
            for split, db in gallery.items():
                near = db.nearest(x, row["id"])
                row["nearest_" + split] = near
                row["nearest_" + split + "_label"] = near["label"] == row["label"]
                row[split + "_rms"] = near["rms"]
        scores = scorer.scores([trial / r["id"] for r in chunk])
        for row, values in zip(chunk, scores):
            label = scorer.names.index(row["label"])
            order = (-values).argsort()
            rank = int(np.flatnonzero(order == label)[0]+1)
            row.update(clip_prediction=scorer.names[order[0]], clip_rank=rank, clip_cos=float(values[label]),
                       clip_top1=rank==1, clip_top3=rank<=3)
        if i % (batch*10) == 0:
            print(trial, i + len(chunk), len(valid), flush=True)
    groups = defaultdict(list)
    for row in cases:
        groups[key(row)].append(row)
    summary = {k: summarize(rows, paths) for k, rows in sorted(groups.items())}
    report = dict(format="form-probe-v1", inputs=digest(index), evaluator=digest(LOCK), templates=TEMPLATES,
                  labels=scorer.names, device=scorer.device, seconds=time.monotonic()-start,
                  cases=cases, summary=summary)
    atomic_bytes(trial / "scores.json", json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False).encode())
    for name, result in summary.items():
        print(name, *(round(result.get(k, -1), 4) for k in ("n", "one_body", "dominant", "clip_top1",
              "clip_top3", "nearest_train_label", "nearest_val_label", "train_rms", "same_label_rms")), flush=True)


@torch.inference_mode()
def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("trials", type=Path, nargs="+")
    p.add_argument("--gallery", type=Path, default=Path("workspace/p2/reference"))
    p.add_argument("--batch", type=int, default=8, choices=range(1, 33))
    p.add_argument("--device", default="cuda")
    a = p.parse_args()
    db = {split: Gallery(a.gallery, split) for split in ("train", "val")}
    scorer = Evaluator(a.device)
    for trial in a.trials:
        evaluate(trial, db, scorer, a.batch)


if __name__ == "__main__":
    main()
