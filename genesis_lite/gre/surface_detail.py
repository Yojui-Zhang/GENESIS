"""Experimental aligned surface reconstruction for 24³ signed distance fields."""
import torch
from torch import nn
from torch.nn import functional as F

DX = 2 / 23


class SurfaceDetail(nn.Module):
    def __init__(self):
        super().__init__()
        self.features = nn.Sequential(nn.Conv3d(1, 24, 3, padding=1), nn.SiLU(),
                                      nn.Conv3d(24, 24, 3, padding=1), nn.SiLU(),
                                      nn.Conv3d(24, 27, 3, padding=1))
        nn.init.zeros_(self.features[-1].weight)
        nn.init.zeros_(self.features[-1].bias)
        mask = torch.ones(1, 1, 70, 70, 70)
        mask[:, :, ::3, ::3, ::3] = 0
        self.register_buffer("mask", mask, persistent=False)

    def tiled(self, x, halo):
        """Ablation on eight spatial blocks. Crop context before assembling."""
        out = x.new_empty((len(x), 27, 24, 24, 24))
        for i in (0, 12):
            for j in (0, 12):
                for k in (0, 12):
                    start = (i, j, k)
                    src = tuple(slice(max(a-halo, 0), a+12+halo) for a in start)
                    dst = tuple(slice(a, a+12) for a in start)
                    crop = tuple(slice(min(a, halo), min(a, halo)+12) for a in start)
                    out[(..., *dst)] = self.features(x[(..., *src)])[(..., *crop)]
        return out

    def forward(self, coarse, halo=None):
        x = (coarse / DX).clamp(-2, 2)
        y = self.features(x) if halo is None else self.tiled(x, halo)
        delta = y.reshape(-1, 1, 3, 3, 3, 24, 24, 24).permute(0, 1, 5, 2, 6, 3, 7, 4)
        delta = delta.reshape(-1, 1, 72, 72, 72)[:, :, :70, :70, :70]
        base = F.interpolate(coarse, size=(70,)*3, mode="trilinear", align_corners=True)
        weight = (1 - base.abs() / (1.5*DX)).clamp_min(0) * self.mask
        return base + 0.5 * DX * weight * delta.tanh()


def load_detail(path):
    bundle = torch.load(path, map_location="cpu", weights_only=True)
    if bundle["format"] != "surface-detail-v1":
        raise ValueError("unsupported detail model")
    model = SurfaceDetail()
    model.load_state_dict(bundle["state"])
    return model.eval()
