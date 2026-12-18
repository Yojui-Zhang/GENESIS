from __future__ import annotations

from pathlib import Path
import io
import math
import time
import numpy as np
import torch
from torch import nn, Tensor
from torch.nn import functional as F
from ..config import Settings
from ..io import atomic_bytes
from ..memory import MemoryManager
from .data import ShapeDataset, ShapeRecord, digest, write_records
from .field import validate_field, save_field, mesh_from_field, topology
from .model import text_features


def query_grid(field:Tensor,points:Tensor)->Tensor:
    # Torch indexes W/H/D, but GRE stores x/y/z in array order.
    return F.grid_sample(field,points.flip(-1)[:,None,None],mode='bilinear',padding_mode='border',align_corners=True)[:,0,0,0]


def resize_field(field:Tensor,resolution:int)->Tensor:
    return F.interpolate(field,size=(resolution,)*3,mode='trilinear',align_corners=True)


class ContinuousDetail(nn.Module):
    """Bounded coordinate residual over a committed coarse field, not a new view-dependent draw."""
    def __init__(self,coarse:int=24,width:int=64,text_dim:int=128)->None:
        super().__init__()
        if not 8<=coarse<=128 or not 8<=width<=512 or not 32<=text_dim<=4096:raise ValueError('invalid detail configuration')
        self.coarse=coarse;self.width=width;self.text_dim=text_dim
        self.condition=nn.Linear(text_dim,16)
        self.net=nn.Sequential(nn.Linear(3+1+3+6+16,width),nn.SiLU(),nn.Linear(width,width),nn.SiLU(),nn.Linear(width,width),nn.SiLU(),nn.Linear(width,1))
    def forward(self,field:Tensor,points:Tensor,cond:Tensor)->Tensor:
        if field.shape[2:]!=(self.coarse,)*3:raise ValueError('coarse field resolution mismatch')
        dx=2/(self.coarse-1);value=query_grid(field,points)
        delta=torch.eye(3,device=points.device,dtype=points.dtype)*dx
        gradient=torch.stack([(query_grid(field,points+e)-query_grid(field,points-e))/(2*dx) for e in delta],-1)
        cell=(points+1)/dx; frac=cell-cell.floor();phase=2*math.pi*frac
        f=torch.cat((points,value[...,None]/dx,gradient.clamp(-3,3),phase.sin(),phase.cos(),self.condition(cond)[:,None].expand(-1,points.shape[1],-1)),dim=-1)
        # Vanishing at lattice nodes preserves the existing coarse samples at any LOD.
        window=(frac*(1-frac)).sum(-1)/.75
        band=(1-value.abs()/(2*dx)).clamp(0,1)
        return value+self.net(f)[...,0].tanh()*dx*.5*window*band


def detail_data(root:Path,count:int=50,resolution:int=64,seed:int=701)->None:
    if count<25 or not 32<=resolution<=128 or resolution%4:raise ValueError('invalid detail dataset budget')
    if (root/'manifest.jsonl').exists():raise FileExistsError(root)
    rows=[];q=np.linspace(-1,1,resolution,dtype=np.float32);x,y,z=np.meshgrid(q,q,q,indexing='ij');r=np.hypot(x,y);theta=np.arctan2(y,x)
    families=['fluted vase','ribbed ring','ribbed ellipsoid','grooved double lobe','smooth ellipsoid']
    for i in range(count):
        rng=np.random.default_rng(seed+i);a,b,c=rng.uniform(.9,1.1,3);fam=families[i%5]
        if fam=='fluted vase':
            radius=(.36+.1*np.cos((z+.25)*5))*a+.023*np.cos(12*theta)
            field=np.maximum(np.maximum(r-radius,np.abs(z)-.65),-np.maximum(r-(radius-.11),-.52-z))
        elif fam=='ribbed ring':field=np.hypot(r-.47*a,z)-(.16*b+.021*np.cos(16*theta))
        elif fam=='ribbed ellipsoid':field=(np.sqrt((x/(.48*a))**2+(y/(.44*b))**2+(z/(.65*c))**2)-1)*.44-.018*np.cos(10*theta)*(1-(z/.75)**2).clip(0,1)
        elif fam=='grooved double lobe':
            field=np.minimum(np.sqrt((x-.30*a)**2+y*y+(z/c)**2),np.sqrt((x+.30*a)**2+y*y+(z/c)**2))-.39*b+.018*np.cos(35*z)
        else:field=(np.sqrt((x/(.48*a))**2+(y/(.44*b))**2+(z/(.65*c))**2)-1)*.44
        field=validate_field(field,solid=True);ident=f'detail_{i:05d}';path=root/(ident+'.npy');save_field(path,field)
        split='test' if (i//5)%5==4 else 'val' if (i//5)%5==3 else 'train'
        rows.append(ShapeRecord(id=ident,prompt=fam,field=path.name,sha256=digest(path),split=split,source='GENESIS analytic detail',license='project-generated',revision=f'seed:{seed+i}',family=fam))
    write_records(root,rows)


def train_detail(root:Path,out:Path,settings:Settings,*,coarse:int=24,fine:int=64,width:int=64,epochs:int=15,points:int=2048,seed:int=77)->dict:
    if out.exists():raise FileExistsError(out)
    if fine<=coarse or fine>128 or epochs<1 or not 128<=points<=65536:raise ValueError('invalid detail training configuration')
    torch.manual_seed(seed);m=ContinuousDetail(coarse,width);count=sum(p.numel() for p in m.parameters())
    if count>settings.parameter_budget:raise ValueError('parameter budget exceeded')
    d=MemoryManager(settings.memory).choose(count*20+fine**3*16+points*width*32);m.to(d)
    train,val=[ShapeDataset(root,s,fine) for s in ('train','val')];opt=torch.optim.AdamW(m.parameters(),lr=.002);hist=[];best=float('inf');state=None;start=time.perf_counter()
    for epoch in range(epochs):
        stats=[]
        for i,ds in enumerate((train,val)):
            m.train(i==0);rng=np.random.default_rng(seed+epoch if i==0 else seed+90000);s=0.
            with torch.set_grad_enabled(i==0):
                for j in rng.permutation(len(ds)):
                    prompt,y=ds[int(j)];high=torch.from_numpy(y)[None,None].to(d);low=resize_field(high,coarse)
                    # Sample near the actual surface and throughout space to retain fine structures.
                    near=np.argwhere(abs(y)<2/(coarse-1));pick=near[rng.integers(len(near),size=points//2)]
                    p=np.concatenate((np.clip((pick+rng.uniform(-.5,.5,pick.shape))*2/(fine-1)-1,-1,1),rng.uniform(-1,1,(points-points//2,3))),0).astype(np.float32)
                    coords=torch.from_numpy(p)[None].to(d);c=text_features([prompt],m.text_dim,d);target=query_grid(high,coords);pred=m(low,coords,c);weight=1+3*(target.abs()<2/(coarse-1)).float()
                    loss=(weight*(pred-target).abs()).mean()
                    if not torch.isfinite(loss):raise RuntimeError('nonfinite detail loss')
                    if i==0:opt.zero_grad(set_to_none=True);loss.backward();opt.step()
                    s+=float(loss.detach())
            stats.append(s/len(ds))
        hist.append(dict(epoch=epoch+1,train=stats[0],val=stats[1]));
        if stats[1]<best:best=stats[1];state={k:v.detach().cpu().clone() for k,v in m.state_dict().items()}
        if epoch==0 or (epoch+1)%5==0 or epoch+1==epochs:print(hist[-1],flush=True)
    if state is None:raise RuntimeError('no detail checkpoint')
    report=dict(parameters=count,coarse=coarse,fine=fine,width=width,history=hist,seconds=time.perf_counter()-start,manifest_sha256=digest(root/'manifest.jsonl'),seed=seed)
    buf=io.BytesIO();torch.save(dict(version=1,state=state,report=report),buf);atomic_bytes(out,buf.getvalue());return report


def load_detail(path:Path,settings:Settings)->ContinuousDetail:
    if path.stat().st_size>settings.parameter_budget*8+16*1024**2:raise ValueError('checkpoint exceeds budget')
    obj=torch.load(path,map_location='cpu',weights_only=True)
    if obj['version']!=1:raise ValueError('unsupported detail checkpoint')
    r=obj['report'];m=ContinuousDetail(r['coarse'],r['width'])
    if sum(p.numel() for p in m.parameters())>settings.parameter_budget:raise ValueError('parameter budget exceeded')
    m.load_state_dict(obj['state']);return m.eval()


@torch.inference_mode()
def query_detail(model:ContinuousDetail,field:np.ndarray,prompt:str,points:np.ndarray,settings:Settings,*,chunk:int=8192)->np.ndarray:
    a=validate_field(field,solid=True);p=np.asarray(points,dtype=np.float32)
    if a.shape!=(model.coarse,)*3 or p.ndim!=2 or p.shape[1]!=3 or not np.isfinite(p).all() or np.any(abs(p)>1) or chunk<1:raise ValueError('invalid coordinate query')
    manager=MemoryManager(settings.memory);ram=manager.report(torch.device('cpu'))['ram_available']
    if p.nbytes+len(p)*4>ram:raise MemoryError('point query exceeds host budget')
    estimate=sum(w.numel() for w in model.parameters())*4+a.nbytes*2+chunk*model.width*32
    def run(d:torch.device)->np.ndarray:
        low=torch.from_numpy(a.copy())[None,None].to(d);c=text_features([prompt],model.text_dim,d);result=np.empty(len(p),np.float32)
        for i in range(0,len(p),chunk):result[i:i+chunk]=model(low,torch.from_numpy(p[i:i+chunk])[None].to(d),c)[0].cpu().numpy()
        return result
    return manager.inference([model],estimate,run)


def detail_field(model:ContinuousDetail,field:np.ndarray,prompt:str,resolution:int,settings:Settings,*,chunk:int=8192)->np.ndarray:
    if resolution<model.coarse or resolution>512 or chunk<1:raise ValueError('resolution exceeds configured extraction safety limit')
    manager=MemoryManager(settings.memory);ram=manager.report(torch.device('cpu'))['ram_available']
    if resolution**3*4*8>ram:raise MemoryError('dense extraction exceeds available RAM; use point/region queries')
    a=validate_field(field,solid=True)
    if a.shape!=(model.coarse,)*3:raise ValueError('coarse resolution mismatch')
    # Stream coordinate slabs; do not allocate a full resolution^3 point tensor.
    result=np.empty(resolution**3,np.float32);q=np.linspace(-1,1,resolution,dtype=np.float32)
    estimate=sum(w.numel() for w in model.parameters())*4+a.nbytes*2+chunk*model.width*32
    @torch.inference_mode()
    def run(d:torch.device)->np.ndarray:
        low=torch.from_numpy(a.copy())[None,None].to(d);c=text_features([prompt],model.text_dim,d)
        for i in range(0,len(result),chunk):
            ids=np.arange(i,min(i+chunk,len(result)));xyz=np.stack((q[ids//(resolution**2)],q[(ids//resolution)%resolution],q[ids%resolution]),1)
            result[i:i+len(ids)]=model(low,torch.from_numpy(xyz)[None].to(d),c)[0].cpu().numpy()
        return result.reshape((resolution,)*3)
    return manager.inference([model],estimate,run)
