"""Class/attribute-conditioned garment outline flow. No example lookup at inference."""
from __future__ import annotations

from pathlib import Path

import numpy as np
from scipy.ndimage import distance_transform_edt
import torch
from torch import nn
from torch.nn import functional as F

from .wear import LABELS, CATEGORIES
from .layers.global_forms import ShapeFlow

FORMAT = "wear-outline-flow-v1"


def encode_outline(views: np.ndarray) -> np.ndarray:
    n = views.shape[1]
    if views.dtype != np.uint8 or views.shape != (3, n, n) or n % 2:
        raise ValueError("expected orthographic front, side and back")
    front = np.maximum(views[0], views[2, :, ::-1])
    maps = np.stack([front, views[1]]).reshape(2, n//2, 2, n//2, 2).mean((2, 4)) > 34
    ds = [distance_transform_edt(x)-distance_transform_edt(~x) for x in maps]
    return np.stack(ds).clip(-6., 6.).reshape(-1).astype(np.float32)/6.


class OutlineDecoder(nn.Module):
    def __init__(self, n, mean, basis):
        super().__init__()
        self.register_buffer("mean", mean)
        self.register_buffer("basis", basis)
        self.size = n

    def forward(self, z):
        n = self.size
        contours = (z @ self.basis+self.mean).reshape(-1, 2, n//2, n//2)
        contours = F.interpolate(contours, scale_factor=2., mode="bilinear", align_corners=False)
        # One front/back silhouette. Depth ordering is learned by WearField.
        maps = (contours*6+.5).clamp(0., 1.)*.8
        return torch.cat([maps, maps[:, :1].flip(-1)], 1)


class OutlineFlow(ShapeFlow):
    def __init__(self, width, dim):
        super().__init__(width=width, dim=dim, text=len(LABELS))

    def forward(self, z, t, c):
        return super().forward(z, t, c*.375)


@torch.inference_mode()
def generate(net, noise, tags, steps=20, guidance=1.5):
    z = noise
    for i in range(steps):
        t = torch.full((len(noise),), i/steps, device=noise.device)
        v = net(z, t, tags)
        if guidance != 1.:
            v = torch.lerp(net(z, t, torch.zeros_like(tags)), v, guidance)
        z = z+v/steps
    return z


def match(net, shape, labels, rng, training):
    n, device = len(shape), shape.device
    if training:
        labels = labels.clone()
        keep = (torch.rand(n, 1, generator=rng, device=device) > .18).float()
        attrs = torch.rand(n, len(LABELS)-len(CATEGORIES), generator=rng, device=device)
        labels[:, len(CATEGORIES):] *= keep*(attrs > .18)
        labels *= (torch.rand(n, 1, generator=rng, device=device) > .1).float()
    noise = torch.randn(shape.shape, generator=rng, device=device)
    t = torch.rand(n, generator=rng, device=device)
    z = torch.lerp(noise, shape, t[:, None])
    err = (net(z, t, labels) - (shape-noise)).square()
    # Prioritize the low-frequency outline over tiny high-frequency variations.
    return .5*err.mean()+.5*err[:, :16].mean()


def load(path: Path):
    item = torch.load(path, weights_only=True, map_location="cpu")
    cfg = item["config"]
    if item["format"] != FORMAT or cfg["format"] != FORMAT or tuple(cfg["labels"]) != LABELS:
        raise ValueError("invalid garment outline model")
    model = OutlineFlow(cfg["width"], cfg["dim"])
    model.load_state_dict(item["state"])
    decoder = OutlineDecoder(cfg["side"], item["mean"], item["basis"])
    return model.eval(), decoder.eval(), cfg
