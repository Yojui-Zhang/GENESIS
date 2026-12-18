"""Train and export sparse cell predictions. No depth or test surfaces in the model inputs."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import time

import torch
from torch import nn

from genesis_lite.gre.data import digest
from genesis_lite.gre.layers.grid import FORMAT, PATCH, WIDTH, FACTOR, BAND, RES
from genesis_lite.gre.layers.model import BLOCK, CellNet, load_cell, objectives, symmetries
from genesis_lite.gre.layers.samples import cell_samples
from genesis_lite.io import atomic_bytes


def save(payload: dict, destination: Path) -> None:
    temp = destination.with_suffix('.partial')
    torch.save(payload, temp)
    temp.replace(destination)


@torch.inference_mode()
def validation(net: nn.Module, data: tuple[torch.Tensor, torch.Tensor], batch: int) -> float:
    net.eval()
    scores = []
    for x, y in zip(data[0].split(batch), data[1].split(batch)):
        scores.append(len(x)*objectives(net(x), y, 1.))
    value = torch.stack(scores).sum()/len(data[0])
    if not torch.isfinite(value):
        raise FloatingPointError('nonfinite validation')
    return value.item()


def export(root: Path, config: dict) -> None:
    weights = root/'best.pt'
    net = load_cell(weights)
    graph = root/'cells.onnx'
    temp = root/'cells.partial'
    torch.onnx.export(net, torch.zeros(BLOCK,PATCH**3), temp, input_names=['patches'],
                      output_names=['distances'], opset_version=17, dynamo=False)
    temp.replace(graph)
    meta = dict(format=FORMAT, config=config, block=BLOCK, side=RES, factor=FACTOR, band=BAND,
                files={graph.name:digest(graph),weights.name:digest(weights)})
    atomic_bytes(root/'manifest.json',json.dumps(meta,indent=2).encode())


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--device',default='cuda')
    p.add_argument('--seed',type=int,default=17)
    p.add_argument('--epochs',type=int,default=100)
    p.add_argument('--hidden',type=int,default=192)
    p.add_argument('--batch',type=int,default=4096)
    p.add_argument('--extrema',type=float,default=1.,choices=[0.,1.])
    p.add_argument('--complement',type=float,default=0.,
                   help='Probability of exchanging material and void in a local patch')
    p.add_argument('--resume',action='store_true')
    p.add_argument('--stop-after',type=int)
    args = p.parse_args()
    if (args.epochs < 1 or not 1 <= args.batch <= 32768 or not 0 <= args.complement <= .5 or
            args.stop_after is not None and not 0 < args.stop_after < args.epochs):
        p.error('invalid training budget')
    torch.manual_seed(args.seed)
    dev = torch.device(args.device)
    if dev.type == 'cuda':
        torch.cuda.set_device(dev.index or 0)
    torch.use_deterministic_algorithms(True)
    settings = dict(format=FORMAT,seed=args.seed,device=args.device,hidden=args.hidden,batch=args.batch,
                    epochs=args.epochs,extrema=args.extrema,data=digest(args.root/'manifest.json'))
    if args.complement:
        settings['complement'] = args.complement
    if not args.resume:
        args.out.mkdir(parents=True)
    net = CellNet(args.hidden).to(dev)
    optimizer = torch.optim.AdamW(net.parameters(),lr=.002)
    schedule = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer,args.epochs,eta_min=.000075)
    first, best, history = 1, float('inf'), []
    if args.resume:
        state = torch.load(args.out/'last.pt',map_location='cpu',weights_only=True)
        if settings != state['config']:
            raise ValueError('resume configuration or dataset changed')
        net.load_state_dict(state['state'])
        optimizer.load_state_dict(state['optim'])
        schedule.load_state_dict(state['lr'])
        torch.set_rng_state(state['cpu_rng'])
        if dev.type == 'cuda':
            torch.cuda.set_rng_state(state['cuda_rng'], device=dev)
        first, best, history = state['epoch']+1, state['best'], state['history']
        if args.stop_after and args.stop_after < first:
            p.error('stop-after must follow the last saved epoch')
    train = cell_samples(args.root, 'train', args.device)
    val = cell_samples(args.root, 'val', args.device)
    perm = [torch.as_tensor(symmetries(n),device=dev) for n in (PATCH, WIDTH)]
    print('train',len(train[0]),'val',len(val[0]),'parameters',sum(t.numel() for t in net.parameters()),
          torch.cuda.get_device_name(dev) if dev.type=='cuda' else 'cpu',flush=True)
    start = time.monotonic()
    for epoch in range(first, (args.stop_after or args.epochs)+1):
        net.train()
        lr = optimizer.param_groups[0]['lr']
        losses = []
        for idx in torch.randperm(len(train[0]),device=dev).split(args.batch):
            rot = torch.randint(48,(len(idx),),device=dev)
            x, y = [torch.gather(a.index_select(0,idx),1,o.index_select(0,rot))
                    for a,o in zip(train,perm)]
            if args.complement:
                # An SDF of the complement has the same interface and opposite signs.
                sign = 1.-2.*(torch.rand(len(idx),1,device=dev)<args.complement).float()
                x, y = x*sign, y*sign
            optimizer.zero_grad(set_to_none=True)
            cost = objectives(net(x), y, args.extrema)
            cost.backward()
            nn.utils.clip_grad_norm_(net.parameters(), 1.)
            optimizer.step()
            losses.append(cost.detach()*len(idx))
        schedule.step()
        score = validation(net,val,args.batch)
        mean = (torch.stack(losses).sum()/len(train[0])).item()
        rec = dict(epoch=epoch,val=score,train=mean,lr=lr)
        history.append(rec)
        print(epoch,mean,score,lr,round(time.monotonic()-start,3),
              torch.cuda.max_memory_allocated(dev) if dev.type=='cuda' else 0,flush=True)
        if score < best:
            best = score
            save(dict(format=FORMAT,config=settings,state=net.state_dict(),hidden=args.hidden,**rec),
                 args.out/'best.pt')
        if epoch % 5 == 0 or epoch in (args.epochs,args.stop_after):
            save(dict(config=settings,state=net.state_dict(),optim=optimizer.state_dict(),
                      lr=schedule.state_dict(),history=history,epoch=epoch,best=best,
                      cpu_rng=torch.get_rng_state(),
                      cuda_rng=torch.cuda.get_rng_state(dev) if dev.type=='cuda' else None),
                 args.out/'last.pt')
    if not args.stop_after:
        export(args.out,settings)


if __name__=='__main__':
    main()
