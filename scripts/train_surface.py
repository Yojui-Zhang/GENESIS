"""Fit aligned scan detail. The test split is never loaded here."""
import argparse
import json
from pathlib import Path
import random
import time

import numpy as np
import torch

from genesis_lite.gre.data import digest
from genesis_lite.gre.surface_detail import DX, SurfaceDetail


def loss(pred, truth):
    band = (truth.abs() < DX).float()
    err = (pred - truth) / DX
    return ((err.abs() + sum(0.3 * (err - err.roll(1, d)).abs()
                             for d in (2, 3, 4))) * band).sum() / band.sum()


def split_data(root, device):
    rows = [r for r in json.loads((root/'conversion.json').read_text()) if 'hashes' in r]
    if len({r['mesh_sha256'] for r in rows}) != len(rows):
        raise ValueError("duplicate asset")
    if len(set(r['family'] for r in rows)) != len(set((r['family'],r['split']) for r in rows)):
        raise ValueError("family leakage")

    def load(r):
        path = root/'70'/(r['id']+'.npy')
        if digest(path) != r['hashes']['70']:
            raise ValueError(path)
        return np.load(path)

    return [torch.tensor(np.stack([load(r) for r in rows if r['split']==s]), device=device)[:, None]
            for s in ('train', 'val')]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', type=Path, default=Path('workspace/p0/gso'))
    parser.add_argument('--layers', action='store_true', help='Use the aligned third-stage scan split')
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--device', default='cuda')
    parser.add_argument('--epochs', type=int, default=60)
    parser.add_argument('--seed', type=int, default=17)
    parser.add_argument('--resume', action='store_true')
    a = parser.parse_args()
    if a.epochs < 0:
        parser.error('epochs must be nonnegative')
    torch.manual_seed(a.seed)
    random.seed(a.seed)
    if a.layers:
        from genesis_lite.gre.layers.samples import legacy_labels
        train, val = (legacy_labels(a.root, split, a.device) for split in ('train', 'val'))
    else:
        train, val = split_data(a.root, a.device)
    if not a.resume:
        a.out.mkdir(parents=True)
    fingerprint = digest(a.root/('manifest.json' if a.layers else 'conversion.json'))
    net = SurfaceDetail().to(a.device)
    optim = torch.optim.AdamW(net.parameters(), lr=0.003)
    start = time.monotonic()
    best = float('inf')
    first = 0
    if a.resume:
        prev = torch.load(a.out/'last.pt', map_location='cpu', weights_only=True)
        if (prev['data'], prev['seed'], prev['device']) != (fingerprint, a.seed, a.device):
            raise ValueError('resume data, seed or device changed')
        first = prev['epoch']+1
        if first > a.epochs:
            parser.error('increase total epochs to resume')
        net.load_state_dict(prev['state'])
        optim.load_state_dict(prev['optim'])
        random.setstate(prev['python_rng'])
        torch.set_rng_state(prev['torch_rng'])
        best = prev['best']
    print(len(train), len(val), flush=True)
    for epoch in range(first, a.epochs+1):
        if epoch:
            for idx in torch.randperm(len(train)).split(4):
                y = train[idx].permute(0,1,*random.sample([2,3,4],3))
                y = y.flip([i for i in (2,3,4) if random.random()<0.5])
                optim.zero_grad(set_to_none=True)
                objective = loss(net(y[:,:,::3,::3,::3]), y)
                objective.backward()
                optim.step()
        with torch.no_grad():
            score = loss(net(val[:,:,::3,::3,::3]), val).item()
        print(epoch, score, time.monotonic()-start, torch.cuda.max_memory_allocated(), flush=True)
        if score < best:
            best = score
            torch.save(dict(format='surface-detail-v1', state=net.state_dict(),
                            epoch=epoch, seed=a.seed, val=score,
                            data=fingerprint), a.out/'best.tmp')
            (a.out/'best.tmp').replace(a.out/'best.pt')
        # Sampling and augmentation RNGs are CPU-only. No stochastic CUDA layers.
        torch.save(dict(epoch=epoch, data=fingerprint, seed=a.seed, device=a.device,
                        state=net.state_dict(), optim=optim.state_dict(), best=best,
                        python_rng=random.getstate(), torch_rng=torch.get_rng_state()),
                   a.out/'last.tmp')
        (a.out/'last.tmp').replace(a.out/'last.pt')


if __name__ == '__main__':
    main()
