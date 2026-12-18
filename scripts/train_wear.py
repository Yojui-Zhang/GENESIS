"""Supervised GarmentCodeData view-to-field training; independent single-view/dropout probes."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import math
from pathlib import Path
import time

import torch

from genesis_lite.gre.data import digest
from genesis_lite.gre.wear import BAND, FORMAT, CATEGORIES, LABELS, WearField, load_model, records, labels
from genesis_lite.gre.wear import read_plane, augment, loss
from genesis_lite.io import atomic_bytes, save_checkpoint
from wear_samples import CACHE


class Maps:
    """Keep the index on the host. Only expand the current batch's compressed planes."""

    def __init__(self, root: Path, rows: list[dict], n: int, device: torch.device, pool: ThreadPoolExecutor):
        self.root, self.rows, self.side = root, rows, n
        self.device, self.pool = device, pool
        self.tags = torch.tensor([labels(r) for r in rows])

    def __len__(self):
        return len(self.rows)

    def __getitem__(self, idx: torch.Tensor):
        n = self.side
        def allocate(channels):
            return torch.empty((len(idx), channels, n, n), dtype=torch.uint8, pin_memory=self.device.type == "cuda")
        images, targets = allocate(3), allocate(n//2)

        def load(pair):
            k, i = pair
            row = self.rows[i]
            for ext, buffer in (("img", images), ("udf", targets)):
                src = self.root / (row["id"]+"."+ext)
                buffer[k].numpy()[:] = read_plane(src, row["hashes"][ext], tuple(buffer.shape[1:]))

        list(self.pool.map(load, enumerate(idx.tolist())))
        return tuple(buf.to(self.device, non_blocking=True)
                     for buf in (images, targets, self.tags.index_select(0, idx)))


@torch.inference_mode()
def evaluate(model, data, batch, modes):
    model.eval()
    probes = {}
    for mode in modes:
        scores = []
        for lo in range(0, len(data), batch):
            x, y, tags = data[torch.arange(lo, min(lo+batch, len(data)))]
            x = x.float()/255
            if mode == "front":
                x[:, 1:] = 0
            if mode == "flat":
                x = (x>.06).float()*.8
            z, t = model(x)
            gold = 1-y.float()/255
            area = gold.flatten(1).sum(1).clamp_min(1.)
            err = ((z-gold).square()*(1.+2.*gold)).flatten(1).sum(1)/area
            count = len(CATEGORIES)
            acc = t[:, :count].argmax(1) == tags[:, :count].argmax(1)
            close = gold >= .6
            measures = [err, acc.float()]
            for threshold in [.32, .44, .56]:
                proposed = z >= threshold
                hits = (close & proposed).flatten(1).sum(1)
                measures.append(2*hits/(close.flatten(1).sum(1)+proposed.flatten(1).sum(1)).clamp_min(1))
            scores.append(torch.stack(measures, 1))
        values = torch.cat(scores).mean(0).tolist()
        probes[mode] = dict(zip(("field_error", "class_accuracy", "dice32", "dice44", "dice56"), values))
    return probes


def export(out, cfg):
    model = load_model(out/"best.pt")
    n = model.side
    graph = out/"wear.onnx"
    tmp = out/"wear.partial"
    torch.onnx.export(model, torch.zeros(1, 3, n, n), tmp, input_names=["views"], output_names=["field", "tags"],
                      opset_version=17, dynamo=False)
    tmp.replace(graph)
    info = dict(format=FORMAT, config=cfg, parameters=sum(x.numel() for x in model.parameters()),
                files={p.name: digest(p) for p in [graph, out/"best.pt"]})
    atomic_bytes(out/"manifest.json", json.dumps(info, indent=2).encode())


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("out", type=Path)
    p.add_argument("--data", type=Path, default=CACHE)
    p.add_argument("--epochs", type=int, default=72)
    p.add_argument("--seed", type=int, default=17)
    p.add_argument("--batch", type=int, default=8)
    p.add_argument("--width", type=int, default=24)
    p.add_argument("--lr", type=float, default=.0018)
    p.add_argument("--limit", type=int)
    p.add_argument("--stop-after", type=int)
    p.add_argument("--device", default="cuda")
    p.add_argument("--resume", action="store_true")
    p.add_argument("--workers", type=int, default=4, choices=range(1, 9))
    a = p.parse_args(argv)
    if not (0 < a.epochs <= 10000 and 1 <= a.batch <= 64 and .0 < a.lr <= .1 and
            (a.limit is None or a.limit > 0) and (a.stop_after is None or 0 < a.stop_after < a.epochs)):
        p.error("training budget")
    with ThreadPoolExecutor(a.workers) as pool:
        train_field(a, pool)


def train_field(a, pool):
    torch.manual_seed(a.seed)
    device = torch.device(a.device)
    torch.use_deterministic_algorithms(True)
    if device.type == "cuda":
        torch.cuda.set_device(device.index or 0)
    data_hash = digest(a.data/"index.json")
    n, train = records(a.data, "train")
    nv, val = records(a.data, "val")
    if nv != n or data_hash != digest(a.data/"index.json"):
        raise ValueError("map grid or index mismatch")
    cfg = dict(format=FORMAT, labels=LABELS, data=data_hash, band=BAND, side=n,
               width=a.width, train=len(train[:a.limit]), val=len(val[:a.limit]), seed=a.seed, lr=a.lr,
               epochs=a.epochs, batch=a.batch, limit=a.limit,
               supervision="draped-mesh-udf", units="m", center=[0, 0, .86], extent=[1.92, .96, 1.92])
    model = WearField(n, a.width).to(device)
    opt = torch.optim.AdamW(model.parameters(), lr=a.lr, weight_decay=.0002)
    start = time.monotonic()
    rng = torch.Generator(device=device).manual_seed(a.seed+1)
    best, begin, elapsed = math.inf, 0, 0.
    if a.resume:
        saved = torch.load(a.out/"last.pt", map_location="cpu", weights_only=True)
        if saved["config"] != cfg:
            raise ValueError("resume config mismatch")
        model.load_state_dict(saved["state"])
        opt.load_state_dict(saved["optimizer"])
        best, begin, elapsed = saved["best"], saved["epoch"], saved["seconds"]
        rng.set_state(saved["order"])
        torch.random.set_rng_state(saved["cpu"])
        if device.type == "cuda":
            torch.cuda.set_rng_state(saved["cuda"])
    else:
        a.out.mkdir(parents=True)
    print(json.dumps(cfg), flush=True)
    training = Maps(a.data, train[:a.limit], n, device, pool)
    validation = Maps(a.data, val[:a.limit], n, device, pool)
    m = len(training)
    print("indexed seconds", time.monotonic()-start, "parameters", sum(p.numel() for p in model.parameters()), flush=True)
    for epoch in range(begin, a.epochs):
        model.train()
        order = torch.randperm(m, generator=rng, device=device).cpu()
        sums = torch.zeros(3, device=device)
        for i, idx in enumerate(order.split(a.batch)):
            frac = (epoch+i*a.batch/m)/a.epochs
            lr = a.lr*(.04+.96*(.5+.5*math.cos(math.pi*frac)))*min(1., (1+epoch+i*a.batch/m)/3.)
            for group in opt.param_groups:
                group["lr"] = lr
            x, y, tags = training[idx]
            x, y = augment(x.float()/255, y)
            opt.zero_grad(set_to_none=True)
            err, geo, sem = loss(*model(x), y, tags)
            err.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 2.)
            opt.step()
            sums += len(idx)*torch.stack([err.detach(), geo, sem])
        means = (sums/m).tolist()
        modes = ["all", "front", "flat"] if epoch == 0 or (epoch+1)%5 == 0 or epoch == a.epochs-1 else ["all"]
        metrics = evaluate(model, validation, a.batch, modes)
        score = metrics["all"]["field_error"]
        if not all(math.isfinite(v) for v in [score, *means]):
            raise FloatingPointError("nonfinite training")
        seconds = elapsed+time.monotonic()-start
        rec = dict(format=FORMAT, config=cfg, state=model.state_dict(), epoch=epoch+1,
                   val=metrics, best=min(best, score), seconds=seconds)
        if score < best:
            best = score
            save_checkpoint(rec, a.out/"best.pt")
        save_checkpoint(dict(**rec, optimizer=opt.state_dict(), order=rng.get_state(), cpu=torch.random.get_rng_state(),
                  cuda=torch.cuda.get_rng_state() if device.type == "cuda" else None), a.out/"last.pt")
        print(json.dumps(dict(epoch=epoch+1, train=means, best=best, val=metrics, seconds=seconds,
                              peak=torch.cuda.max_memory_allocated() if device.type == "cuda" else 0)), flush=True)
        if a.stop_after == epoch+1:
            return
    export(a.out, cfg)


if __name__ == "__main__":
    main()
