"""Train a recurrent field correction from measured and explicitly degraded training assets."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import random
import time

import torch
from torch.nn import functional as F

from genesis_lite.gre.data import digest
from genesis_lite.gre.layers.forms import augment
from genesis_lite.gre.layers.global_forms import DX, fine_batch, load_shape_codec
from genesis_lite.gre.layers.repair import (REPAIR, FieldRepair, load_repair, normals_loss, protect, repair_loss)
from genesis_lite.gre.layers.subsets import selection
from genesis_lite.io import atomic_bytes
from train_layers import save


@torch.no_grad()
def codes(net, fields: torch.Tensor) -> torch.Tensor:
    return torch.cat([net.encode(batch) for batch in fields.split(16)])


@torch.no_grad()
def degrade(net, z: torch.Tensor, y: torch.Tensor, rng: random.Random) -> torch.Tensor:
    mode = rng.random()
    if mode < .15:
        return protect(y)
    if mode < .8:
        latent = z + rng.uniform(0., .17)*torch.randn_like(z)
        x = net.decode(latent)
        # Include confident examples where only one end of the shape is damaged.
        if rng.random() < .25:
            blend = F.interpolate(torch.rand(len(y),1,3,3,3,device=y.device),
                                  size=(64,)*3, mode="trilinear", align_corners=True)
            x = torch.lerp(x, y, ((blend-.35)*4).clamp(0,1))
    else:
        x = F.avg_pool3d(y,3,1,1,count_include_pad=False)
        noise = F.interpolate(torch.randn(len(y),1,8,8,8,device=y.device),
                              size=(64,)*3, mode="trilinear", align_corners=True)
        x = x + DX*rng.uniform(.15,.55)*noise
    return protect(x + DX*rng.uniform(-.52,.25))


@torch.inference_mode()
def check(model: FieldRepair, source: torch.Tensor, target: torch.Tensor) -> tuple[float, list[float]]:
    model.eval()
    scores = []
    for x, y in zip(source.split(8), target.split(8)):
        state = x
        series = []
        w = (1-y.abs()/(2*DX)).clamp_min(0)
        for step in range(5):
            error = (w*(state-y).abs()).flatten(1).sum(1)/(DX*w.flatten(1).sum(1).clamp_min(1))
            series.append(error)
            if step<4:
                state,_ = model(x,state)
        scores.append(torch.stack(series,1))
    metrics = torch.cat(scores).mean(0).tolist()
    return sum(metrics[1:])/4, metrics


def export(folder: Path) -> None:
    model = load_repair(folder/"best.pt")
    x = torch.zeros(1,1,64,64,64)
    file = folder/"repair.onnx"
    staging = folder/"model.partial"
    torch.onnx.export(model,(x,x),staging,input_names=["anchor","state"],output_names=["proposal","cost"],
                      opset_version=17,dynamo=False)
    staging.replace(file)
    info = torch.load(folder/"best.pt",map_location="cpu",weights_only=True)
    data = dict(format=REPAIR,config=info["config"],side=64,
                files={p.name:digest(p) for p in (folder/"best.pt",file)})
    atomic_bytes(folder/"manifest.json", json.dumps(data,indent=2).encode())


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("out", type=Path)
    p.add_argument("--root", type=Path, default=Path("workspace/p2"))
    p.add_argument("--codec", type=Path, default=Path("workspace/p2/metric/globalcodec17/best.pt"))
    p.add_argument("--seed", type=int, default=17)
    p.add_argument("--device", default="cuda")
    p.add_argument("--epochs", type=int, default=80)
    p.add_argument("--batch", type=int, default=10)
    p.add_argument("--width", type=int, default=16)
    p.add_argument("--resume", action="store_true")
    p.add_argument("--stop-after", type=int)
    a = p.parse_args()
    if (not 1<=a.epochs or not 1<=a.batch<=64 or not 8<=a.width<=64 or
            a.stop_after is not None and not 0<a.stop_after<a.epochs):
        p.error("invalid training budget")
    torch.manual_seed(a.seed)
    rng = random.Random(a.seed)
    torch.use_deterministic_algorithms(True)
    device = torch.device(a.device)
    if device.type=="cuda":
        torch.cuda.set_device(device.index or 0)
    high, root = a.root/"fields64", a.root/"form_data"
    train = fine_batch(root,high,"train",device)
    val = fine_batch(root,high,"val",device)
    clean = selection(root,a.root/"reference/results.json","clean")
    train = train[clean]
    codec = load_shape_codec(a.codec).to(device).requires_grad_(False)
    cfg = dict(format=REPAIR, data=digest(root/"manifest.json"), fine=digest(high/"manifest.json"),
               width=a.width, epochs=a.epochs, batch=a.batch, device=a.device, seed=a.seed,
               clean=clean, codec=digest(a.codec))
    source = torch.load(a.codec, map_location="cpu", weights_only=True)["config"]
    if any(source[key]!=cfg[key] for key in ("data","fine")):
        raise ValueError("different codec training data")
    z = codes(codec,train)
    reference = protect(val)
    reconstructed = protect(torch.cat([codec.decode(b) for b in codes(codec,val).split(8)]))
    model = FieldRepair(a.width).to(device)
    print("train",len(train),"val",len(reference),"parameters",sum(p.numel() for p in model.parameters()),flush=True)
    opt = torch.optim.AdamW(model.parameters(),lr=.0014)
    lr = torch.optim.lr_scheduler.CosineAnnealingLR(opt,a.epochs,eta_min=.00008)
    first, best = 1, float("inf")
    if a.resume:
        item=torch.load(a.out/"last.pt",map_location="cpu",weights_only=True)
        if item["config"]!=cfg:
            raise ValueError("changed training inputs")
        first, best = item["epoch"]+1, item["best"]
        model.load_state_dict(item["state"])
        opt.load_state_dict(item["opt"])
        lr.load_state_dict(item["lr"])
        rng.setstate(item["rng"])
        torch.set_rng_state(item["cpu_rng"])
        if device.type=="cuda":
            torch.cuda.set_rng_state(item["gpu_rng"],device=device)
        if a.stop_after and a.stop_after < first:
            p.error("stop-before-resume")
    else:
        a.out.mkdir(parents=True)
    start = time.monotonic()
    for epoch in range(first, (a.stop_after or a.epochs)+1):
        model.train()
        total = []
        for idx in torch.randperm(len(z),device=device).split(a.batch):
            original = train[idx]
            x = degrade(codec,z[idx],original,rng)
            op = rng.randrange(8)
            x, target = augment(x,op), augment(protect(original),op)
            state = x
            with torch.no_grad():
                for _ in range(rng.choice((0,0,0,1,1,2,3))):
                    state = model(x,state)[0]
            opt.zero_grad(set_to_none=True)
            pred, cost = model(x,state)
            loss = repair_loss(pred,cost,state,target)
            normal, eikonal = normals_loss(pred,target)
            loss = loss + .22*normal + .18*eikonal
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(),1.,error_if_nonfinite=True)
            opt.step()
            total.append(loss.detach()*len(idx))
        lr.step()
        error, trend = check(model,reconstructed,reference)
        drift, correct = check(model,reference,reference)
        score = error + drift
        if not 0 <= score < float("inf"):
            raise FloatingPointError("invalid validation result")
        print(json.dumps(dict(epoch=epoch,loss=float(torch.stack(total).sum()/len(z)),score=score,
                              restored=trend,identity=correct,seconds=time.monotonic()-start,
                              peak=torch.cuda.max_memory_allocated(device) if device.type=="cuda" else 0)),flush=True)
        if score < best:
            best = score
            save(dict(format=REPAIR, config=cfg, epoch=epoch, state=model.state_dict(), score=score),
                 a.out/"best.pt")
        if epoch%5==0 or epoch in (a.stop_after,a.epochs):
            save(dict(config=cfg, epoch=epoch, state=model.state_dict(), best=best,opt=opt.state_dict(),
                      lr=lr.state_dict(),rng=rng.getstate(),cpu_rng=torch.get_rng_state(),
                      gpu_rng=torch.cuda.get_rng_state(device) if device.type=="cuda" else None),
                 a.out/"last.pt")
    if not a.stop_after:
        export(a.out)


if __name__=="__main__":
    main()
