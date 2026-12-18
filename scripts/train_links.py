"""Fit the local pair energy with training-only indexed garment slices."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from functools import partial
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np
import torch
from torch import nn

from genesis_lite.gre.data import digest
from genesis_lite.gre.wear import records
from genesis_lite.io import atomic_bytes, save_checkpoint
from prepare_links import CACHE, EXE


def examples(row, *, root):
    folder = root/row["id"]
    payload, links = folder/"scan/crossings.bin", folder/"links.bin"
    if digest(payload) != row["payload"] or digest(links) != row["links"]:
        raise ValueError("changed labels")
    with TemporaryDirectory() as tmp:
        out = Path(tmp)/"sample"
        subprocess.run([EXE, "examples", payload, out, "--directed", "--sheet", "--links", links],
                       timeout=120, check=True)
        report = json.loads((out/"report.json").read_text())
        data = np.fromfile(out/"pairs.f32", "<f4").reshape(report["pairs"], 17)
        return data, {key: report[key] for key in (
            "grid_faces", "open_ends", "orientation_faces", "blocked_faces",
            "crossing_faces", "conflicting_faces")}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--device", default="cuda", choices=("cpu", "cuda"))
    p.add_argument("--seed", type=int, default=17)
    p.add_argument("--epochs", type=int, default=24)
    args = p.parse_args()
    path = args.root/"manifest.json"
    manifest_sha = digest(path)
    manifest = json.loads(path.read_text())
    if manifest["format"] != "sheet-links-v1" or manifest["split"] != "train" or args.epochs < 1:
        p.error("invalid training setup")
    known = {r["id"]: r["source"] for r in records(CACHE, "train")[1]}
    rows = [r for r in manifest["cases"] if "rejected" not in r]
    if (not rows or len({r["id"] for r in rows}) != len(rows)
            or any(r["id"] not in known or known[r["id"]] != r["source"] for r in rows)):
        p.error("invalid training assets")
    args.out.mkdir(parents=True)
    binary = digest(EXE)
    with ThreadPoolExecutor(4) as pool:
        pairs, conflicts = zip(*pool.map(partial(examples, root=args.root), rows))
    if digest(EXE) != binary or digest(path) != manifest_sha:
        raise ValueError("extractor changed")
    data = torch.from_numpy(np.concatenate(pairs)).to(args.device)
    del pairs
    torch.manual_seed(args.seed)
    torch.use_deterministic_algorithms(True)
    model = nn.Sequential(nn.Linear(16, 32), nn.ReLU(), nn.Linear(32, 1)).to(args.device)
    opt = torch.optim.AdamW(model.parameters(), lr=.01)
    schedule = torch.optim.lr_scheduler.CosineAnnealingLR(opt, args.epochs, eta_min=.0005)
    for epoch in range(args.epochs):
        total = torch.zeros((), device=args.device)
        for indices in torch.randperm(len(data), device=args.device).split(8192):
            batch = data[indices]
            logits = model(batch[:, :16]).flatten()
            loss = nn.functional.binary_cross_entropy_with_logits(logits, batch[:, 16])
            opt.zero_grad(set_to_none=True)
            loss.backward()
            opt.step()
            total += loss.detach()*len(indices)
        schedule.step()
        if not torch.isfinite(total):
            raise ValueError("nonfinite link training")
        print(epoch+1, float(total/len(data)), flush=True)
    audit = {key: sum(c[key] for c in conflicts) for key in conflicts[0]}
    config = dict(format="GLE1", seed=args.seed, epochs=args.epochs, manifest=manifest_sha, binary=binary,
                  examples=len(data), positives=int(data[:, 16].sum()), assets=len(rows),
                  audit=audit, excluded_faces=audit["conflicting_faces"], train_bce=float(total/len(data)))
    save_checkpoint(dict(config=config, state=model.cpu().state_dict()), args.out/"links.pt")
    raw = b"GLE1"+b"".join(w.detach().numpy().astype("<f4").tobytes() for w in model.parameters())
    atomic_bytes(args.out/"links.bin", raw)
    config.update(native=digest(args.out/"links.bin"), checkpoint=digest(args.out/"links.pt"))
    atomic_bytes(args.out/"report.json", json.dumps(config, indent=2, allow_nan=False).encode())


if __name__ == "__main__":
    main()
