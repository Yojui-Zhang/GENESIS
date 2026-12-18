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
from genesis_lite.gre.budget import AdaptiveStep, random_state, restore_random
from genesis_lite.gre.wear import BAND, FORMAT, CATEGORIES, LABELS, Block, WearField, load_model, records, labels
from genesis_lite.gre.wear import read_plane, augment, loss
from genesis_lite.io import atomic_bytes, save_checkpoint
from wear_samples import CACHE


class Maps:
    """Host index and at most one batch of read-ahead. GPU copies follow the sampler order."""

    def __init__(self, root: Path, rows: list[dict], n: int, device: torch.device, pool: ThreadPoolExecutor):
        self.root, self.rows, self.side = root, rows, n
        self.device, self.pool = device, pool
        self.tags = torch.tensor([labels(r) for r in rows])
        self.pending = None

    def __len__(self):
        return len(self.rows)

    def prefetch(self, idx: torch.Tensor):
        key = tuple(idx.tolist())
        if self.pending is not None:
            if self.pending[0] == key:
                return
            # A smaller OOM retry can invalidate the prediction about the next batch.
            self.pending = None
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

        tickets = [self.pool.submit(load, pair) for pair in enumerate(key)]
        self.pending = key, tickets, (images, targets, self.tags.index_select(0, idx))

    def __getitem__(self, idx: torch.Tensor):
        self.prefetch(idx)
        _, tickets, planes = self.pending
        self.pending = None
        for ticket in tickets:
            ticket.result()
        return tuple(buf.to(self.device, non_blocking=True) for buf in planes)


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
    p.add_argument("--micro-batch", type=int, help="examples per forward pass, accumulated to --batch")
    p.add_argument("--checkpoint-blocks", action="store_true", help="recompute residual block activations")
    p.add_argument("--precision", choices=("fp32", "fp16", "bf16"), default="fp32")
    p.add_argument("--save-every", type=int, default=100, help="durable snapshot interval in optimizer steps")
    p.add_argument("--stop-after-steps", type=int, help="stop at this absolute optimizer step")
    p.add_argument("--width", type=int, default=24)
    p.add_argument("--lr", type=float, default=.0018)
    p.add_argument("--limit", type=int)
    p.add_argument("--stop-after", type=int)
    p.add_argument("--device", default="cuda")
    p.add_argument("--resume", action="store_true")
    p.add_argument("--workers", type=int, default=4, choices=range(1, 9))
    a = p.parse_args(argv)
    if a.micro_batch is None:
        a.micro_batch = a.batch
    if not (0 < a.epochs <= 10000 and 1 <= a.batch <= 64 and .0 < a.lr <= .1 and
            1 <= a.micro_batch <= a.batch and a.save_every > 0 and
            (a.stop_after_steps is None or a.stop_after_steps > 0) and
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
    for block in model.modules():
        if isinstance(block, Block):
            block.recompute = a.checkpoint_blocks
    opt = torch.optim.AdamW(model.parameters(), lr=a.lr, weight_decay=.0002)
    step = AdaptiveStep(model, opt, a.micro_batch, a.precision)
    start = time.monotonic()
    rng = torch.Generator(device=device).manual_seed(a.seed+1)
    training = Maps(a.data, train[:a.limit], n, device, pool)
    validation = Maps(a.data, val[:a.limit], n, device, pool)
    m = len(training)
    batches = math.ceil(m/a.batch)
    if a.stop_after_steps and a.stop_after_steps > batches*a.epochs:
        raise ValueError("stop beyond run")
    policy = dict(precision=a.precision, checkpoint_blocks=a.checkpoint_blocks, device=device.type)
    print(json.dumps(dict(**cfg, policy=policy, micro=a.micro_batch)), flush=True)

    def objective(idx):
        x, y, tags = training[idx]
        end = offset + len(idx)
        if len(idx) == a.batch and end < m and updates+1 != a.stop_after_steps:
            training.prefetch(order[end:end+a.batch])
        x, y = augment(x.float()/255, y)
        return loss(*model(x), y, tags)

    best, elapsed, epoch, offset, updates = math.inf, 0., 0, 0, 0
    order = None
    sums = torch.zeros(3, device=device)
    metrics = {}

    def record():
        return dict(format=FORMAT, config=cfg, policy=policy, state=model.state_dict(),
                    epoch=epoch, val=metrics, best=best, steps=updates, seconds=elapsed+time.monotonic()-start)

    def snapshot():
        save_checkpoint(dict(**record(), optimizer=opt.state_dict(), order=rng.get_state(),
                             permutation=order, offset=offset, sums=sums, budget=step.state_dict(),
                             **random_state(device)), a.out/"last.pt")

    if a.resume:
        saved = torch.load(a.out/"last.pt", map_location="cpu", weights_only=True)
        default = dict(precision="fp32", checkpoint_blocks=False, device="cuda" if saved["cuda"] is not None else "cpu")
        if saved["format"] != FORMAT or saved["config"] != cfg or saved.get("policy", default) != policy:
            raise ValueError("resume config mismatch")
        model.load_state_dict(saved["state"])
        opt.load_state_dict(saved["optimizer"])
        best, epoch, elapsed = saved["best"], saved["epoch"], saved["seconds"]
        metrics = saved.get("val", {})
        if "budget" in saved:
            budget = saved["budget"]
            budget["micro"] = min(a.micro_batch, budget["micro"])
            step.load_state_dict(budget)
            order, offset = saved["permutation"], saved["offset"]
            sums.copy_(saved["sums"])
        updates = saved.get("steps", epoch*batches)
        if not (0 <= epoch <= a.epochs and 0 <= offset <= m and
                updates == epoch*batches+math.ceil(offset/a.batch) and
                ((offset == 0 and order is None) or
                 (epoch < a.epochs and offset > 0 and (offset == m or offset % a.batch == 0) and
                  order is not None and order.dtype == torch.long and torch.equal(order.sort().values, torch.arange(m))))):
            raise ValueError("invalid training cursor")
        if (a.stop_after_steps and a.stop_after_steps <= updates) or (a.stop_after and a.stop_after <= epoch):
            raise ValueError("stopping point already reached")
        rng.set_state(saved["order"])
        restore_random(saved, device)
        del saved
    else:
        a.out.mkdir(parents=True)
        snapshot()

    while epoch < a.epochs:
        model.train()
        if order is None:
            order = torch.randperm(m, generator=rng, device=device).cpu()
        while offset < m:
            idx = order[offset:offset+a.batch]
            progress = epoch+offset/m
            lr = a.lr*(.04+.96*(.5+.5*math.cos(math.pi*progress/a.epochs)))*min(1., (1+progress)/3.)
            for group in opt.param_groups:
                group["lr"] = lr
            try:
                sums += step(idx, objective)
            except torch.OutOfMemoryError as exc:
                # AdamW may already have modified parameters. Do not publish this state.
                raise torch.OutOfMemoryError("exhausted memory, use --resume from last.pt") from exc
            offset += len(idx)
            updates += 1
            if updates % a.save_every == 0 or updates == a.stop_after_steps:
                snapshot()
            if updates == a.stop_after_steps:
                return

        modes = ["all", "front", "flat"] if epoch == 0 or (epoch+1)%5 == 0 or epoch == a.epochs-1 else ["all"]
        while True:
            try:
                metrics = evaluate(model, validation, step.micro, modes)
                break
            except torch.OutOfMemoryError:
                pass
            step.shrink(len(validation), "validation")
        means = (sums/m).tolist()
        score = metrics["all"]["field_error"]
        if not all(math.isfinite(v) for v in [score, *means]):
            raise FloatingPointError("nonfinite training")
        epoch += 1
        offset, order = 0, None
        sums.zero_()
        if score < best:
            best = score
            save_checkpoint(record(), a.out/"best.pt")
        snapshot()
        print(json.dumps(dict(epoch=epoch, train=means, best=best, val=metrics, seconds=elapsed+time.monotonic()-start,
                              steps=updates, **step.state_dict(),
                              peak=torch.cuda.max_memory_allocated() if device.type == "cuda" else 0)), flush=True)
        if a.stop_after == epoch:
            return
    export(a.out, cfg)


if __name__ == "__main__":
    main()
