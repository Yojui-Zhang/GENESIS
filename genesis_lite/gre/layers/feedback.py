"""Local feedback operator. The previous proposal supplies messages, never teacher labels."""
from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
from itertools import product
import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

from .grid import BAND, FACTOR, PATCH, RES, WIDTH, active_cells, dense_targets, interpolation_matrix, patches
from .model import symmetries
from .samples import learning_set

FEEDBACK = "cell-feedback-v1"
FEATURES = 12
VOXELS = WIDTH**3


def neighbours(cells: np.ndarray) -> np.ndarray:
    # Padded shell uses -1 to mean absence, never cell zero of a different object.
    ids = np.full((RES+1,)*3, -1, dtype=np.int64)
    ids[tuple((cells+1).T)] = np.arange(len(cells))
    return np.lib.stride_tricks.sliding_window_view(ids,(3,)*3)[tuple(cells.T)].reshape(-1,27)


@dataclass
class Batch:
    x: torch.Tensor
    truth: torch.Tensor
    adj: torch.Tensor

    def rotated(self, maps: list[torch.Tensor], rot: int) -> Batch:
        return Batch(*(v.index_select(1,order[rot]) for v,order in
                       zip((self.x,self.truth,self.adj),maps)))


def rotations(device: str) -> list[torch.Tensor]:
    return [torch.tensor(symmetries(n),device=device) for n in (PATCH,WIDTH,3)]


def examples(root: Path, split: str, device: str) -> list[Batch]:
    output=[]
    for obj in learning_set(root,split):
        a=obj.coarse()
        cells=active_cells(a)
        def tensor(x: np.ndarray) -> torch.Tensor:
            return torch.from_numpy(x.reshape(len(cells),-1)).to(device)
        output.append(Batch(tensor(patches(a,cells)),tensor(dense_targets(obj.fine(),cells)),
                            tensor(neighbours(cells))))
    return output


def combine(group: list[Batch]) -> Batch:
    offset=0
    indices=[]
    for data in group:
        indices.append(torch.where(data.adj<0,-1,data.adj+offset))
        offset+=len(data.x)
    return Batch(torch.cat([b.x for b in group]), torch.cat([b.truth for b in group]),torch.cat(indices))


def messages(field: torch.Tensor,adj: torch.Tensor) -> torch.Tensor:
    cube=field.reshape(-1,WIDTH,WIDTH,WIDTH)
    points=cube[:,1:6:4,1:6:4,1:6:4].reshape(-1,8)
    tokens=torch.cat((points,field[:,VOXELS//2:VOXELS//2+1],field.amin(1,keepdim=True),
                      field.amax(1,keepdim=True),torch.ones_like(field[:,:1])),dim=1)
    return F.pad(tokens,(0,0,1,0)).index_select(0,adj.flatten()+1).reshape(-1,27*FEATURES)


class Feedback(nn.Module):
    def __init__(self,hidden: int=192):
        super().__init__()
        if hidden<32 or hidden>512:
            raise ValueError('invalid width')
        self.hidden=hidden
        self.register_buffer('basis',torch.from_numpy(interpolation_matrix()),persistent=False)
        fixed=torch.ones(WIDTH,WIDTH,WIDTH)
        fixed[::FACTOR,::FACTOR,::FACTOR]=0
        self.register_buffer('mask',fixed.flatten(),persistent=False)
        self.input=nn.Sequential(nn.Linear(64+2*VOXELS+27*FEATURES,hidden),nn.SiLU())
        self.middle=nn.Sequential(nn.Linear(hidden,hidden),nn.SiLU(),nn.Linear(hidden,hidden))
        self.update=nn.Sequential(nn.SiLU(),nn.Linear(hidden,VOXELS))
        self.critic=nn.Sequential(nn.Linear(hidden,64),nn.SiLU(),nn.Linear(64,2))
        nn.init.zeros_(self.update[-1].weight)
        nn.init.zeros_(self.update[-1].bias)

    def forward(self,x: torch.Tensor,initial: torch.Tensor,field: torch.Tensor,
                context: torch.Tensor) -> tuple[torch.Tensor,torch.Tensor]:
        base=x@self.basis
        h=self.input(torch.cat([x.clamp(-3.,3.),(initial-base)*4,(field-initial)*8,
                                context.clamp(-3.,3.)],1))
        h=h+self.middle(h)
        # A full correction relative to the initial prior on every step.
        # Reapplying identical messages cannot accumulate displacement.
        update=self.update(h).tanh()*.75
        window=(2*(BAND-base.abs())).clamp(0.,1.)*self.mask
        return initial + window*update,self.critic(h.detach())


def error(pred: torch.Tensor, target: torch.Tensor) -> torch.Tensor:
    """Per-cell supervision, including locally missing surfaces of either sign."""
    delta=pred-target
    weight=(1-target.abs()).clamp(0,1).square()+.04
    loss=((delta.square()+.003**2).sqrt()*weight).mean(1)
    shape=(-1,WIDTH,WIDTH,WIDTH)
    for axis in (1,2,3):
        slope=delta.view(shape).diff(dim=axis).abs()*weight.view(shape).narrow(axis,1,FACTOR)
        loss=loss+.3*slope.mean((1,2,3))
        for sign in (1.,-1.):
            y=(sign*target.view(shape)).amin(axis)
            p=(sign*pred.view(shape)).amin(axis)
            loss=loss+.045*((p-y).abs()*(1-4*y.abs()).clamp(0,1)).mean((1,2))
    return loss


def load_feedback(path: Path) -> Feedback:
    state=torch.load(path,map_location='cpu',weights_only=True)
    if state['format']!=FEEDBACK:
        raise ValueError('wrong feedback checkpoint')
    net=Feedback(state['hidden'])
    net.load_state_dict(state['state'])
    return net.eval()
