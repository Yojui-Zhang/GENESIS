"""Train a compressed outline prior on training-only garment silhouettes, then export on CPU."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import math
from pathlib import Path
import time

import numpy as np
import torch

from genesis_lite.gre.data import digest
from genesis_lite.gre.wear import LABELS, read_plane, labels, records
from genesis_lite.gre.wear_flow import FORMAT, OutlineFlow, encode_outline, load, match
from genesis_lite.io import atomic_bytes, save_checkpoint
from wear_samples import CACHE


def outlines(data, rows, n):
    def get(row):
        raw = read_plane(data/(row["id"]+".img"), row["hashes"]["img"], (3, n, n))
        return encode_outline(raw)
    with ThreadPoolExecutor(4) as pool:
        return torch.from_numpy(np.stack(list(pool.map(get, rows))))


def export(folder):
    model, decoder, cfg = load(folder/"best.pt")
    z = torch.zeros(1, cfg["dim"])
    inputs = dict(outline_flow=(model, (z, torch.zeros(1), torch.zeros(1, len(LABELS))), ["z", "t", "labels"], "velocity"),
                  outline_decode=(decoder, (z,), ["z"], "views"))
    files = {}
    for key, (graph, args, names, result) in inputs.items():
        stage = folder/(key+".partial")
        path = folder/(key+".onnx")
        torch.onnx.export(graph, args, stage, input_names=names, output_names=[result], opset_version=17, dynamo=False)
        stage.replace(path)
        files[path.name] = digest(path)
    info = dict(format=FORMAT, config=cfg, weights=digest(folder/"best.pt"), files=files,
                parameters=sum(p.numel() for p in model.parameters()),
                basis_elements=sum(v.numel() for v in decoder.buffers()))
    atomic_bytes(folder/"manifest.json", json.dumps(info, indent=2).encode())


def main():
    p = argparse.ArgumentParser()
    p.add_argument("out", type=Path)
    p.add_argument("--data", type=Path, default=CACHE)
    p.add_argument("--seed", type=int, default=17)
    p.add_argument("--dim", type=int, default=96, choices=[32, 64, 96, 128, 192])
    p.add_argument("--width", type=int, default=192, choices=[128, 192, 256])
    p.add_argument("--epochs", type=int, default=450)
    p.add_argument("--batch", type=int, default=192)
    p.add_argument("--device", default="cpu")
    p.add_argument("--threads", type=int, default=3)
    p.add_argument("--resume", action="store_true")
    p.add_argument("--stop-after", type=int)
    a = p.parse_args()
    if not (0 < a.epochs <= 5000 and 1 <= a.batch <= 1024 and 1 <= a.threads <= 64 and
            (a.stop_after is None or 0 < a.stop_after < a.epochs)):
        p.error("unsupported training budget")
    start = time.monotonic()
    torch.set_num_threads(a.threads)
    torch.manual_seed(a.seed)
    torch.use_deterministic_algorithms(True)
    device = torch.device(a.device)
    gen = torch.Generator(device=device).manual_seed(a.seed+2)
    n, train = records(a.data, "train")
    _, val = records(a.data, "val")
    cfg = dict(format=FORMAT, labels=LABELS, data=digest(a.data/"index.json"), side=n, seed=a.seed, width=a.width,
               train=len(train), validation=len(val), dim=a.dim, epochs=a.epochs, batch=a.batch)
    print(json.dumps(cfg), flush=True)
    if not a.resume:
        a.out.mkdir(parents=True)
    x = outlines(a.data, train, n)
    y = outlines(a.data, val, n)
    tags = torch.tensor([labels(r) for r in train], device=device)
    valtags = torch.tensor([labels(r) for r in val], device=device)
    model = OutlineFlow(a.width, a.dim).to(device)
    opt = torch.optim.AdamW(model.parameters(), lr=.0006, weight_decay=.001)
    best, begin, elapsed = math.inf, 0, 0.
    if a.resume:
        last = torch.load(a.out/"last.pt", map_location="cpu", weights_only=True)
        if last["config"] != cfg:
            raise ValueError("incompatible resume config")
        model.load_state_dict(last["state"])
        opt.load_state_dict(last["optimizer"])
        best, begin, elapsed = last["best"], last["epoch"], last["seconds"]
        gen.set_state(last["order"])
        mean, basis = last["mean"], last["basis"]
    else:
        mean = x.mean(0)
        _, sigma, vectors = torch.pca_lowrank(x-mean, q=a.dim+16, niter=4, center=False)
        basis = (vectors[:, :a.dim]*(sigma[:a.dim]/math.sqrt(len(x)-1)).clamp_min(1.e-6)).T.contiguous()
    pinv = (basis/basis.square().sum(1, keepdim=True)).T
    z, zv = (x-mean)@pinv, (y-mean)@pinv
    print("PCA RMSE", *(float(((t@basis+mean-data).square().mean()).sqrt()) for t, data in [(z, x), (zv, y)]), flush=True)
    z, zv = z.to(device), zv.to(device)
    del x, y
    for epoch in range(begin, a.epochs):
        model.train()
        lr = .0006*(.03+.97*(.5+.5*math.cos(math.pi*epoch/a.epochs)))*min(1, (epoch+1)/10)
        for g in opt.param_groups:
            g["lr"] = lr
        values = torch.zeros((), device=device)
        for idx in torch.randperm(len(z), device=device, generator=gen).split(a.batch):
            opt.zero_grad(set_to_none=True)
            loss = match(model, z[idx], tags[idx], gen, True)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 2.)
            opt.step()
            values += len(idx)*loss.detach()
        model.eval()
        with torch.inference_mode():
            test = torch.Generator(device=device).manual_seed(1069)
            score = torch.stack([match(model, zv, valtags, test, False) for _ in range(5)]).mean().item()
        if not math.isfinite(score):
            raise FloatingPointError("nonfinite validation")
        seconds = elapsed+time.monotonic()-start
        ckpt = dict(format=FORMAT, config=cfg, state=model.state_dict(), epoch=epoch+1, best=min(score, best),
                    mean=mean, basis=basis, seconds=seconds)
        if score < best:
            save_checkpoint(ckpt, a.out/"best.pt")
            best = score
        if (epoch+1) % 10 == 0 or epoch == 0 or epoch+1 in (a.epochs, a.stop_after):
            save_checkpoint(dict(**ckpt, order=gen.get_state(), optimizer=opt.state_dict()), a.out/"last.pt")
            print(json.dumps(dict(epoch=epoch+1, train=float(values/len(z)), val=score,
                                  best=best, seconds=seconds)), flush=True)
        if epoch+1 == a.stop_after:
            return
    export(a.out)


if __name__ == "__main__":
    main()
