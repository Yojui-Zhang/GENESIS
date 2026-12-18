"""Fit a decoder for quantized distances, using only training-split measured GSO labels."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import random
import time

import torch
from torch.nn import functional as F

from genesis_lite.gre.data import digest
from genesis_lite.gre.layers.grid import DX, RES
from genesis_lite.gre.layers.restore import RESTORE, Restorer, distance_loss, load_restorer, pairs
from genesis_lite.io import atomic_bytes, save_checkpoint


def distort(x: torch.Tensor, rng: random.Random) -> torch.Tensor:
    # Broad and local deviations simulate uncertainty at the quantized interface.
    amplitude = rng.uniform(0.,.28)
    noise = torch.randn(len(x),1,8,8,8,device=x.device)
    noise = F.interpolate(noise,size=(RES,)*3,mode='trilinear',align_corners=True)
    d = (x/DX).clamp(-3.45,3.45)
    return DX*(d*rng.uniform(.8,1.12)+amplitude*(noise+.55*torch.randn_like(x)))


def export(out: Path,config: dict) -> None:
    model=load_restorer(out/'best.pt')
    path = out/'restore.onnx'
    tmp = out/'restore.partial'
    torch.onnx.export(model,torch.zeros(1,1,RES,RES,RES),tmp,opset_version=17,
                      input_names=['sampled'],output_names=['restored'],dynamo=False)
    tmp.replace(path)
    data=dict(format=RESTORE,config=config,side=RES,
              files={f.name:digest(f) for f in [path,out/'best.pt']})
    atomic_bytes(out/'manifest.json',json.dumps(data,indent=2).encode())


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--epochs',type=int,default=120)
    p.add_argument('--seed',type=int,default=17)
    p.add_argument('--device',default='cuda')
    p.add_argument('--resume',action='store_true')
    p.add_argument('--stop-after',type=int)
    a=p.parse_args()
    if a.epochs<1 or a.stop_after is not None and not 0<a.stop_after<a.epochs:
        p.error('invalid epoch selection')
    rng=random.Random(a.seed)
    torch.manual_seed(a.seed)
    torch.use_deterministic_algorithms(True)
    dev=torch.device(a.device)
    if dev.type=='cuda':
        torch.cuda.set_device(dev.index or 0)
    model=Restorer().to(dev)
    opt=torch.optim.AdamW(model.parameters(),lr=.002)
    schedule=torch.optim.lr_scheduler.CosineAnnealingLR(opt,a.epochs,eta_min=.00004)
    cfg=dict(format=RESTORE,device=a.device,epochs=a.epochs,seed=a.seed,data=digest(a.root/'manifest.json'))
    first,best=1,float('inf')
    if a.resume:
        state=torch.load(a.out/'last.pt',map_location='cpu',weights_only=True)
        if state['config']!=cfg:
            raise ValueError('restore run configuration changed')
        model.load_state_dict(state['state'])
        opt.load_state_dict(state['opt'])
        schedule.load_state_dict(state['schedule'])
        first,best=state['epoch']+1,state['best']
        rng.setstate(state['rng'])
        torch.set_rng_state(state['cpu_rng'])
        if dev.type=='cuda':
            torch.cuda.set_rng_state(state['gpu_rng'],device=dev)
        if a.stop_after and a.stop_after<first:
            p.error('invalid stopping epoch')
    else:
        a.out.mkdir(parents=True)
    x,y=pairs(a.root,'train',a.device)
    val,truth=pairs(a.root,'val',a.device)
    print('parameters',sum(t.numel() for t in model.parameters()),'raw',distance_loss(val,truth).item(),flush=True)
    start=time.monotonic()
    for epoch in range(first,(a.stop_after or a.epochs)+1):
        model.train()
        scores=[]
        for ids in torch.randperm(len(x),device=dev).split(12):
            perm=[0,1]+rng.sample([2,3,4],3)
            flips=[d for d in (2,3,4) if rng.randrange(2)]
            inp,target=[a0[ids].permute(perm).flip(flips) for a0 in (x,y)]
            opt.zero_grad(set_to_none=True)
            loss=distance_loss(model(distort(inp,rng)),target)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(),1.)
            opt.step()
            scores.append(loss.detach()*len(ids))
        schedule.step()
        model.eval()
        with torch.inference_mode():
            check=distance_loss(model(val),truth)
            if not torch.isfinite(check):
                raise FloatingPointError('non-finite validation')
            score=check.item()
        print(epoch,torch.stack(scores).sum().item()/len(x),score,round(time.monotonic()-start,2),
              torch.cuda.max_memory_allocated(dev) if dev.type=='cuda' else 0,flush=True)
        if score<best:
            best=score
            save_checkpoint(dict(format=RESTORE,config=cfg,state=model.state_dict(),width=model.width,
                      epoch=epoch,score=score),a.out/'best.pt')
        if epoch%5==0 or epoch in (a.stop_after,a.epochs):
            save_checkpoint(dict(config=cfg,state=model.state_dict(),epoch=epoch,best=best,
                      opt=opt.state_dict(),schedule=schedule.state_dict(),rng=rng.getstate(),
                      cpu_rng=torch.get_rng_state(),
                      gpu_rng=torch.cuda.get_rng_state(dev) if dev.type=='cuda' else None),
                 a.out/'last.pt')
    if not a.stop_after:
        export(a.out,cfg)


if __name__=='__main__':
    main()
