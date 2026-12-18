"""Learn local correction and a separate improvement predictor using scan labels."""
from __future__ import annotations

import argparse
import json
import random
import shutil
import time
from pathlib import Path

import torch
from torch.nn import functional as F

from genesis_lite.gre.data import digest
from genesis_lite.gre.layers.feedback import (
    FEEDBACK, FEATURES, VOXELS, Batch, Feedback, combine, error, examples, load_feedback,
    messages, rotations,
)
from genesis_lite.gre.layers.model import BLOCK, CellNet, load_cell
from genesis_lite.io import atomic_bytes, save_checkpoint


def export(root: Path, base: Path, cfg: dict) -> None:
    manifest=json.loads((base/'manifest.json').read_text())
    if digest(base/'cells.onnx')!=manifest['files']['cells.onnx']:
        raise ValueError('base graph checksum mismatch')
    shutil.copyfile(base/'cells.onnx',root/'cells.onnx')
    net=load_feedback(root/'best.pt')
    graph=root/'feedback.onnx'
    inputs=[torch.zeros(BLOCK,m) for m in (64,VOXELS,VOXELS,27*FEATURES)]
    torch.onnx.export(net,tuple(inputs),graph,input_names=['patches','initial','field','context'],
                      output_names=['proposal','quality'],opset_version=17,dynamo=False)
    manifest.update(feedback=FEEDBACK,feedback_config=cfg)
    manifest['files']={'cells.onnx':manifest['files']['cells.onnx'],
                       'feedback.onnx':digest(graph),'best.pt':digest(root/'best.pt')}
    atomic_bytes(root/'manifest.json',json.dumps(manifest,indent=2).encode())


def rollout(net: Feedback, base: CellNet, batch: Batch, steps: int,
            training: bool) -> torch.Tensor:
    x,y,adj=batch.x,batch.truth,batch.adj
    with torch.no_grad():
        initial=base(x)
        state=initial
        last=error(state,y)
    trace=[last.mean()]
    for _ in range(steps):
        proposal,quality=net(x,initial,state,messages(state,adj))
        objective=error(proposal,y)
        if training:
            # Training on the model's own previous output avoids teacher forcing.
            # No gradient through earlier iterations. The critic has a detached trunk.
            before=torch.log1p(100*last)
            after=torch.log1p(100*objective.detach())
            labels=torch.stack([before,(before-after)*4],dim=1)
            loss=objective.mean()+.15*(objective-last).relu().mean()
            loss=loss+.01*F.smooth_l1_loss(quality,labels,beta=.05)
            (loss/steps).backward()
        state=proposal.detach()
        last=objective.detach()
        trace.append(last.mean())
    return torch.stack(trace)


def main() -> None:
    p=argparse.ArgumentParser()
    p.add_argument('root',type=Path)
    p.add_argument('base',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--epochs',type=int,default=60)
    p.add_argument('--seed',type=int,default=17)
    p.add_argument('--device',default='cuda')
    p.add_argument('--resume',action='store_true')
    p.add_argument('--stop-after',type=int)
    args=p.parse_args()
    if args.epochs<=0 or args.stop_after is not None and not (1<=args.stop_after<args.epochs):
        p.error('invalid epochs')
    torch.manual_seed(args.seed)
    rng=random.Random(args.seed)
    dev=torch.device(args.device)
    torch.use_deterministic_algorithms(True)
    if dev.type=='cuda':
        torch.cuda.set_device(dev.index or 0)
    if not args.resume:
        args.out.mkdir(parents=True)
    prior=load_cell(args.base/'best.pt').to(dev)
    cfg=dict(seed=args.seed,device=args.device,epochs=args.epochs,format=FEEDBACK,
             prior=digest(args.base/'best.pt'),data=digest(args.root/'manifest.json'))
    meta=json.loads((args.base/'manifest.json').read_text())
    if meta['files']['best.pt']!=cfg['prior'] or meta['config']['data']!=cfg['data']:
        raise ValueError('unexpected base weights or data')
    net=Feedback().to(dev)
    opt=torch.optim.AdamW(net.parameters(),lr=.0015)
    schedule=torch.optim.lr_scheduler.CosineAnnealingLR(opt,args.epochs,eta_min=.00005)
    best,first=float('inf'),1
    if args.resume:
        state=torch.load(args.out/'last.pt',map_location='cpu',weights_only=True)
        if state['config']!=cfg:
            raise ValueError('incompatible resume')
        net.load_state_dict(state['state'])
        opt.load_state_dict(state['opt'])
        schedule.load_state_dict(state['lr'])
        rng.setstate(state['rng'])
        best,first=state['best'],state['epoch']+1
    train=examples(args.root,'train',args.device)
    val=examples(args.root,'val',args.device)
    transforms=rotations(args.device)
    print('train',len(train),'val',len(val),'parameters',sum(t.numel() for t in net.parameters()),flush=True)
    start=time.monotonic()
    for epoch in range(first,(args.stop_after or args.epochs)+1):
        net.train()
        # Permute a canonical order so that a restart at an epoch boundary is identical.
        order=rng.sample(range(len(train)),len(train))
        scores=[]
        for idx in range(0,len(order),4):
            batch=combine([train[i].rotated(transforms,rng.randrange(48)) for i in order[idx:idx+4]])
            opt.zero_grad(set_to_none=True)
            steps=rng.choice([1,2,3,4]) if epoch>2 else 1
            trace=rollout(net,prior,batch,steps,True)
            torch.nn.utils.clip_grad_norm_(net.parameters(),1.)
            opt.step()
            scores.append(trace[-1])
        schedule.step()
        net.eval()
        with torch.inference_mode():
            means=torch.stack([rollout(net,prior,b,8,False) for b in val]).mean(0)
            if not torch.isfinite(means).all():
                raise FloatingPointError('non-finite validation')
            score=means[[1,2,4,8]].mean().item()
        current=dict(epoch=epoch,train=torch.stack(scores).mean().item(),val=score,
                     trace=means.tolist(),seconds=time.monotonic()-start,
                     peak=torch.cuda.max_memory_allocated(dev) if dev.type=='cuda' else 0)
        print(json.dumps(current),flush=True)
        if score<best:
            best=score
            save_checkpoint(dict(format=FEEDBACK,hidden=net.hidden,state=net.state_dict(),config=cfg,
                      score=score,epoch=epoch),args.out/'best.pt')
        if epoch%5==0 or epoch in (args.epochs,args.stop_after):
            save_checkpoint(dict(config=cfg,epoch=epoch,state=net.state_dict(),opt=opt.state_dict(),
                      lr=schedule.state_dict(),rng=rng.getstate(),best=best),args.out/'last.pt')
    if not args.stop_after:
        export(args.out,args.base,cfg)


if __name__=='__main__':
    main()
