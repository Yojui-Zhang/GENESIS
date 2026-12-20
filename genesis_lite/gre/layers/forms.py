"""Trainable, text-conditioned, continuous coarse geometry. No exemplar retrieval at inference."""
from __future__ import annotations

from dataclasses import dataclass
import math
from pathlib import Path
import json
import re

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

from ..data import digest
from .region_modulation import ModulatedRegion
from ..model import text_features

FORM='metric-latent-flow-v1'
CODEC='metric-field-codec-v1'
SIDE=32
PITCH=2/(SIDE-1)
SCALE=PITCH*3.5
LATENT=12
TEXT=512
PROMPTS=Path('configs/household_prompts.json')


def rearrange(x: torch.Tensor,inverse: bool=False,*,side: int=SIDE) -> torch.Tensor:
    n=side//4
    if inverse:
        return x.reshape(-1,4,4,4,n,n,n).permute(0,4,1,5,2,6,3).reshape(-1,1,side,side,side)
    return x.reshape(-1,n,4,n,4,n,4).permute(0,2,4,6,1,3,5).reshape(-1,64,n,n,n)


class Local(nn.Module):
    def __init__(self,width: int):
        super().__init__()
        self.layers=nn.Sequential(nn.SiLU(),nn.Conv3d(width,width,3,padding=1),
                                  nn.SiLU(),nn.Conv3d(width,width,1))

    def forward(self,x: torch.Tensor) -> torch.Tensor:
        return x+self.layers(x)


class MetricCodec(nn.Module):
    def __init__(self,width: int=64):
        super().__init__()
        self.encoder=nn.Sequential(nn.Conv3d(64,width,1),Local(width),Local(width),
                                   nn.Conv3d(width,LATENT-1,1),nn.Tanh())
        self.decoder=nn.Sequential(nn.Conv3d(LATENT,width,1),Local(width),Local(width),
                                   nn.Conv3d(width,64,1))
        self.width=width

    def encode(self,x: torch.Tensor) -> torch.Tensor:
        patches=rearrange((x/SCALE).clamp(-1,1))
        # Pass through the low frequency signed distance; learn local detail.
        mean=patches.mean(dim=1,keepdim=True)
        return torch.cat((mean,self.encoder(patches)),dim=1)

    def decode(self,z: torch.Tensor) -> torch.Tensor:
        return SCALE*rearrange(self.decoder(z)+z[:,:1],inverse=True)

    def forward(self,x: torch.Tensor) -> torch.Tensor:
        latent=self.encode(x)
        if self.training:
            latent=latent+.012*torch.randn_like(latent)
        return self.decode(latent)


def reconstruction(pred: torch.Tensor,target: torch.Tensor) -> torch.Tensor:
    """Loss on metric distances and derivatives; no surface extraction in this objective."""
    delta=(pred-target.clamp(-SCALE,SCALE))/PITCH
    weight=.05+(1-target.abs()/SCALE).clamp(0,1).square()
    terms=(delta.square()+.01**2).sqrt()
    for d in (2,3,4):
        terms=terms+.24*(delta-delta.roll(1,d)).abs()
    return ((terms*weight).flatten(1).sum(1)/weight.flatten(1).sum(1)).mean()


class FiLMBlock(nn.Module):
    def __init__(self,width: int):
        super().__init__()
        self.modulate=nn.Linear(128,2*width)
        self.norm=nn.GroupNorm(8,width,affine=False)
        self.body=nn.Sequential(nn.SiLU(),nn.Conv3d(width,width,3,padding=1),
                                nn.GroupNorm(8,width),nn.SiLU(),nn.Conv3d(width,width,3,padding=1))

    def forward(self,x: torch.Tensor,h: torch.Tensor) -> torch.Tensor:
        gain,bias=self.modulate(h)[:,:,None,None,None].chunk(2,dim=1)
        return x+self.body((1+gain)*self.norm(x)+bias)


# Adapted from Transformers 4.57.6 modeling_dinov2.py, Apache-2.0.
# Copyright 2023 Meta AI and The HuggingFace Inc. team. All rights reserved.
# See third_party/transformers/LICENSE. GENESIS fuses the second pre-norm
# residual, SwiGLU and LayerScale, omits drop path and starts at identity.
class RegionFeedForward(nn.Module):
    def __init__(self, channels: int, *, plain=False):
        super().__init__()
        hidden = (4 * channels * 2 // 3 + 7) // 8 * 8
        self.norm = nn.LayerNorm(channels, eps=1e-6)
        self.plain = plain
        if plain:
            hidden = 3 * hidden // 2
        self.weights_in = nn.Linear(channels, hidden if plain else 2 * hidden)
        self.weights_out = nn.Linear(hidden, channels)
        self.gain = nn.Parameter(torch.zeros(channels))

    def forward(self, tokens):
        if self.plain:
            return tokens + self.gain * self.weights_out(F.silu(self.weights_in(self.norm(tokens))))
        gate, value = self.weights_in(self.norm(tokens)).chunk(2, dim=-1)
        return tokens + self.gain * self.weights_out(F.silu(gate) * value)


class RegionAttention(nn.Module):
    """Exchange information among the 64 coarse locations, not all 8³ fine cells."""
    def __init__(self, channels: int, *, swiglu: bool = False, plain=False):
        super().__init__()
        self.norm = nn.LayerNorm(channels)
        self.qkv = nn.Linear(channels, 3*channels)
        self.out = nn.Linear(channels, channels)
        nn.init.zeros_(self.out.weight)
        nn.init.zeros_(self.out.bias)
        self.scale = (channels//4)**-.5
        # Keep CPU data/noise draws paired with the attention-only run.
        self.ff = None
        if swiglu or plain:
            with torch.random.fork_rng(devices=[]):
                self.ff = RegionFeedForward(channels, plain=plain)

    def update(self, tokens):
        q, k, v = self.qkv(self.norm(tokens)).reshape(tokens.shape[0], 64, 3, 4, -1).permute(2,0,3,1,4).unbind(0)
        weights = ((q @ k.transpose(-1, -2))*self.scale).softmax(-1)
        return self.out((weights @ v).transpose(1, 2).reshape_as(tokens))

    def forward(self, x):
        tokens = x.flatten(2).transpose(1, 2)
        update = self.update(tokens)
        if self.ff is None:
            return x + update.transpose(1, 2).reshape_as(x)
        return self.ff(tokens + update).transpose(1, 2).reshape_as(x)


class FormFlow(nn.Module):
    """Global spatial condition at 4³ and local corrections at 8³."""
    def __init__(self,width: int=32, *, attention: bool=False, region_swiglu: bool=False, region_variant=None):
        super().__init__()
        if region_variant is not None and (region_variant not in ("plain", "modulated") or not attention or region_swiglu):
            raise ValueError("invalid region variant")
        if region_swiglu and not attention:
            raise ValueError("region_swiglu requires region_attention")
        if width not in (16,24,32,48,64):
            raise ValueError('unsupported flow width')
        self.width=width
        self.register_buffer('freq',math.pi*torch.arange(1,9,dtype=torch.float),persistent=False)
        axis=torch.linspace(-1,1,8)
        self.register_buffer('xyz',torch.stack(torch.meshgrid(axis,axis,axis,indexing='ij'))[None],persistent=False)
        self.text=nn.Sequential(nn.Linear(TEXT,128),nn.SiLU(),nn.Linear(128,128))
        self.time=nn.Sequential(nn.Linear(17,128),nn.SiLU(),nn.Linear(128,128))
        self.spatial=nn.Linear(128,16*4**3)
        self.inlet=nn.Conv3d(LATENT+3,width,3,padding=1)
        self.high=FiLMBlock(width)
        self.down=nn.Conv3d(width,2*width-16,2,2)
        self.center=nn.ModuleList(FiLMBlock(2*width) for _ in range(3))
        self.up=nn.ConvTranspose3d(2*width,width,2,2)
        self.low=FiLMBlock(width)
        self.head=nn.Sequential(nn.GroupNorm(8,width),nn.SiLU(),nn.Conv3d(width,LATENT,3,padding=1))
        nn.init.zeros_(self.head[-1].weight)
        nn.init.zeros_(self.head[-1].bias)
        self.exchange = RegionAttention(2*width, swiglu=region_swiglu, plain=region_variant=="plain") if attention else nn.Identity()
        if region_variant == "modulated":
            with torch.random.fork_rng(devices=[]):
                self.exchange = ModulatedRegion(2 * width, self.exchange)

    @classmethod
    def from_checkpoint(cls, data):
        config = data["config"]
        if "backbone" in config:
            from .structure_flow import CHANNELS, VERSION, StructureFlow
            if (config["backbone"] != VERSION or data.get("format") != "patch-flow-v1"
                    or config.get("width") != CHANNELS or data["width"] != CHANNELS
                    or any(config.get(k) for k in ("region_attention", "region_variant", "region_swiglu"))):
                raise ValueError("incompatible structure flow")
            return StructureFlow()
        return cls(data["width"], attention=data["config"].get("region_attention", False),
                   region_swiglu=data["config"].get("region_swiglu", False),
                   region_variant=data["config"].get("region_variant"))

    def forward(self,z: torch.Tensor,t: torch.Tensor,c: torch.Tensor) -> torch.Tensor:
        phase=t[:,None]*self.freq
        text=self.text(c*8.)
        h=self.time(torch.cat([t[:,None],phase.sin(),phase.cos()],1))+text
        bias=self.spatial(text).reshape(-1,16,4,4,4)
        x=self.inlet(torch.cat((z,self.xyz.expand(z.shape[0],-1,-1,-1,-1)),dim=1))
        skip=self.high(x,h)
        x=torch.cat([self.down(skip),bias],dim=1)
        for op in self.center:
            x=op(x,h)
        region = self.exchange(x, h) if isinstance(self.exchange, ModulatedRegion) else self.exchange(x)
        return self.head(self.low(skip+self.up(region),h))


@dataclass
class FormBatch:
    field: torch.Tensor
    words: torch.Tensor
    objects: list[str]


def records(root: Path,split: str) -> list[dict]:
    if split not in {'train','val','test','unseen'}:
        raise ValueError('invalid dataset split')
    m=json.loads((root/'manifest.json').read_text())
    if m['format']!='household-tsdf-v1' or m['side']!=SIDE or m['axis']!='x,-z,y':
        raise ValueError('bad field dataset')
    seen=set()
    supervised=set()
    novel=set()
    examples=[]
    for row in m['records']:
        if 'rejected' in row:
            continue
        src=row['source']
        if not re.fullmatch('njc-household-[0-9]{5}',src['id']):
            raise ValueError('invalid object ID')
        for k in [src['id'],src['sha256'],row['hashes']['field.npy']]:
            if k in seen:
                raise ValueError('repeated shape')
            seen.add(k)
        (novel if src['split']=='unseen' else supervised).add(src['object'])
        if src['split']==split:
            examples.append(row)
    if not examples or novel & supervised:
        raise ValueError('empty or leaking split')
    return examples


def learning_batch(root: Path,split: str,device: torch.device) -> FormBatch:
    if split not in ('train','val'):
        raise ValueError('evaluation-only split')
    terms=json.loads(PROMPTS.read_text())
    names,fields,prompts=[],[],[]
    for row in records(root,split):
        src=row['source']
        path=root/src['id']/'field.npy'
        if not path.resolve().is_relative_to(root.resolve()) or digest(path)!=row['hashes']['field.npy']:
            raise ValueError('untrusted field')
        v=np.load(path,allow_pickle=False)
        if v.shape!=(SIDE,)*3 or not np.isfinite(v).all():
            raise ValueError('invalid geometry')
        fields.append(v)
        key=src['object']
        names.append(key)
        prompts.extend([key,src['caption'],*terms[key][:2]])
    features=text_features(prompts,TEXT,device).reshape(-1,4,TEXT)
    return FormBatch(torch.from_numpy(np.stack(fields)[:,None]).to(device),features,names)


def augment(x: torch.Tensor,symmetry: int) -> torch.Tensor:
    if not 0<=symmetry<8:
        raise ValueError('invalid symmetry')
    x=torch.rot90(x,symmetry%4,dims=(2,3))
    return x.flip(2) if symmetry>=4 else x


def load_codec(path: Path) -> MetricCodec:
    data=torch.load(path,map_location='cpu',weights_only=True)
    if data['format']!=CODEC:
        raise ValueError('codec version')
    net=MetricCodec(data['width'])
    net.load_state_dict(data['state'])
    return net.eval()
