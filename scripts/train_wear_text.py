"""Small bilingual tagger trained on explicit synthetic supervision. Not an open language benchmark."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import time

import torch
from torch.nn import functional as F

from genesis_lite.gre.data import digest
from genesis_lite.gre.wear_text import FORMAT, WORDS, LENGTH, Tagger, load_model, synthesize, vocabulary
from genesis_lite.io import atomic_bytes, save_checkpoint


def dataset(source, config, count, seed, device):
    x, y = synthesize(source, config, count, seed)
    return torch.from_numpy(x.astype("int32")).to(device), torch.from_numpy(y).to(device)


def losses(out, x, y, cfg):
    k, m = len(cfg["items"])+1, len(cfg["colors"])+1
    item, color = out[:, :, :k], out[:, :, k:k+m]
    flags = out[:, :, k+m:]
    inside = (y[:, :, 0] > 0).float()
    scale = inside.sum().clamp_min(1.)
    def ce(logit, truth):
        return F.cross_entropy(logit.transpose(1, 2), truth.long(), reduction="none")
    visible = (x > 0).float()
    loss = (ce(item, y[:, :, 0])*(1+inside*1.5)*visible).sum()/visible.sum().clamp_min(1.)
    loss = loss + .7*(ce(color, y[:, :, 1])*inside).sum()/scale
    pred = F.binary_cross_entropy_with_logits(flags, y[:, :, 2:].float(), reduction="none")
    loss = loss+((pred[:, :, 0]+pred[:, :, 1:].mean(2)*3)*inside).sum()/scale
    with torch.no_grad():
        errors = ((item.argmax(-1) != y[:, :, 0]) & (x > 0))
        mixed = (color.argmax(-1) != y[:, :, 1]) | ((flags > 0) != y[:, :, 2:].bool()).any(2)
        bad = errors | (inside.bool() & mixed)
        exact = (~bad.any(1)).float().mean()
    return loss, exact


def export(folder):
    model, cfg = load_model(folder/"best.pt")
    tmp = folder/"text.partial"
    out = folder/"outfit_text.onnx"
    torch.onnx.export(model, torch.zeros(1, LENGTH), tmp, input_names=["chars"], output_names=["tags"],
                      opset_version=17, dynamo=False)
    tmp.replace(out)
    info = dict(format=FORMAT, config=cfg, weights=digest(folder/"best.pt"), files={out.name: digest(out)},
                parameters=sum(p.numel() for p in model.parameters()))
    atomic_bytes(folder/"manifest.json", json.dumps(info, indent=2, ensure_ascii=False).encode())


def main():
    p = argparse.ArgumentParser()
    p.add_argument("out", type=Path)
    p.add_argument("--words", type=Path, default=WORDS)
    p.add_argument("--seed", type=int, default=17)
    p.add_argument("--samples", type=int, default=50000)
    p.add_argument("--epochs", type=int, default=22)
    p.add_argument("--batch", type=int, default=96)
    p.add_argument("--width", type=int, default=64)
    p.add_argument("--device", default="cuda")
    p.add_argument("--resume", action="store_true")
    a = p.parse_args()
    if (not 1 <= a.epochs <= 500 or not 1 <= a.batch <= 512 or not 16 <= a.width <= 256 or
            not 256 <= a.samples <= 500000):
        p.error("invalid training budget")
    torch.manual_seed(a.seed)
    torch.use_deterministic_algorithms(True)
    start = time.monotonic()
    source, cfg = vocabulary(a.words)
    cfg.update(seed=a.seed, epochs=a.epochs, batch=a.batch, width=a.width, count=a.samples,
               words=digest(a.words), supervision="generated-phrases-v1")
    device = torch.device(a.device)
    gen = torch.Generator(device=device).manual_seed(a.seed+1)
    model = Tagger(cfg).to(device)
    opt = torch.optim.AdamW(model.parameters(), lr=.0022, weight_decay=.0005)
    best, begin, elapsed = math.inf, 0, 0.
    if a.resume:
        old = torch.load(a.out/"last.pt", map_location="cpu", weights_only=True)
        if old["config"] != cfg:
            raise ValueError("config mismatch")
        model.load_state_dict(old["state"])
        opt.load_state_dict(old["optimizer"])
        gen.set_state(old["order"])
        best, begin, elapsed = old["best"], old["epoch"], old["seconds"]
    else:
        a.out.mkdir(parents=True)
    x, y = dataset(source, cfg, a.samples, a.seed, device)
    vx, vy = dataset(source, cfg, min(a.samples, 2048), a.seed+32067, device)
    print("parameters", sum(p.numel() for p in model.parameters()), flush=True)
    for epoch in range(begin, a.epochs):
        model.train()
        sums = torch.zeros(2, device=device)
        for i, idx in enumerate(torch.randperm(len(x), device=device, generator=gen).split(a.batch)):
            frac = (epoch+i*a.batch/len(x))/a.epochs
            lr = .0022*(.04+.96*(.5+.5*math.cos(math.pi*frac)))*min(1., .2+frac*25)
            for group in opt.param_groups:
                group["lr"] = lr
            xx, yy = x.index_select(0, idx), y.index_select(0, idx)
            opt.zero_grad(set_to_none=True)
            err, exact = losses(model(xx), xx, yy, cfg)
            err.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.)
            opt.step()
            sums += len(idx)*torch.stack([err.detach(), exact])
        model.eval()
        with torch.inference_mode():
            values = torch.stack([torch.stack(losses(model(xx), xx, yy, cfg))*len(xx)
                                  for xx, yy in zip(vx.split(a.batch), vy.split(a.batch))]).sum(0)/len(vx)
        score = values[0].item()
        if not math.isfinite(score):
            raise FloatingPointError("nonfinite validation")
        data = dict(format=FORMAT, config=cfg, epoch=epoch+1, train=(sums/len(x)).tolist(),
                    val=values.tolist(), best=min(best, score), seconds=elapsed+time.monotonic()-start,
                    peak=torch.cuda.max_memory_allocated() if device.type == "cuda" else 0)
        print(json.dumps({k: v for k, v in data.items() if k != "config"}), flush=True)
        data["state"] = model.state_dict()
        if score < best:
            save_checkpoint(data, a.out/"best.pt")
            best = score
        save_checkpoint(dict(**data, order=gen.get_state(), optimizer=opt.state_dict()), a.out/"last.pt")
    export(a.out)


if __name__ == "__main__":
    main()
