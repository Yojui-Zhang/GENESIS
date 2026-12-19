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
from genesis_lite.gre.layers.matching import face_batch, interval_nll, matchings, matching_nll
from genesis_lite.io import atomic_bytes, save_checkpoint
from prepare_links import CACHE, EXE


def examples(row, *, root, structured, folds=False):
    folder = root/row["id"]
    payload, links = folder/"scan/crossings.bin", folder/"links.bin"
    if digest(payload) != row["payload"] or digest(links) != row["links"]:
        raise ValueError("changed labels")
    with TemporaryDirectory() as tmp:
        out = Path(tmp)/"sample"
        subprocess.run([EXE, "folds" if folds else "structured" if structured else "examples", payload, out, "--directed", "--sheet", "--links", links],
                       timeout=120, check=True)
        report = json.loads((out/"report.json").read_text())
        data = np.fromfile(out/"pairs.f32", "<f4").reshape(report["pairs"], 33 if folds else 29 if structured else 17)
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
    p.add_argument("--structured", action="store_true")
    p.add_argument("--folds", action="store_true", help="Train GLE3 with fold features and structured matching")
    p.add_argument("--interval", action="store_true", help="Include structured faces up to 96 hits")
    args = p.parse_args()
    args.structured |= args.folds or args.interval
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
        pairs, conflicts = zip(*pool.map(partial(examples, root=args.root, structured=args.structured, folds=args.folds), rows))
    if digest(EXE) != binary or digest(path) != manifest_sha:
        raise ValueError("extractor changed")
    width = 28 if args.folds else 24 if args.structured else 16
    groups = []
    rare = []
    skipped = 0
    if args.structured:
        # Face IDs restart in each asset. Pack before concatenating.
        for size, low in [(2, 0), (4, 2), (8, 4)]:
            parts = []
            for sample in pairs:
                selected = sample[(sample[:, -3] > low) & (sample[:, -3] <= size)]
                if len(selected):
                    parts.append(face_batch(selected, size))
            if parts:
                groups.append((torch.from_numpy(np.concatenate(parts)).to(args.device),
                               matchings(size).to(args.device)))
        large = [x[x[:, -3] > 8] for x in pairs]
        skipped = sum(len(np.unique(x[:, -4])) for x in large)
        if args.interval:
            for size in sorted(set(np.concatenate([x[:, -3] for x in large]))):
                parts = [face_batch(x[x[:, -3] == size], int(size)) for x in large if np.any(x[:, -3] == size)]
                rare.append((torch.from_numpy(np.concatenate(parts)).to(args.device), int(size)))
            skipped = 0
    else:
        groups.append((torch.from_numpy(np.concatenate(pairs)).to(args.device), None))
    rare_count = sum(len(x) for x, _ in rare)
    units = sum(len(x) for x, _ in groups) + rare_count
    if not units:
        p.error("no eligible examples")
    used = [x[x[:, -3] <= 8] for x in pairs] if args.structured and not args.interval else pairs
    examples_used = sum(map(len, used))
    positives = sum(int(x[:, width].sum()) for x in used)
    del pairs, used
    torch.manual_seed(args.seed)
    torch.use_deterministic_algorithms(True)
    model = nn.Sequential(nn.Linear(width, 32), nn.ReLU(), nn.Linear(32, 1)).to(args.device)
    opt = torch.optim.AdamW(model.parameters(), lr=.01)
    schedule = torch.optim.lr_scheduler.CosineAnnealingLR(opt, args.epochs, eta_min=.0005)
    for epoch in range(args.epochs):
        total = torch.zeros((), device=args.device)
        batches = [(data, idx, matrix) for data, matrix in groups
                   for idx in torch.randperm(len(data), device=args.device).split(8192)]
        order = torch.randperm(len(batches)).tolist() if args.structured else range(len(batches))
        # Fold rare examples into an existing full update, preserving the
        # baseline shuffle, scheduler and Adam step count.
        target = max(order, key=lambda k: len(batches[k][1])) if batches else None
        if target is None:
            raise ValueError("need a baseline batch for interval augmentation")
        for k in order:
            data, indices, matrix = batches[k]
            batch = data[indices]
            logits = model(batch[..., :width]).squeeze(-1)
            if matrix is None:
                loss = nn.functional.binary_cross_entropy_with_logits(logits, batch[:, width])
            else:
                loss = matching_nll(logits, batch, matrix).mean()
            count = len(indices)
            if rare and k == target:
                loss = loss * count
                for extra, size in rare:
                    scores = model(extra[..., :width]).squeeze(-1)
                    loss = loss + interval_nll(scores, extra, size).sum()
                    count += len(extra)
                loss = loss / count
            opt.zero_grad(set_to_none=True)
            loss.backward()
            opt.step()
            total += loss.detach()*count
        schedule.step()
        if not torch.isfinite(total):
            raise ValueError("nonfinite link training")
        print(epoch+1, float(total/units), flush=True)
    audit = {key: sum(c[key] for c in conflicts) for key in conflicts[0]}
    config = dict(format="GLE3" if args.folds else "GLE2" if args.structured else "GLE1", seed=args.seed, epochs=args.epochs, manifest=manifest_sha, binary=binary,
                  examples=examples_used, positives=positives, assets=len(rows),
                  audit=audit, excluded_faces=audit["conflicting_faces"]+skipped, over_budget_faces=skipped)
    if args.structured:
        config.update(interval=args.interval, interval_faces=rare_count, trained_faces=units,
                      no_candidates=audit["grid_faces"]-units-config["excluded_faces"],
                      updates_per_epoch=len(batches))
    if args.device == "cuda":
        config["peak_allocated_bytes"] = torch.cuda.max_memory_allocated()
    config["train_face_nll" if args.structured else "train_bce"] = float(total/units)
    save_checkpoint(dict(config=config, state=model.cpu().state_dict()), args.out/"links.pt")
    raw = config["format"].encode()+b"".join(w.detach().numpy().astype("<f4").tobytes() for w in model.parameters())
    atomic_bytes(args.out/"links.bin", raw)
    config.update(native=digest(args.out/"links.bin"), checkpoint=digest(args.out/"links.pt"))
    atomic_bytes(args.out/"report.json", json.dumps(config, indent=2, allow_nan=False).encode())


if __name__ == "__main__":
    main()
