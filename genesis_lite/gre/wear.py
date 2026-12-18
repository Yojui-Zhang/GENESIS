"""G2 garment supervision. Only three orthographic foreground images condition WearField."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import zlib

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

FORMAT = "garment-distance-v1"
CATEGORIES = ("upper_garment", "skirt", "dress", "pants", "jumpsuit")
STYLES = ("sleeveless", "short_sleeve", "long_sleeve", "hoodie", "asymmetric_top",
          "mini", "knee_len", "midi", "maxi")
LABELS = CATEGORIES + STYLES
BAND = 2.5
EXTENT = 1.92


def read_plane(path: Path, sha: str, shape: tuple[int, ...]) -> np.ndarray:
    n = int(np.prod(shape))
    if path.is_symlink() or not path.is_file() or not 0 < path.stat().st_size < n + 2048:
        raise ValueError("invalid map size")
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != sha:
        raise ValueError("garment map digest mismatch")
    codec = zlib.decompressobj()
    body = codec.decompress(raw, n+1)
    if not codec.eof or codec.unused_data or codec.unconsumed_tail or len(body) != n:
        raise ValueError("malformed garment map")
    return np.frombuffer(body, dtype=np.uint8).reshape(shape)


def labels(row):
    tags = set(row["styles"]) | {row["category"]}
    if row["category"] not in CATEGORIES or tags-set(LABELS)-{"with_sleeves"}:
        raise ValueError("unknown clothing design tag")
    return [float(k in tags) for k in LABELS]


def records(root: Path, split: str):
    idx = json.loads((root/"index.json").read_text())
    rows = idx["cases"]
    side = idx["side"]
    if (idx["format"] != "wear-maps-v1" or idx["band_voxels"] != BAND or
            idx["cameras"] != ["front", "right", "back"] or idx["extent"] != [1.92, .96, 1.92] or
            idx["center"] != [0., 0., .86] or side % 16 or not 64 <= side <= 384 or
            len(set(r["id"] for r in rows)) != len(rows) or len(set(r["source"] for r in rows)) != len(rows)):
        raise ValueError("unexpected image or geometry schema")
    allowed = {"train", "val"} if idx["supervised"] else {"test"}
    if split not in allowed or any(row["split"] not in allowed for row in rows):
        raise ValueError("invalid supervision split")
    items = [r for r in rows if r["split"] == split]
    if not items:
        raise ValueError("empty image dataset")
    for row in items:
        if Path(row["id"]).name != row["id"] or row["id"] in {".", "..", ""}:
            raise ValueError("invalid drape ID")
    return side, items


def conv(a, b, stride=1, k=3):
    return nn.Sequential(nn.Conv2d(a, b, k, stride, padding=k//2, bias=False),
                         nn.BatchNorm2d(b), nn.SiLU())


class Block(nn.Module):
    def __init__(self, a, b, stride=1):
        super().__init__()
        self.recompute = False
        self.proj = conv(a, b, stride)
        self.body = nn.Sequential(conv(b, b), nn.Conv2d(b, b, 3, padding=1, bias=False), nn.BatchNorm2d(b))

    def forward(self, x):
        if self.recompute and self.training and torch.is_grad_enabled():
            from .budget import recompute
            return recompute(self, self._body, x)
        return self._body(x)

    def _body(self, x):
        x = self.proj(x)
        return F.silu(x + self.body(x))


class WearField(nn.Module):
    """Predict one narrow-band unsigned field from aligned views, not an RGB texture."""
    def __init__(self, n=160, width=24):
        super().__init__()
        if n%16 or not 64 <= n <= 384 or not 8 <= width <= 96:
            raise ValueError("invalid garment dimensions")
        self.side = n
        self.width = w = width
        z, x = torch.meshgrid(torch.linspace(1, -1, n), torch.linspace(-1, 1, n), indexing="ij")
        self.register_buffer("coords", torch.stack([z, x, x.abs()])[None])
        # A row of the right-hand image spans camera depths, not X positions.
        # Preserve that order and the position of the centre plane.
        self.side_rows = nn.Sequential(nn.Conv2d(n//4, w, (5, 1), padding=(2, 0), bias=False),
                                       nn.BatchNorm2d(w), nn.SiLU(), nn.Conv2d(w, w//2, 1))
        self.side_net = nn.Sequential(conv(2, 8), conv(8, 8), nn.Conv2d(8, 1, 1))
        self.input = Block(7+w//2, w)
        self.down = nn.ModuleList([Block(a*w, b*w, 2) for a, b in [(1, 2), (2, 3), (3, 4), (4, 6)]])
        self.bottleneck = Block(6*w, 6*w)
        self.up = nn.ModuleList([Block((a+b)*w, b*w) for a, b in [(6, 4), (4, 3), (3, 2), (2, 1)]])
        self.tags = nn.Sequential(nn.Linear(w*6, w*4), nn.SiLU(), nn.Linear(w*4, len(LABELS)))
        self.head = nn.Sequential(conv(w, w*3), nn.Conv2d(3*w, n//2, 1))

    def forward(self, views):
        n = self.side
        front, side, back = views.split(1, 1)
        back = back.flip(-1)
        fg = torch.cat([front, back], 1)
        mask = (fg > .05).to(fg.dtype)
        lateral = side[:, :, :, n//4:3*n//4]
        side_mask = (lateral > .05).to(fg.dtype)
        rays = torch.cat([lateral, side_mask], 1)
        rows = F.avg_pool2d(rays, (1, 4)).transpose(1, 2).flatten(2).transpose(1, 2).unsqueeze(3)
        rows = self.side_rows(rows).expand(-1, -1, -1, n)
        bias = self.side_net(rays).transpose(1, 3)
        x = self.input(torch.cat([fg, mask, self.coords.expand(views.shape[0], -1, -1, -1), rows], 1))
        skips = []
        for encoder in self.down:
            skips.append(x)
            x = encoder(x)
        x = self.bottleneck(x)
        tags = self.tags(x.mean((2, 3)))
        for decoder, skip in zip(self.up, reversed(skips)):
            x = F.interpolate(x, scale_factor=2., mode="nearest")
            x = decoder(torch.cat([x, skip], 1))
        field = torch.sigmoid(self.head(x)+bias-3.)
        return field, tags


def augment(x, target):
    """Shading, front-only, graphic flats and drawing contrast. Never use target depth to set a pixel."""
    def noise():
        return torch.rand(len(x), 1, 1, 1, device=x.device)
    flip = noise() < .5
    front, side, back = x.split(1, 1)
    fb = torch.cat((front, back), 1)
    fb = torch.where(flip, fb.flip(-1), fb)
    target = torch.where(flip, target.flip(-1), target)
    mode = noise()
    x = torch.cat([fb[:, :1], side*(mode > .28), fb[:, 1:]*(mode > .38)], 1)
    flat = (x > .06).float()
    x = torch.where(noise() < .3, flat*(.58+noise()*.42), x)
    return (x*(.72+.48*noise())).clamp(0, 1), target


def loss(scores, classes, raw, tags):
    # Scores approximate 1 - clamp(unsigned distance / band). Per-example
    # normalization avoids giving a long skirt more weight than a short top.
    y = 1.-raw.float()*(1./255.)
    err = (scores-y).square()
    area = y.flatten(1).sum(1).clamp_min(1.)
    geometry = ((err*(1.+2.*y)).flatten(1).sum(1)/area).mean()
    count = len(CATEGORIES)
    semantics = F.cross_entropy(classes[:, :count], tags[:, :count].argmax(1))
    semantics = semantics+F.binary_cross_entropy_with_logits(classes[:, count:], tags[:, count:])
    return geometry + .02*semantics, geometry.detach(), semantics.detach()


def load_model(path: Path) -> WearField:
    obj = torch.load(path, weights_only=True, map_location="cpu")
    cfg = obj["config"]
    if (obj["format"] != FORMAT or cfg["format"] != FORMAT or
            tuple(cfg["labels"]) != LABELS or cfg["band"] != BAND):
        raise ValueError("incompatible garment model")
    net = WearField(cfg["side"], cfg["width"])
    net.load_state_dict(obj["state"])
    return net.eval()
