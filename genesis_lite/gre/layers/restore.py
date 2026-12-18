"""Predict sub-voxel distance offsets when input samples are occupancy-derived.

Only for quantized or generated inputs. Observed metric samples bypass this network.
"""
from __future__ import annotations
from pathlib import Path

import numpy as np
import torch
from torch import nn

from ..field import signed_distance
from .grid import DX, RES
from .samples import learning_set

RESTORE = 'occupancy-distance-v1'


class Restorer(nn.Module):
    def __init__(self, width: int = 24):
        super().__init__()
        if not 8 <= width <= 64:
            raise ValueError('invalid feature width')
        self.width = width
        self.inlet = nn.Sequential(nn.Conv3d(2,width,3,padding=1),nn.SiLU())
        self.body = nn.Sequential(nn.Conv3d(width,width,3,padding=1),nn.SiLU(),
                                  nn.Conv3d(width,width,3,padding=1))
        self.head = nn.Sequential(nn.SiLU(),nn.Conv3d(width,1,3,padding=1))
        nn.init.zeros_(self.head[-1].weight)
        nn.init.zeros_(self.head[-1].bias)
        mask = torch.zeros(1,1,RES,RES,RES)
        mask[:,:,1:-1,1:-1,1:-1] = 1
        self.register_buffer('mask',mask,persistent=False)

    def forward(self,x: torch.Tensor) -> torch.Tensor:
        d = x/DX
        features = torch.cat([d.clamp(-3,3),torch.tanh(d*3)],dim=1)
        h = self.inlet(features)
        residual = self.head(h+self.body(h)).tanh()
        return x+DX*residual*(3.25-d.abs()).clamp(0,1)*self.mask


def load_restorer(path: Path) -> Restorer:
    state = torch.load(path,map_location='cpu',weights_only=True)
    if state['format']!=RESTORE:
        raise ValueError('wrong restorer checkpoint')
    model=Restorer(state['width'])
    model.load_state_dict(state['state'])
    return model.eval()


def pairs(root: Path,split: str,device: str) -> tuple[torch.Tensor,torch.Tensor]:
    targets = [s.coarse() for s in learning_set(root,split)]
    x = np.stack([signed_distance(t<0) for t in targets])
    return (torch.from_numpy(x[:,None]).to(device),
            torch.from_numpy(np.stack(targets)[:,None]).to(device))


def distance_loss(output: torch.Tensor,target: torch.Tensor) -> torch.Tensor:
    err = (output-target)/DX
    weights = (1-target.abs()/(2*DX)).clamp(0,1).square()
    value = (err.square()+.002**2).sqrt()
    for d in (2,3,4):
        value = value+.18*(err-err.roll(1,d)).abs()
    return ((weights*value).sum((1,2,3,4))/weights.sum((1,2,3,4)).clamp_min(1)).mean()
