"""Alternative whole-shape latent. The decoder has no skip from a reference object."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

from ..data import digest
from .forms import LATENT, TEXT, records, rearrange

GLOBAL_CODEC = "shape-codec-v1"
REGION_CODEC = "shape-regions-v1"
PATCH_CODEC = "shape-patches-v1"
PATCH_FLOW = "patch-flow-v1"
GLOBAL_FLOW = "shape-flow-v1"
SIDE = 64
DIM = 192
DX = 2 / (SIDE - 1)
BAND = 6 * DX


def fine_batch(root: Path, high: Path, split: str, device: torch.device) -> torch.Tensor:
    if split not in ("train", "val"):
        raise ValueError("fine supervision is train/val only")
    config = json.loads((high / "manifest.json").read_text())
    if (config["format"] != "form-supervision-v1" or config["side"] != SIDE or
            config["data"] != digest(root / "manifest.json")):
        raise ValueError("unmatched fine data")
    index = {r["id"]: r["sha256"] for r in config["records"]}
    expected = {r["source"]["id"] for k in ("train", "val") for r in records(root, k)}
    if len(index) != len(config["records"]) or set(index) != expected:
        raise ValueError("invalid supervision membership")
    values = []
    for r in records(root, split):
        name = r["source"]["id"]
        path = high / (name + ".npy")
        if not path.resolve().is_relative_to(high.resolve()) or digest(path) != index[name]:
            raise ValueError("changed fine field")
        x = np.load(path, allow_pickle=False)
        if x.shape != (SIDE,) * 3 or x.dtype != np.float32 or not np.isfinite(x).all():
            raise ValueError("invalid fine field")
        values.append(x.clip(-BAND, BAND))
    return torch.from_numpy(np.stack(values)[:, None]).to(device)


class Residual(nn.Module):
    def __init__(self, width: int):
        super().__init__()
        self.layers = nn.Sequential(nn.GroupNorm(8, width), nn.SiLU(),
                                    nn.Conv3d(width, width, 3, padding=1), nn.SiLU(),
                                    nn.Conv3d(width, width, 1))

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return x + self.layers(x)


class ShapeCodec(nn.Module):
    """A 192-dimensional whole-object code and a 64³ metric surface decoder."""

    def __init__(self, width: int = 32, *, regions: bool = False):
        super().__init__()
        if width not in (16, 24, 32, 48, 64):
            raise ValueError("unsupported shape width")
        w = self.width = width
        self.encoder = nn.Sequential(
            nn.Conv3d(64, w, 1), Residual(w),
            nn.Conv3d(w, 2*w, 2, 2), Residual(2*w),
            nn.Conv3d(2*w, 3*w, 2, 2), Residual(3*w),
            nn.GroupNorm(8, 3*w), nn.SiLU(),
            # Compare a shared three-coordinate code at each of 64 anchors to a
            # whole-object projection. Both expose 192 floats, with identical losses.
            nn.Conv3d(3*w, 3, 1) if regions else nn.Flatten(),
            nn.Flatten() if regions else nn.Linear(3*w*4**3, DIM),
            nn.LayerNorm(DIM, elementwise_affine=False))
        self.decoder = nn.Sequential(
            nn.Unflatten(1, (3, 4, 4, 4)) if regions else nn.Linear(DIM, 4*w*4**3),
            nn.Conv3d(3, 4*w, 3, padding=1) if regions else nn.Unflatten(1, (4*w, 4, 4, 4)),
            Residual(4*w),
            nn.ConvTranspose3d(4*w, 3*w, 2, 2), Residual(3*w), Residual(3*w),
            nn.ConvTranspose3d(3*w, 2*w, 2, 2), Residual(2*w),
            nn.GroupNorm(8, 2*w), nn.SiLU(), nn.Conv3d(2*w, 64, 3, padding=1))

    def encode(self, x: torch.Tensor) -> torch.Tensor:
        return self.encoder(rearrange((x / BAND).clamp(-1, 1), side=SIDE))

    def decode(self, z: torch.Tensor) -> torch.Tensor:
        return BAND * rearrange(self.decoder(z), inverse=True, side=SIDE)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        z = self.encode(x)
        if self.training:
            z = z + .035 * torch.randn_like(z)
        return self.decode(z)


class PatchCodec(nn.Module):
    """8³ local codes with a metric anchor per region. Decode with no source mesh or skip tensors."""

    def __init__(self, width: int = 32):
        super().__init__()
        if width not in (16, 24, 32, 48, 64):
            raise ValueError("unsupported patch width")
        w = self.width = width
        self.encoder = nn.Sequential(
            nn.Conv3d(64, w, 1), Residual(w),
            nn.Conv3d(w, 2*w, 2, 2), Residual(2*w), Residual(2*w),
            nn.Conv3d(2*w, LATENT-1, 1), nn.Tanh())
        self.decoder = nn.Sequential(
            nn.Conv3d(LATENT, 2*w, 3, padding=1), Residual(2*w), Residual(2*w),
            nn.ConvTranspose3d(2*w, w, 2, 2), Residual(w), Residual(w),
            nn.Conv3d(w, 64, 3, padding=1))

    def encode(self, x):
        cells = rearrange((x / BAND).clamp(-1, 1), side=SIDE)
        mean = F.avg_pool3d(cells.mean(dim=1, keepdim=True), 2)
        return torch.cat((mean, self.encoder(cells)), dim=1)

    def decode(self, z):
        base = F.interpolate(z[:, :1], scale_factor=2., mode="nearest")
        return BAND * rearrange(self.decoder(z)+base, inverse=True, side=SIDE)

    def forward(self, x):
        z = self.encode(x)
        if self.training:
            z = z + .012 * torch.randn_like(z)
        return self.decode(z)


def field_loss(pred: torch.Tensor, target: torch.Tensor, *, seam: bool = False) -> torch.Tensor:
    # A balanced band loss and a slope term deter discontinuities at cell boundaries.
    # Positive samples near the surface still count on sub-voxel sheets.
    delta = (pred - target.clamp(-BAND, BAND)) / DX
    w = .08 + (1 - target.abs() / BAND).clamp(0, 1).square()
    loss = (delta.square() + .0004).sqrt()
    for d in (2, 3, 4):
        slope_error = (delta - delta.roll(1, d)).abs()
        if seam:
            # Match the reference jump at patch interfaces, including sharp edges.
            shape = [1]*delta.ndim
            shape[d] = delta.size(d)
            index = torch.arange(delta.size(d), device=delta.device)
            boundary = ((index > 0) & (index % 8 == 0)).view(shape)
            slope_error = slope_error * (1. + 2.*boundary)
        loss = loss + .28 * slope_error
    return ((loss*w).flatten(1).sum(1) / w.flatten(1).sum(1)).mean()


class FlowLayer(nn.Module):
    def __init__(self, width: int):
        super().__init__()
        self.norm = nn.LayerNorm(width, elementwise_affine=False)
        self.cond = nn.Linear(width, 2*width)
        self.layers = nn.Sequential(nn.Linear(width, 2*width), nn.SiLU(), nn.Linear(2*width, width))

    def forward(self, x: torch.Tensor, c: torch.Tensor) -> torch.Tensor:
        gain, bias = self.cond(c).chunk(2, dim=1)
        return x + self.layers((1 + gain)*self.norm(x) + bias)


class ShapeFlow(nn.Module):
    """Rectified flow with an analytic Gaussian skip and a learned non-Gaussian correction."""

    def __init__(self, width: int = 256, dim: int = DIM, text: int = TEXT):
        super().__init__()
        if width not in (128, 192, 256, 384, 512):
            raise ValueError("unsupported shape flow width")
        self.width = width
        self.register_buffer("freq", torch.pi * torch.arange(1, 9, dtype=torch.float), persistent=False)
        self.text = nn.Sequential(nn.Linear(text, width), nn.SiLU(), nn.Linear(width, width))
        self.time = nn.Sequential(nn.Linear(17, width), nn.SiLU(), nn.Linear(width, width))
        self.proj = nn.Linear(dim, width)
        self.layers = nn.ModuleList(FlowLayer(width) for _ in range(4))
        self.final = nn.Sequential(nn.LayerNorm(width), nn.Linear(width, dim))
        nn.init.zeros_(self.final[-1].weight)
        nn.init.zeros_(self.final[-1].bias)

    def forward(self, z: torch.Tensor, t: torch.Tensor, c: torch.Tensor) -> torch.Tensor:
        t = t[:, None]
        phase = t * self.freq
        h = self.time(torch.cat([t, phase.sin(), phase.cos()], 1)) + self.text(c * 8.)
        var = (1-t).square() + t.square()
        x = self.proj(z / var.sqrt())
        for layer in self.layers:
            x = layer(x, h)
        return (2*t-1)/var*z + self.final(x)/var.sqrt()


def load_shape_codec(path: Path) -> ShapeCodec | PatchCodec:
    data = torch.load(path, map_location="cpu", weights_only=True)
    if data["format"] not in (GLOBAL_CODEC, REGION_CODEC, PATCH_CODEC) or data["config"]["format"] != data["format"]:
        raise ValueError("wrong shape codec")
    if data["format"] == PATCH_CODEC:
        model = PatchCodec(data["width"])
    else:
        model = ShapeCodec(data["width"], regions=data["format"] == REGION_CODEC)
    model.load_state_dict(data["state"])
    return model.eval()
