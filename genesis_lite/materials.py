from __future__ import annotations
from pathlib import Path
from typing import Sequence, Literal
import hashlib, io, json, math
import numpy as np
from PIL import Image
import torch
from torch import Tensor, nn
import torch.nn.functional as F
from .io import atomic_bytes
from .schema import Strict, Material
from pydantic import Field

CHANNELS=8

def srgb_to_linear(a: np.ndarray) -> np.ndarray:
    return np.where(a<=.04045,a/12.92,((a+.055)/1.055)**2.4)

def linear_to_srgb(a: np.ndarray) -> np.ndarray:
    a=np.clip(a,0,1);return np.where(a<=.0031308,12.92*a,1.055*a**(1/2.4)-.055)

def normalize_maps(a: Tensor) -> Tensor:
    if a.ndim!=4 or a.shape[1]!=CHANNELS: raise ValueError('expected Bx8xHxW material')
    n=a[:,5:]*2-1
    n=torch.cat((n[:,:2],n[:,2:].clamp_min(1e-4)),1)
    n=F.normalize(n,dim=1,eps=1e-6)
    return torch.cat((a[:,:5].clamp(0,1),(n+1)/2),1)

class MaterialRecord(Strict):
    asset_id: str=Field(min_length=1)
    prompt: str=Field(min_length=1)
    albedo: str
    roughness: str
    metallic: str | None=None
    metallic_constant: float | None=Field(default=None,ge=0,le=1)
    normal: str
    normal_convention: str='opengl'
    license: str=Field(min_length=1)
    geometry_summary: dict | None=None
    split: str='train'

    def load(self, root: Path, size: int) -> Tensor:
        if self.split not in ('train','val','test') or self.normal_convention not in ('opengl','directx'):
            raise ValueError('invalid split or normal convention')
        if (self.metallic is None)==(self.metallic_constant is None):raise ValueError('explicit metallic map or constant required')
        dimensions=[]
        def read(name: str, mode: str) -> np.ndarray:
            p=(root/name).resolve()
            if not p.is_relative_to(root.resolve()):raise ValueError('material path escapes dataset')
            with Image.open(p) as im:
                dimensions.append(im.size)
                a=np.array(im.convert(mode).resize((size,size),Image.Resampling.BILINEAR),dtype=np.float32)/255
                return a[...,None] if a.ndim==2 else a
        albedo=srgb_to_linear(read(self.albedo,'RGB'));rough=read(self.roughness,'L')
        metal=read(self.metallic,'L') if self.metallic else np.full((size,size,1),self.metallic_constant,dtype=np.float32)
        normal=read(self.normal,'RGB')
        if len(set(dimensions))!=1:raise ValueError('maps must be aligned at matching source resolution')
        if self.normal_convention=='directx':normal[...,1]=1-normal[...,1]
        return normalize_maps(torch.from_numpy(np.concatenate((albedo,rough,metal,normal),-1)).permute(2,0,1)[None])[0]


def records(path: Path, split: str) -> list[MaterialRecord]:
    result=[MaterialRecord.model_validate_json(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()]
    groups:dict[str,str]={}
    for r in result:
        if r.asset_id in groups and groups[r.asset_id]!=r.split:raise ValueError('asset group leaks across splits')
        groups[r.asset_id]=r.split
    return [r for r in result if r.split==split]


def lock_albedo_mean(maps:Tensor,color:tuple[float,float,float])->Tensor:
    """Optional exact mean linear-albedo constraint; not a perceptual appearance guarantee under lighting."""
    if maps.ndim!=3 or maps.shape[0]!=8 or not torch.isfinite(maps).all():raise ValueError('invalid maps')
    out=maps.clone();base=out[:3].clamp_min(1e-6);target=torch.tensor(color,dtype=base.dtype,device=base.device)[:,None,None]
    low=torch.zeros_like(target);high=torch.full_like(target,1e6)
    for _ in range(48):
        mid=(low+high)/2;mean=(base*mid).clamp(0,1).mean((1,2),keepdim=True);low=torch.where(mean<target,mid,low);high=torch.where(mean>=target,mid,high)
    result=(base*((low+high)/2)).clamp(0,1);result=torch.where(target==0,0.,torch.where(target==1,1.,result));out[:3]=result
    if not torch.allclose(result.mean((1,2)),target[:,0,0],atol=2e-4,rtol=0):raise ValueError('albedo constraint failed')
    return out


def commit_maps(maps: Tensor, assets: Path, material: Material) -> Material:
    if not torch.isfinite(maps).all(): raise ValueError('nonfinite material')
    a=normalize_maps(maps.detach().cpu()[None])[0].permute(1,2,0).numpy()
    paths={}
    for name,arr in [('texture',linear_to_srgb(a[...,:3])),('roughness_map',a[...,3]),('metallic_map',a[...,4]),('normal_map',a[...,5:])]:
        buf=io.BytesIO();Image.fromarray(np.rint(np.clip(arr,0,1)*255).astype(np.uint8)).save(buf,format='PNG');raw=buf.getvalue();key=hashlib.sha256(raw).hexdigest()+'.png'
        atomic_bytes(assets/key,raw);paths[name]=key
    return Material.model_validate({**material.model_dump(),**paths})

class WorldEncoder(nn.Module):
    """Order-sensitive textual and topology-independent spatial representation shared by pointer and appearance."""
    def __init__(self,width: int)->None:
        super().__init__();self.embedding=nn.Embedding(257,width,padding_idx=0);self.gru=nn.GRU(width,width,batch_first=True);self.spatial=nn.Linear(10,width);self.color=nn.Linear(3,width,bias=False);self.norm=nn.LayerNorm(width)
    def forward(self,text: Tensor,geometry: Tensor,color:Tensor|None=None)->Tensor:
        h,_=self.gru(self.embedding(text));idx=text.ne(0).sum(1).clamp_min(1)-1
        z=h[torch.arange(len(text),device=text.device),idx]+self.spatial(geometry)
        if color is not None:z=z+self.color(color)
        return self.norm(z)


def encode_text(texts: Sequence[str], limit: int, device: torch.device)->Tensor:
    rows=[[b+1 for b in s.encode('utf-8')] for s in texts]
    if not rows or any(not row or len(row)>limit for row in rows):raise ValueError('text exceeds native world token budget')
    size=max(map(len,rows));return torch.tensor([r+[0]*(size-len(r)) for r in rows],device=device)


def spatial_features(summary: dict)->list[float]:
    a=np.asarray(summary['aabb_m'],dtype=np.float32);com=np.asarray(summary['center_of_mass_m'],dtype=np.float32)
    v=[*np.log1p(a[1]-a[0]),*np.arcsinh((a[1]+a[0])/2),*np.arcsinh(com),math.log1p(float(summary['dof']))]
    if len(v)!=10 or not np.isfinite(v).all():raise ValueError('bad spatial summary')
    return list(map(float,v))

class NativeConfig(Strict):
    width: int=Field(default=96,ge=16)
    channels: int=Field(default=32,ge=8,multiple_of=8)
    latent: int=Field(default=8,ge=4)
    size: int=Field(default=64,ge=16,multiple_of=4)
    text_limit: int=Field(default=2048,ge=32)
    objective: Literal['legacy','balanced']='balanced'

class MaterialDecoder(nn.Module):
    def __init__(self,latent:int,channels:int)->None:
        super().__init__();self.net=nn.Sequential(nn.ConvTranspose2d(latent,channels,4,2,1),nn.SiLU(),nn.ConvTranspose2d(channels,CHANNELS,4,2,1))
        with torch.no_grad():
            self.net[-1].weight[:,5:].mul_(.05);self.net[-1].bias[5:].zero_()
    def forward(self,z:Tensor)->Tensor:
        raw=self.net(z)
        # A positive normal hemisphere avoids unstable near-zero decoded vectors around neutral RGB.
        n=F.normalize(torch.cat((raw[:,5:7].tanh(),F.softplus(raw[:,7:])+0.25),1),dim=1,eps=1e-6)
        return torch.cat((raw[:,:5].sigmoid(),(n+1)/2),1)

class LatentMaterial(nn.Module):
    def __init__(self,c: NativeConfig)->None:
        super().__init__();h=c.channels;self.objective=c.objective
        self.encode=nn.Sequential(nn.Conv2d(CHANNELS,h,4,2,1),nn.SiLU(),nn.Conv2d(h,c.latent,4,2,1))
        self.decode=MaterialDecoder(c.latent,h)
        self.cond=nn.Sequential(nn.Linear(c.width+1,h),nn.SiLU(),nn.Linear(h,h))
        self.in_conv=nn.Conv2d(c.latent,h,3,padding=1);self.body=nn.Sequential(nn.GroupNorm(8,h),nn.SiLU(),nn.Conv2d(h,h,3,padding=1),nn.GroupNorm(8,h),nn.SiLU(),nn.Conv2d(h,c.latent,3,padding=1))
    def velocity(self,x: Tensor,t: Tensor,condition: Tensor)->Tensor:
        z=self.cond(torch.cat((condition,t[:,None]),1));return self.body(self.in_conv(x)+z[:,:,None,None])
    def loss(self, maps: Tensor, condition: Tensor)->tuple[Tensor,Tensor]:
        z=self.encode(maps);decoded=normalize_maps(self.decode(z));recon=(F.l1_loss(decoded[:,:3],maps[:,:3])+F.l1_loss(decoded[:,3:4],maps[:,3:4])+F.l1_loss(decoded[:,4:5],maps[:,4:5])+(1-((decoded[:,5:]*2-1)*(maps[:,5:]*2-1)).sum(1).clamp(-1,1)).mean())/4
        if self.objective=='balanced':
            # Metallic is often sparse; a class-balanced continuous BCE plus mean constraint prevents a uniform .5 solution.
            p=decoded[:,4:5].clamp(1e-5,1-1e-5); y=maps[:,4:5]
            prevalence=y.mean().detach().clamp(.15,.85)
            weight=y*(.5/prevalence)+(1-y)*(.5/(1-prevalence))
            metal=(F.binary_cross_entropy(p,y,reduction='none')*weight).mean()
            mean_error=F.l1_loss(p.mean((2,3)),y.mean((2,3)))
            detail=F.l1_loss(decoded[:,:4,:,1:]-decoded[:,:4,:,:-1],maps[:,:4,:,1:]-maps[:,:4,:,:-1])+F.l1_loss(decoded[:,:4,1:,:]-decoded[:,:4,:-1,:],maps[:,:4,1:,:]-maps[:,:4,:-1,:])
            recon=recon+.35*metal+.25*mean_error+.15*detail
        noise=torch.randn_like(z);t=torch.rand(len(z),device=z.device);target=z.detach()-noise
        state=noise+t[:,None,None,None]*target
        flow=F.mse_loss(self.velocity(state,t,condition),target)
        return recon,flow
    @torch.inference_mode()
    def sample(self,condition: Tensor,size: int,steps: int,seed: int,latent: int,integrator: Literal['euler','heun']='euler')->Tensor:
        if steps<1 or size%4 or size<16 or not 0<=seed<2**63 or integrator not in ('euler','heun'):raise ValueError('invalid sampling parameters')
        gen=torch.Generator(device=condition.device).manual_seed(seed)
        x=torch.randn((len(condition),latent,size//4,size//4),device=condition.device,generator=gen)
        for i in range(steps):
            t=torch.full((len(x),),i/steps,device=x.device);v=self.velocity(x,t,condition)
            if integrator=='heun':
                next_t=torch.full_like(t,(i+1)/steps);v=(v+self.velocity(x+v/steps,next_t,condition))/2
            x=x+v/steps
        return normalize_maps(self.decode(x))

class NativeModel(nn.Module):
    def __init__(self,cfg: NativeConfig)->None:
        super().__init__();self.cfg=cfg;self.world=WorldEncoder(cfg.width);self.query=nn.Linear(cfg.width,cfg.width);self.material=LatentMaterial(cfg)
    def count(self)->int:return sum(p.numel() for p in self.parameters())
    def condition(self,texts: Sequence[str],geo: Tensor,color:Tensor|None=None)->Tensor:
        return self.world(encode_text(texts,self.cfg.text_limit,geo.device),geo,color)
    def rank(self,prompt: str,names: list[str],geo: Tensor)->Tensor:
        q=self.query(self.condition([prompt],torch.zeros((1,10),device=geo.device)))
        entries=self.condition(names,geo);return (q@entries.T)/math.sqrt(self.cfg.width)
