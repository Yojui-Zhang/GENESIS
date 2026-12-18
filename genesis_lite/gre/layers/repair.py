"""Metric whole-shape repair with local residuals. Only the training loss sees a target."""
from __future__ import annotations

from pathlib import Path
import torch
from torch import nn
from torch.nn import functional as F

from .global_forms import BAND, DX, SIDE

REPAIR = "field-repair-v1"


def pack(x: torch.Tensor) -> torch.Tensor:
    return x.reshape(-1, 32, 2, 32, 2, 32, 2).permute(0, 2, 4, 6, 1, 3, 5).reshape(-1, 8, 32, 32, 32)


def unpack(x: torch.Tensor) -> torch.Tensor:
    return x.reshape(-1, 2, 2, 2, 32, 32, 32).permute(0, 4, 1, 5, 2, 6, 3).reshape(-1, 1, SIDE, SIDE, SIDE)


class LocalCorrection(nn.Module):
    def __init__(self, width: int):
        super().__init__()
        self.predict = nn.Sequential(nn.SiLU(), nn.Conv3d(width, width, 3, padding=1),
                                     nn.SiLU(), nn.Conv3d(width, width, 1))

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return x + self.predict(x)


class FieldRepair(nn.Module):
    """Shared update and local quality estimate from the original field and current iterate."""

    def __init__(self, width: int = 24):
        super().__init__()
        self.width = width
        self.direct = nn.Sequential(nn.Conv3d(16, width, 3, padding=1), LocalCorrection(width))
        self.context = nn.Sequential(nn.Conv3d(width, 2*width, 2, 2), LocalCorrection(2*width),
                                     LocalCorrection(2*width), nn.ConvTranspose3d(2*width, width, 2, 2))
        self.output = nn.Sequential(LocalCorrection(width), nn.SiLU(), nn.Conv3d(width, 16, 3, padding=1))
        nn.init.zeros_(self.output[-1].weight)
        nn.init.zeros_(self.output[-1].bias)
        idx = torch.arange(SIDE)
        inside = ((idx > 0) & (idx < SIDE-1)).float()
        self.register_buffer("inside", inside[:, None, None]*inside[None, :, None]*inside[None, None, :],
                             persistent=False)

    def forward(self, anchor: torch.Tensor, state: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
        base = (anchor / DX).clamp(-6., 6.)
        now = (state / DX).clamp(-6., 6.)
        x = self.direct(torch.cat((pack(base), pack(now-base)), 1))
        step, cost = self.output(x + self.context(x)).chunk(2, dim=1)
        mask = (4.5-base.abs()).clamp(0, 1) * self.inside
        delta = unpack(step).tanh() * mask
        # Keep a firm distance bound independent of the number of refinements.
        change = (now-base+delta).clamp(-2., 2.)
        return anchor + DX*change, F.softplus(unpack(cost))


def normals_loss(pred: torch.Tensor, truth: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
    """Normals and distance-gradient length, away from ambiguous medial axes."""
    def slope(x: torch.Tensor) -> torch.Tensor:
        return torch.cat([(x.roll(-1, d) - x.roll(1, d))/(2*DX) for d in (2, 3, 4)], 1)
    a, b = slope(pred), slope(truth)
    bn = b.square().sum(1, keepdim=True)
    support = ((truth.abs() < 2*DX) & (bn > .72) & (bn < 1.2)).float()
    denominator = support.flatten(1).sum(1).clamp_min(1)
    an = (a.square().sum(1, keepdim=True) + .0001).sqrt()
    cos = (a*b).sum(1, keepdim=True)/(an*(bn+.0001).sqrt())
    normal = (((1-cos)*support).flatten(1).sum(1)/denominator).mean()
    eikonal = (((an-1).abs()*support).flatten(1).sum(1)/denominator).mean()
    return normal, eikonal


def repair_loss(proposal: torch.Tensor, cost: torch.Tensor, state: torch.Tensor, target: torch.Tensor) -> torch.Tensor:
    error = (proposal-target)/DX
    w = .025 + (1-target.abs()/(4*DX)).clamp(0,1).square()
    robust = (error.square()+.0004).sqrt()
    # Preserve direction across opposing surfaces, including barely visible inside samples.
    sign = F.binary_cross_entropy_with_logits(-proposal/(DX*.16),
                                             (-target/(DX*.16)).sigmoid(), reduction="none")
    quality = (cost - (state.detach()-target).abs().div(DX).clamp(max=3)).abs()
    total = robust + .25 * sign + .25 * quality
    for axis in (2,3,4):
        total = total + .16 * (error-error.roll(1,axis)).abs()
    return ((w*total).flatten(1).sum(1)/w.flatten(1).sum(1)).mean()


def load_repair(path: Path) -> FieldRepair:
    data = torch.load(path, map_location="cpu", weights_only=True)
    if data["format"] != REPAIR:
        raise ValueError("wrong repair format")
    network = FieldRepair(data["config"]["width"])
    network.load_state_dict(data["state"])
    return network.eval()


def protect(field: torch.Tensor) -> torch.Tensor:
    field = field.clamp(-BAND,BAND).clone()
    for d in (2,3,4):
        for i in (0,-1):
            field.select(d,i).fill_(BAND)
    return field
