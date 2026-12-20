"""Offline AL-1.3 capacity probe. No checkpoints or device auto-allocation."""
import argparse
import json
import math
from dataclasses import asdict, dataclass

import torch
from torch import nn
from torch.nn import functional as F

SIZES = {f"{n}{unit}": n * scale for unit, scale, steps in
         [('M', 10**6, (10, 30, 100, 300)), ('B', 10**9, (1, 3, 10, 30, 100, 300)),
          ('T', 10**12, (1, 3, 10))] for n in steps}


@dataclass(frozen=True)
class Shape:
    target: int
    depth: int
    width: int
    experts: int

    @property
    def shared(self):
        d = self.width
        # 8 input features, 3 outputs, QKV + output, two LayerNorms and optional router.
        return 11*d + self.depth*(4*d*d+4*d+(self.experts if self.experts > 1 else 0)*d)

    def count(self, active=False):
        k = min(2, self.experts) if active else self.experts
        return self.shared + self.depth*k*8*self.width**2


def plan(size, kind):
    n = SIZES[size]
    e = {'dense': 1, 'moe': 4}[kind]
    candidates = []
    for depth in range(4, 129):
        ideal = math.sqrt(n/((4+8*e)*depth))
        width = max(16, round(ideal/16)*16)
        s = Shape(n, depth, width, e)
        if abs(s.count()/n-1) <= .05:
            candidates.append(s)
    if not candidates:
        raise ValueError("no shape within 5%")
    preferred = 8*(n/1e7)**.2
    return min(candidates, key=lambda s: abs(s.count()/n-1)+.02*abs(math.log(s.depth/preferred)))


class Block(nn.Module):
    def __init__(self, spec):
        super().__init__()
        d = spec.width
        self.norm = nn.LayerNorm(d)
        self.pre_ff = nn.LayerNorm(d)
        self.qkv = nn.Linear(d, 3*d, bias=False)
        self.out = nn.Linear(d, d, bias=False)
        self.router = nn.Linear(d, spec.experts, bias=False) if spec.experts > 1 else None
        self.ff = nn.ModuleList(nn.Sequential(nn.Linear(d, 4*d, bias=False), nn.SiLU(),
                                               nn.Linear(4*d, d, bias=False))
                                for _ in range(spec.experts))

    def forward(self, x):
        b, t, d = x.shape
        q, k, v = self.qkv(self.norm(x)).view(b, t, 3, d//16, 16).permute(2, 0, 3, 1, 4)
        y = F.scaled_dot_product_attention(q, k, v, is_causal=True)
        x = x + self.out(y.transpose(1, 2).reshape(b, t, d))
        z = self.pre_ff(x)
        if self.router is None:
            return x + self.ff[0](z)
        z = z.reshape(-1, d)
        logits, selected = self.router(z).topk(2, dim=-1)
        weights = logits.softmax(-1)
        delta = torch.zeros_like(z)
        for i, expert in enumerate(self.ff):
            row, slot = torch.where(selected == i)
            if row.numel():
                delta.index_add_(0, row, expert(z[row])*weights[row, slot, None])
        return x + delta.view_as(x)


def build(s):
    return nn.Sequential(nn.Linear(8, s.width, bias=False),
                         *(Block(s) for _ in range(s.depth)), nn.Linear(s.width, 3, bias=False))


def probe(size, kind, execute=False):
    s = plan(size, kind)
    if execute and s.target > 100_000_000:
        raise ValueError("CPU probe budget exceeded")
    with torch.device('meta'):
        model = build(s)
    counts = {name: p.numel() for name, p in model.named_parameters()}
    if sum(counts.values()) != s.count() or sum(v for k, v in counts.items() if '.ff.' not in k) != s.shared:
        raise ValueError("capacity mismatch")
    report = dict(size=size, kind=kind, **asdict(s), total=s.count(), shared=s.shared,
                  active_per_token=s.count(True), trainable=s.count(), frozen=0, stage='meta', torch=torch.__version__,
                  dtype='float32', input_shape=[1, 8, 8])
    if execute:
        torch.manual_seed(17)
        model = build(s)
        if counts != {name: p.numel() for name, p in model.named_parameters()}:
            raise ValueError("physical model mismatch")
        x = torch.randn(1, 8, 8)
        out = model(x)
        with torch.no_grad():
            x2 = x.clone()
            x2[:, 4:] += 3
            drift = (model(x2)[:, :4]-out[:, :4]).abs().max().item()
        out.square().mean().backward()
        for name, p in model.named_parameters():
            if p.grad is None and '.ff.' in name:
                continue  # an unrouted expert has no gradient
            if p.grad is None or not 0 < p.grad.norm().item() < math.inf:
                raise ValueError(f"invalid gradient {name}")
        if not drift <= 1e-6:
            raise ValueError("future input leaked")
        report.update(stage='cpu_backward', seed=17, prefix_drift=drift)
    return report


if __name__ == '__main__':
    cli = argparse.ArgumentParser()
    cli.add_argument('--size', choices=SIZES)
    cli.add_argument('--kind', choices=['dense', 'moe'])
    cli.add_argument('--cpu-probe', action='store_true', help='run forward/backward at 10M, 30M and 100M')
    args = cli.parse_args()
    torch.set_num_threads(2)
    for size in [args.size] if args.size else SIZES:
        for kind in [args.kind] if args.kind else ('dense', 'moe'):
            print(json.dumps(probe(size, kind, args.cpu_probe and SIZES[size] <= 10**8)), flush=True)
