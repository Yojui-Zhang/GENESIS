"""Fit a surface distance predictor on sparse ray queries and export the native graph."""
import argparse
from pathlib import Path
import json
import time

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F
from genesis_lite.gre.data import digest
from genesis_lite.io import atomic_bytes


def samples(root: Path, device: str) -> tuple[torch.Tensor,torch.Tensor]:
    meta=json.loads((root/'manifest.json').read_text())
    if meta['format']!='depth-samples-v1':
        raise ValueError('wrong format')
    groups={'train':[], 'val':[]}
    seen=set()
    for s in meta['samples']:
        path=(root/s['name']).resolve()
        if path.parent!=root.resolve() or digest(path)!=s['sha256'] or s['sha256'] in seen:
            raise ValueError('sample hash, path or split violation')
        seen.add(s['sha256'])
        values=np.load(path)
        if values.ndim!=2 or values.shape[1]!=11 or not np.isfinite(values).all():
            raise ValueError('invalid features')
        groups[s['split']].append(values)
    return tuple(torch.tensor(np.concatenate(v),device=device) for v in groups.values())


def loss(pred: torch.Tensor, truth: torch.Tensor) -> torch.Tensor:
    # Extra weight on both sides of the zero set to penalize filling gaps as well as lost walls.
    weight = 1 + 3*torch.exp(-truth.abs())
    return (weight*(F.smooth_l1_loss(pred,truth,beta=.25,reduction='none')
                    +.2*F.softplus(-truth.sign()*pred*4))).mean()


def model() -> nn.Module:
    return nn.Sequential(nn.Linear(10,48),nn.SiLU(),nn.Linear(48,48),nn.SiLU(),
                         nn.Linear(48,32),nn.SiLU(),nn.Linear(32,1))


def main() -> None:
    p=argparse.ArgumentParser()
    p.add_argument('data',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--seed',type=int,default=17)
    p.add_argument('--device',default='cuda')
    p.add_argument('--epochs',type=int,default=32)
    args=p.parse_args()
    if args.epochs<1:
        p.error('positive epochs required')
    torch.manual_seed(args.seed)
    train,val=samples(args.data,args.device)
    args.out.mkdir(parents=True)
    net=model().to(args.device)
    opt=torch.optim.AdamW(net.parameters(),lr=.003)
    best=float('inf')
    start=time.monotonic()
    print(len(train),len(val),sum(t.numel() for t in net.parameters()),flush=True)
    for epoch in range(1,args.epochs+1):
        for idx in torch.randperm(len(train),device=args.device).split(8192):
            rows=train[idx]
            opt.zero_grad(set_to_none=True)
            loss(net(rows[:,1:])[:,0],rows[:,0]).backward()
            opt.step()
        with torch.no_grad():
            score=loss(net(val[:,1:])[:,0],val[:,0]).item()
        print(epoch,score,time.monotonic()-start,torch.cuda.max_memory_allocated(),flush=True)
        if score<best:
            best=score
            torch.save(dict(epoch=epoch,val=score,state=net.state_dict()),args.out/'temp.pt')
            (args.out/'temp.pt').replace(args.out/'best.pt')
    bundle=torch.load(args.out/'best.pt',map_location='cpu',weights_only=True)
    net.cpu().eval().load_state_dict(bundle['state'])
    graph=args.out/'depth.onnx'
    torch.onnx.export(net,torch.zeros(8192,10),graph,input_names=['features'],
                      output_names=['distance'],opset_version=17,dynamo=False)
    report=dict(format='depth-v1',seed=args.seed,epoch=bundle['epoch'],val=bundle['val'],
                data=digest(args.data/'manifest.json'),files={graph.name:digest(graph),
                'best.pt':digest(args.out/'best.pt')})
    atomic_bytes(args.out/'manifest.json',json.dumps(report,indent=2).encode())


if __name__=='__main__':
    main()
