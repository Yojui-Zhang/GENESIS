"""G2 adaptation of Microsoft TRELLIS.2 at 75fbf018, MIT.
Copyright (c) Microsoft Corporation. See third_party/trellis2/LICENSE and docs/R1CD.md.
Pack the existing 8³ code, project the GENESIS text condition and reuse time
modulation. No image encoder, mesh decoder or external attention dependency.
"""
import math

import torch
from torch import nn
from torch.nn import functional as F

from .forms import LATENT, TEXT

CHANNELS = 112
HEADS = 4
PATCH = 8 * LATENT
VERSION = "structure-flow-r1d-v1"


def pack(x):
    return (x.reshape(-1, LATENT, 4, 2, 4, 2, 4, 2).permute(0, 2, 4, 6, 1, 3, 5, 7)
            .reshape(-1, 64, PATCH))


def unpack(x):
    return (x.reshape(-1, 4, 4, 4, LATENT, 2, 2, 2).permute(0, 4, 1, 5, 2, 6, 3, 7)
            .reshape(-1, LATENT, 8, 8, 8))


def position():
    axis = torch.arange(4, dtype=torch.float32)
    xyz = torch.stack(torch.meshgrid(axis, axis, axis, indexing="ij"), -1)
    n = CHANNELS // 6
    phase = xyz.reshape(64, 3, 1) * (10000 ** (-torch.arange(n) / n))
    return F.pad(torch.cat((phase.sin(), phase.cos()), -1).flatten(1), (0, CHANNELS-6*n))


def attend(q, k, v):
    def split(x):
        return x.reshape(x.shape[0], -1, HEADS, CHANNELS//HEADS).transpose(1, 2)
    weights = (split(q) @ split(k).transpose(-1, -2)) * ((CHANNELS//HEADS) ** -.5)
    return (weights.softmax(-1) @ split(v)).transpose(1, 2).reshape_as(q)


class CrossBlock(nn.Module):
    """ModulatedTransformerCrossBlock, full attention, shared time path."""
    def __init__(self):
        super().__init__()
        d = CHANNELS
        self.bias = nn.Parameter(torch.randn(6*d) / math.sqrt(d))
        self.norm = nn.LayerNorm(d, eps=1e-6, elementwise_affine=False)
        self.qkv = nn.Linear(d, 3*d)
        self.mix = nn.Linear(d, d)
        self.context_norm = nn.LayerNorm(d, eps=1e-6)
        self.query = nn.Linear(d, d)
        self.kv = nn.Linear(d, 2*d)
        self.out = nn.Linear(d, d)
        self.ff = nn.Sequential(nn.Linear(d, 4*d), nn.GELU(approximate="tanh"), nn.Linear(4*d, d))

    def forward(self, x, mod, context):
        a, b, g, c, d, h = (mod + self.bias).unsqueeze(1).chunk(6, -1)
        qkv = self.qkv(self.norm(x) * (1+b) + a).chunk(3, -1)
        x = x + g * self.mix(attend(*qkv))
        q = self.query(self.context_norm(x))
        x = x + self.out(attend(q, *self.kv(context).chunk(2, -1)))
        return x + h * self.ff(self.norm(x) * (1+d) + c)


class StructureFlow(nn.Module):
    def __init__(self):
        super().__init__()
        d = CHANNELS
        self.register_buffer("pos", position(), persistent=False)
        self.register_buffer("freq", math.pi * torch.arange(1., 9.), persistent=False)
        self.inlet = nn.Linear(PATCH, d)
        self.time = nn.Sequential(nn.Linear(17, 128), nn.SiLU(), nn.Linear(128, d))
        self.mod = nn.Sequential(nn.SiLU(), nn.Linear(d, 6*d))
        self.text = nn.Linear(TEXT, 4*d)
        self.blocks = nn.ModuleList(CrossBlock() for _ in range(4))
        self.head = nn.Linear(d, PATCH)
        for layer in self.modules():
            if isinstance(layer, nn.Linear):
                nn.init.xavier_uniform_(layer.weight)
                nn.init.zeros_(layer.bias)
        for layer in (self.time[0], self.time[2]):
            nn.init.normal_(layer.weight, std=.02)
        nn.init.zeros_(self.mod[-1].weight)
        nn.init.zeros_(self.head.weight)

    def forward(self, z, t, c):
        phase = t[:, None] * self.freq
        clock = self.time(torch.cat((t[:, None], phase.sin(), phase.cos()), 1))
        mod = self.mod(clock)
        context = self.text(c*8).reshape(-1, 4, CHANNELS)
        x = self.inlet(pack(z)) + self.pos
        for block in self.blocks:
            x = block(x, mod, context)
        return unpack(self.head(F.layer_norm(x, (CHANNELS,))))
