from __future__ import annotations
import hashlib
from typing import Literal
import numpy as np
import torch
from torch import nn, Tensor
from torch.nn import functional as F
from pydantic import Field, model_validator
from ..schema import Strict

class GeometryConfig(Strict):
    resolution: int = Field(default=24, ge=16, le=128)
    channels: int = Field(default=16, ge=4, le=256)
    latent: int = Field(default=8, ge=2, le=64)
    text_dim: int = Field(default=128, ge=32, le=4096)
    truncation: float = Field(default=.3, gt=0, le=1)
    conditioning: Literal['global','spatial_anchor'] = 'global'
    @model_validator(mode='after')
    def valid(self) -> GeometryConfig:
        if self.resolution % 4: raise ValueError('resolution must be divisible by four')
        return self


def text_features(prompts: list[str], size: int, device: torch.device) -> Tensor:
    a=np.zeros((len(prompts),size),dtype=np.float32)
    for i,p in enumerate(prompts):
        if not p.strip() or len(p)>4096: raise ValueError('invalid geometry prompt')
        s=' '+p.casefold()+' '
        for token in s.split()+[s[j:j+3] for j in range(len(s)-2)]:
            h=int.from_bytes(hashlib.blake2b(token.encode(),digest_size=8).digest(),'little'); a[i,h%size]+=1
    return F.normalize(torch.from_numpy(a).to(device),dim=-1)

class GeometryExpert(nn.Module):
    def __init__(self, cfg: GeometryConfig) -> None:
        super().__init__(); self.cfg=cfg; c,l=cfg.channels,cfg.latent
        self.encoder=nn.Sequential(nn.Conv3d(1,c,3,padding=1),nn.SiLU(),nn.Conv3d(c,c,4,2,1),nn.SiLU(),nn.Conv3d(c,l,4,2,1),nn.Tanh())
        self.decoder=nn.Sequential(nn.ConvTranspose3d(l,c,4,2,1),nn.SiLU(),nn.ConvTranspose3d(c,c,4,2,1),nn.SiLU(),nn.Conv3d(c,1,3,padding=1))
        self.condition=nn.Sequential(nn.Linear(cfg.text_dim+1,c),nn.SiLU(),nn.Linear(c,c))
        self.anchor_net=nn.Sequential(nn.Linear(cfg.text_dim,4*c),nn.SiLU(),nn.Linear(4*c,l*4**3)) if cfg.conditioning=='spatial_anchor' else None
        self.flow_in=nn.Conv3d(l+3+(l if self.anchor_net is not None else 0),c,3,padding=1)
        self.flow=nn.Sequential(nn.SiLU(),nn.Conv3d(c,c,3,padding=1),nn.SiLU(),nn.Conv3d(c,l,3,padding=1))
        n=cfg.resolution//4; q=torch.linspace(-1,1,n)
        self.register_buffer('coords',torch.stack(torch.meshgrid(q,q,q,indexing='ij'))[None],persistent=False)
    def encode(self, field: Tensor) -> Tensor: return self.encoder((field/self.cfg.truncation).clamp(-1,1))
    def decode(self, latent: Tensor) -> Tensor: return self.decoder(latent)*self.cfg.truncation
    def anchor(self, condition: Tensor) -> Tensor | None:
        if self.anchor_net is None:return None
        a=self.anchor_net(condition).reshape(len(condition),self.cfg.latent,4,4,4)
        return resize_prior(a, self.cfg.resolution//4).tanh()
    def velocity(self, z: Tensor, t: Tensor, condition: Tensor, anchor: Tensor|None=None) -> Tensor:
        cond=self.condition(torch.cat((condition,t[:,None]),1))[:,:,None,None,None]
        parts=[z,self.coords.expand(len(z),-1,-1,-1,-1)]
        if self.anchor_net is not None:
            if anchor is None:raise ValueError('spatial conditioning requires anchor')
            parts.append(anchor)
        return self.flow(self.flow_in(torch.cat(parts,1))+cond)
    def codec_loss(self, field: Tensor) -> Tensor:
        pred=self.decode(self.encode(field)); target=field.clamp(-self.cfg.truncation,self.cfg.truncation)
        inside=(field<0).float(); outside=1-inside
        weight=.5*inside/inside.mean().clamp_min(.001)+.5*outside/outside.mean().clamp_min(.001)
        near=1+2*(target.abs()<.15).float()
        return (weight*near*(pred-target).abs()).mean()+.10*(weight*F.binary_cross_entropy_with_logits(-pred*20,inside,reduction='none')).mean()
    def flow_loss(self, field: Tensor, condition: Tensor) -> Tensor:
        with torch.no_grad(): z1=self.encode(field)
        anchor=self.anchor(condition)
        anchor_loss=F.mse_loss(anchor,z1) if anchor is not None else z1.new_zeros(())
        fixed=anchor.detach() if anchor is not None else None
        target=z1-fixed if fixed is not None else z1
        z0=torch.randn_like(z1)*(.25 if fixed is not None else 1.); t=torch.rand(len(z1),device=z1.device); tv=t[:,None,None,None,None]
        return F.mse_loss(self.velocity(z0+(target-z0)*tv,t,condition,fixed),target-z0)+anchor_loss
    @torch.inference_mode()
    def sample(self, prompt: str, steps: int, seed: int, *, integrator: str='euler', max_steps: int=512) -> np.ndarray:
        if not 1<=steps<=max_steps or integrator not in ('euler','heun'): raise ValueError('invalid sampling budget or integrator')
        d=next(self.parameters()).device; n=self.cfg.resolution//4
        # Same seed is comparable across device and step counts at initialization.
        rng=torch.Generator(device='cpu').manual_seed(seed)
        z=torch.randn((1,self.cfg.latent,n,n,n),generator=rng).to(d); cond=text_features([prompt],self.cfg.text_dim,d)
        anchor=self.anchor(cond)
        if anchor is not None:z=z*.25
        for i in range(steps):
            t=torch.tensor([i/steps],device=d); v=self.velocity(z,t,cond,anchor)
            if integrator=='heun': v=(v+self.velocity(z+v/steps,t+1/steps,cond,anchor))/2
            z=z+v/steps
        field=self.decode(z+anchor if anchor is not None else z)[0,0].cpu().numpy().copy()
        # The finite asset domain is specified to be empty at its outer boundary.
        for axis in range(3):
            edge=np.moveaxis(field,axis,0); edge[[0,-1]]=self.cfg.truncation
        return field


def resize_prior(x: Tensor, size: int) -> Tensor:
    """Upsample a cubic prior with aligned endpoints."""
    if not torch.are_deterministic_algorithms_enabled():
        return F.interpolate(x, size=(size,)*3, mode="trilinear", align_corners=True)
    # Native CUDA trilinear backward uses atomic additions. Separable linear
    # maps have a deterministic transpose and need only a small 4 x size basis.
    n = x.shape[-1]
    source = torch.arange(n, device=x.device, dtype=x.dtype)
    target = torch.linspace(0, n-1, size, device=x.device, dtype=x.dtype)
    weights = (1 - (source[:, None] - target).abs()).clamp_min(0)
    for axis in (2, 3, 4):
        x = (x.transpose(axis, -1) @ weights).transpose(axis, -1)
    return x
