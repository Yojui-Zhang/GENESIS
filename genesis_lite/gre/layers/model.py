"""Coarse neighbourhood to a shared 7³ lattice inside one cell.

All values are in coarse cell units. The interpolation matrix and anchor
mask are part of the exported graph so inference cannot invent a new scale.
"""
from __future__ import annotations
from itertools import permutations, product
from pathlib import Path

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

from .grid import BAND, FACTOR, FORMAT, PATCH, WIDTH, interpolation_matrix

BLOCK = 512


def symmetries(n: int) -> np.ndarray:
    grid = np.arange(n**3).reshape((n,)*3)
    return np.array([grid.transpose(order)[::x, ::y, ::z].ravel()
                     for order in permutations(range(3))
                     for x, y, z in product((1, -1), repeat=3)])


class CellNet(nn.Module):
    def __init__(self, hidden: int = 192):
        super().__init__()
        if not 32 <= hidden <= 512:
            raise ValueError('hidden must be in [32,512]')
        self.hidden = hidden
        self.encoder = nn.Sequential(nn.Linear(PATCH**3, hidden), nn.SiLU(),
                                     nn.Linear(hidden, hidden), nn.SiLU())
        self.residual = nn.Sequential(nn.Linear(hidden, hidden), nn.SiLU(),
                                      nn.Linear(hidden, hidden))
        self.head = nn.Sequential(nn.SiLU(), nn.Linear(hidden, WIDTH**3))
        nn.init.zeros_(self.head[-1].weight)
        nn.init.zeros_(self.head[-1].bias)
        mask = np.ones((WIDTH,)*3,dtype=np.float32)
        mask[::FACTOR, ::FACTOR, ::FACTOR] = 0
        self.register_buffer('mask', torch.from_numpy(mask.ravel()), persistent=False)
        self.register_buffer('interp', torch.from_numpy(interpolation_matrix()), persistent=False)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        base = x @ self.interp
        h = self.encoder(x.clamp(-3., 3.))
        delta = self.head(h + self.residual(h))
        window = (2*(BAND-base.abs())).clamp(0., 1.) * self.mask
        return base + window * delta.tanh()


def load_cell(path: Path) -> CellNet:
    if path.stat().st_size > 16*1024**2:
        raise ValueError('checkpoint too large')
    bundle = torch.load(path, map_location='cpu', weights_only=True)
    if bundle['format'] != FORMAT:
        raise ValueError('unsupported cell model')
    net = CellNet(bundle['hidden'])
    net.load_state_dict(bundle['state'])
    return net.eval()


def objectives(pred: torch.Tensor, truth: torch.Tensor, structure: float) -> torch.Tensor:
    """Near-band distance, local slopes and extrema (thin layers between like signs)."""
    err = pred - truth
    weight = (1 - truth.abs()).clamp(0,1).square() + .04
    dist = (weight * (err.square()+.003**2).sqrt()).mean()
    volume = (-1, WIDTH, WIDTH, WIDTH)
    p = pred.reshape(volume)
    t = truth.reshape(volume)
    w = weight.reshape(volume)
    e = err.reshape(volume)
    slope = pred.new_zeros(())
    extrema = pred.new_zeros(())
    for dim in (1, 2, 3):
        slope = slope + (e.diff(dim=dim).abs() * w.narrow(dim, 1, FACTOR)).mean()
        if structure == 0:
            continue
        for sign in (1., -1.):
            # Both narrow solids and voids can have equal-sign endpoints.
            a = (p*sign).amin(dim=dim)
            b = (t*sign).amin(dim=dim)
            extrema = extrema + ((a-b).abs() * (1-b.abs()*4).clamp(0,1)).mean()
    return dist + .3*slope + structure*.045*extrema
