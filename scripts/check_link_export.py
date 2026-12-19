"""Compare native and PyTorch logits on all eligible B12 large-face rows."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from functools import partial
import json
from pathlib import Path
import subprocess

import numpy as np
import torch
from torch import nn

from genesis_lite.gre.data import digest
from train_links import EXE, examples


def check(root, probe, path):
    report = json.loads((path/"report.json").read_text())
    manifest = root/"manifest.json"
    checkpoint = path/"links.pt"
    if (report["format"] not in ("GLE2", "GLE3") or digest(checkpoint) != report["checkpoint"]
            or digest(manifest) != report["manifest"] or digest(EXE) != report["binary"]):
        raise ValueError("changed model, extractor or manifest")
    fold = report["format"] == "GLE3"
    width = 28 if fold else 24
    model = nn.Sequential(nn.Linear(width, 32), nn.ReLU(), nn.Linear(32, 1))
    model.load_state_dict(torch.load(checkpoint, weights_only=True, map_location="cpu")["state"])
    rows = [r for r in json.loads(manifest.read_text())["cases"] if "rejected" not in r]
    with ThreadPoolExecutor(4) as pool:
        pairs = pool.map(partial(examples, root=root, structured=True, folds=fold), rows)
        x = np.concatenate([a[a[:, -3] > 8, :width] for a, _ in pairs])
    raw = subprocess.check_output([probe, path/"links.bin", report["native"]], input=x.tobytes(), timeout=60)
    if not len(x) or len(raw) != 8*len(x):
        raise ValueError("missing native logits")
    with torch.no_grad():
        diff = abs(np.frombuffer(raw, np.float64) - model(torch.from_numpy(x)).numpy().flatten())
    print(path, len(x), diff.max())
    if not np.isfinite(diff).all() or diff.max() > 1e-5:
        raise ValueError("native logit drift")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("probe", type=Path)
    parser.add_argument("models", type=Path, nargs="+")
    args = parser.parse_args()
    for model_path in args.models:
        check(args.root, args.probe, model_path)
