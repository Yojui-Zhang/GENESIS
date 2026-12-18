from __future__ import annotations

from pathlib import Path
from typing import Protocol, Iterable, cast
import io
import time
import numpy as np
import torch
from torch import nn, Tensor
from torch.nn import functional as F
from torch.utils.data import DataLoader, TensorDataset
from ..config import Settings
from ..io import atomic_bytes
from ..memory import MemoryManager
from .data import ShapeDataset, digest
from .field import validate_field, mesh_from_field, topology
from .model import GeometryConfig, text_features, resize_prior
from .training import load_model

# A common utility makes the learned quality targets interpretable; hard gates remain independent.
WEIGHTS = (0.45, 0.30, 0.15, 0.10)


def quality_targets(x: Tensor, y: Tensor, truncation: float) -> Tensor:
    """Training-only labels: occupancy, surface-band fit, axial silhouette, normal alignment."""
    occ, truth = x < 0, y < 0
    dims = (1, 2, 3, 4)
    iou = (occ & truth).sum(dims) / (occ | truth).sum(dims).clamp_min(1)
    band = (y.abs() < truncation / 2) | (x.abs() < truncation / 2)
    err = ((x.clamp(-truncation, truncation)-y.clamp(-truncation, truncation)).abs()*band).sum(dims)/band.sum(dims).clamp_min(1)
    surface = (1-err/(2*truncation)).clamp(0,1)
    sil=[]
    for axis in (2,3,4):
        a,b=occ.any(axis),truth.any(axis)
        sil.append((a&b).flatten(1).sum(1)/(a|b).flatten(1).sum(1).clamp_min(1))
    # Near-surface gradients capture errors that occupancy alone misses.
    gx=torch.stack(torch.gradient(x,dim=(2,3,4)),dim=-1)
    gy=torch.stack(torch.gradient(y,dim=(2,3,4)),dim=-1)
    normal=(F.cosine_similarity(gx,gy,dim=-1)+1)/2
    near=(y.abs()<truncation/2)
    normal=(normal*near).sum(dims)/near.sum(dims).clamp_min(1)
    return torch.stack((iou,surface,torch.stack(sil).mean(0),normal),1).float()


def utility(scores: Tensor) -> Tensor:
    return scores @ scores.new_tensor(WEIGHTS)


class SpatialPrior(nn.Module):
    def __init__(self,cfg: GeometryConfig) -> None:
        super().__init__(); self.cfg=cfg;c=cfg.channels
        self.project=nn.Sequential(nn.Linear(cfg.text_dim,c*4),nn.SiLU(),nn.Linear(c*4,c*4**3))
        self.decode=nn.Sequential(nn.Conv3d(c+3,c,3,padding=1),nn.SiLU(),nn.Conv3d(c,c,3,padding=1),nn.SiLU(),nn.Conv3d(c,1,3,padding=1))
        q=torch.linspace(-1,1,cfg.resolution);self.register_buffer('coords',torch.stack(torch.meshgrid(q,q,q,indexing='ij'))[None],persistent=False)
    def forward(self,c:Tensor)->Tensor:
        z=self.project(c).reshape(len(c),self.cfg.channels,4,4,4)
        z=resize_prior(z, self.cfg.resolution)
        return self.decode(torch.cat((z,self.coords.expand(len(c),-1,-1,-1,-1)),1))*self.cfg.truncation


class RankedRefiner(nn.Module):
    """Proposal and independent conditional critic. No target or depth enters inference."""
    def __init__(self,cfg:GeometryConfig)->None:
        super().__init__();self.cfg=cfg;c=cfg.channels
        self.prior=SpatialPrior(cfg)
        self.residual=nn.Sequential(nn.Conv3d(5,c,3,padding=1),nn.SiLU(),nn.Conv3d(c,c,3,padding=1),nn.SiLU(),nn.Conv3d(c,1,3,padding=1))
        self.critic_prior=SpatialPrior(cfg)
        self.critic=nn.Sequential(nn.Conv3d(6,c,3,2,1),nn.SiLU(),nn.Conv3d(c,c,3,2,1),nn.SiLU(),nn.AdaptiveAvgPool3d(2),nn.Flatten(),nn.Linear(c*8,4))
        self.margin=0.0
    def propose(self,x:Tensor,c:Tensor)->tuple[Tensor,Tensor]:
        t=self.cfg.truncation;p=self.prior(c)
        features=torch.cat((x.clamp(-t,t)/t,p.clamp(-t,t)/t,self.prior.coords.expand(len(x),-1,-1,-1,-1)),1)
        return p, p+self.residual(features)*t
    def score(self,x:Tensor,c:Tensor)->Tensor:
        t=self.cfg.truncation;p=self.critic_prior(c)
        # An independently learned expected shape provides a spatially resolved comparison.
        f=torch.cat((x.clamp(-t,t)/t,p.clamp(-t,t)/t,(x-p).clamp(-t,t)/t,self.critic_prior.coords.expand(len(x),-1,-1,-1,-1)),1)
        return torch.sigmoid(self.critic(f))
    def candidates(self,x:Tensor,c:Tensor)->Tensor:
        p,r=self.propose(x,c);dx=2/(self.cfg.resolution-1)
        return torch.stack([x]+[x+(target-x).clamp(-2*dx,2*dx)*factor for target in (p,r) for factor in (.25,.5,1.)],1)


def field_loss(pred:Tensor,y:Tensor,t:float)->Tensor:
    target=y.clamp(-t,t);inside=(y<0).float();outside=1-inside
    weight=.5*inside/inside.mean().clamp_min(.001)+.5*outside/outside.mean().clamp_min(.001)
    near=1+2*(target.abs()<t/2).float()
    grad=sum((a-b).abs().mean() for a,b in zip(torch.gradient(pred,dim=(2,3,4)),torch.gradient(target,dim=(2,3,4))))
    return (weight*near*(pred-target).abs()).mean()+.1*(weight*F.binary_cross_entropy_with_logits(-pred*20,inside,reduction='none')).mean()+.25*grad


def train_ranked(base_path:Path,root:Path,out:Path,settings:Settings,*,epochs:int=20,critic_epochs:int=15,batch:int=4,pairs:int=2,seed:int=90210)->dict:
    if out.exists():raise FileExistsError(out)
    if min(epochs,critic_epochs,batch,pairs)<1:raise ValueError('invalid training budget')
    torch.manual_seed(seed);base=load_model(base_path,settings);cfg=base.cfg;model=RankedRefiner(cfg)
    count=sum(p.numel() for p in model.parameters());total=count+sum(p.numel() for p in base.parameters())
    if total>settings.parameter_budget:raise ValueError('combined parameter budget exceeded')
    datasets=[ShapeDataset(root,s,cfg.resolution) for s in ('train','val')]
    manager=MemoryManager(settings.memory);estimate=total*20+batch*cfg.resolution**3*cfg.channels*4*60
    cache=sum(map(len,datasets))*pairs*cfg.resolution**3*8*2
    if cache>manager.report(torch.device('cpu'))['ram_available']:raise MemoryError('pair cache exceeds host budget')
    device=manager.choose(estimate);model.to(device);base.to(device)
    def pairs_for(ds:ShapeDataset,offset:int)->TensorDataset:
        xs=[];ys=[];cs=[];rng=np.random.default_rng(seed+offset)
        for i,(prompt,y) in enumerate(ds):
            for j in range(pairs):
                prior=base.sample(prompt,16,seed+offset+i*pairs+j)
                xs.append(prior);ys.append(y);cs.append(prompt)
                bad=np.roll(y,tuple(int(k) for k in rng.integers(-2,3,3)),axis=(0,1,2))+float(rng.uniform(-.06,.06))
                xs.append(bad);ys.append(y);cs.append(prompt)
        return TensorDataset(torch.from_numpy(np.stack(xs))[:,None].float(),torch.from_numpy(np.stack(ys))[:,None].float(),text_features(cs,cfg.text_dim,torch.device('cpu')))
    start=time.perf_counter();train,val=[pairs_for(ds,i*100000) for i,ds in enumerate(datasets)];base.to('cpu')
    loaders=[DataLoader(ds,batch_size=batch,shuffle=i==0,generator=torch.Generator().manual_seed(seed)) for i,ds in enumerate((train,val))]
    history=[]
    for stage,n_epochs in [('proposal',epochs),('critic',critic_epochs)]:
        for name,p in model.named_parameters():p.requires_grad_(name.startswith(('prior.','residual.')) if stage=='proposal' else name.startswith(('critic.','critic_prior.')))
        opt=torch.optim.AdamW([p for p in model.parameters() if p.requires_grad],lr=.001);best=float('inf');best_state=None
        for ep in range(n_epochs):
            stats=[]
            for i,loader in enumerate(loaders):
                model.train(i==0);s=0.;n=0
                with torch.set_grad_enabled(i==0):
                    for x,y,c in loader:
                        x,y,c=x.to(device),y.to(device),c.to(device);t=cfg.truncation
                        if stage=='proposal':
                            p,r=model.propose(x,c);_,r2=model.propose(r.detach(),c)
                            loss=field_loss(p,y,t)+field_loss(r,y,t)+.5*field_loss(r2,y,t)
                        else:
                            with torch.no_grad():
                                cand=model.candidates(x,c); b,k=cand.shape[:2];z=cand.flatten(0,1);yy=y.repeat_interleave(k,0);cc=c.repeat_interleave(k,0)
                                labels=quality_targets(z,yy,t).reshape(b,k,4)
                            pred=model.score(z,cc).reshape(b,k,4);u=utility(pred);v=utility(labels)
                            # Train on differences between actual generated proposals, not absolute scores alone.
                            du=u[:,1:]-u[:,:1];dv=v[:,1:]-v[:,:1]
                            pair=F.smooth_l1_loss(du,dv,beta=.05)+.10*(F.softplus(-du*dv.sign()*20)*(dv.abs()>.005)).mean()
                            loss=F.mse_loss(pred,labels)+2*pair+.2*field_loss(model.critic_prior(c),y,t)
                        if not torch.isfinite(loss):raise RuntimeError('nonfinite loss')
                        if i==0:opt.zero_grad(set_to_none=True);loss.backward();torch.nn.utils.clip_grad_norm_(model.parameters(),1);opt.step()
                        s+=float(loss.detach())*len(x);n+=len(x)
                stats.append(s/n)
            history.append(dict(stage=stage,epoch=ep+1,train=stats[0],val=stats[1]));
            if stats[1]<best:best=stats[1];best_state={k:v.detach().cpu().clone() for k,v in model.state_dict().items()}
            if ep==0 or (ep+1)%5==0 or ep+1==n_epochs:print(history[-1],flush=True)
        if best_state is None:raise RuntimeError('missing trained state')
        model.load_state_dict(best_state)
    # Validation chooses a conservative positive gain threshold; test data is not used.
    gains=[];actual=[];model.eval()
    with torch.inference_mode():
        for x,y,c in loaders[1]:
            x,y,c=x.to(device),y.to(device),c.to(device);cand=model.candidates(x,c);b,k=cand.shape[:2];cc=c.repeat_interleave(k,0)
            u=utility(model.score(cand.flatten(0,1),cc)).reshape(b,k);v=utility(quality_targets(cand.flatten(0,1),y.repeat_interleave(k,0),cfg.truncation)).reshape(b,k)
            j=u[:,1:].argmax(1)+1;idx=torch.arange(b,device=device);gains.extend((u[idx,j]-u[:,0]).cpu().tolist());actual.extend((v[idx,j]-v[:,0]).cpu().tolist())
    g,a=np.asarray(gains),np.asarray(actual);cal=[]
    for threshold in (0.,.001,.003,.005,.01,.02,.04):
        mask=g>threshold;cal.append(dict(margin=threshold,accepted=int(mask.sum()),mean_gain=float(np.where(mask,a,0).mean()),harmful=int((mask&(a<-.005)).sum())))
    choice=max(cal,key=lambda row:(row['mean_gain']-.02*row['harmful']/len(g),-row['margin']));model.margin=choice['margin']
    report=dict(parameters=count,combined_geometry_parameters=total,history=history,validation_calibration=cal,margin=model.margin,base_sha256=digest(base_path),manifest_sha256=digest(root/'manifest.jsonl'),seed=seed,seconds=time.perf_counter()-start,train_pairs=len(train),val_pairs=len(val))
    buf=io.BytesIO();torch.save(dict(version=2,config=cfg.model_dump(),state=model.cpu().state_dict(),report=report),buf);atomic_bytes(out,buf.getvalue());return report


def load_ranked(path:Path,base:Path,settings:Settings)->RankedRefiner:
    if path.stat().st_size>settings.parameter_budget*8+16*1024**2:raise ValueError('checkpoint too large')
    state=torch.load(path,map_location='cpu',weights_only=True)
    if state['version']!=2 or state['report']['base_sha256']!=digest(base):raise ValueError('ranker/base mismatch')
    m=RankedRefiner(GeometryConfig.model_validate(state['config']))
    if sum(p.numel() for p in m.parameters())>settings.parameter_budget:raise ValueError('parameter budget exceeded')
    m.load_state_dict(state['state']);m.margin=float(state['report']['margin'])
    if not 0<=m.margin<=1:raise ValueError('invalid critic margin')
    return m.eval()


class CandidateRefiner(Protocol):
    cfg: GeometryConfig
    margin: float
    def candidates(self,x:Tensor,c:Tensor)->Tensor: ...
    def score(self,x:Tensor,c:Tensor)->Tensor: ...
    def parameters(self)->Iterable[nn.Parameter]: ...


@torch.inference_mode()
def ranked_refine(model:CandidateRefiner,initial:np.ndarray,prompt:str,iterations:int,settings:Settings,*,locked:np.ndarray|None=None, audit:dict[tuple[int,int],np.ndarray]|None=None)->tuple[np.ndarray,list[dict]]:
    a=validate_field(initial,solid=True);n=model.cfg.resolution
    if a.shape!=(n,)*3 or not 0<=iterations<=128:raise ValueError('shape or iteration budget mismatch')
    lock=np.zeros_like(a,dtype=bool) if locked is None else np.asarray(locked)
    if lock.shape!=a.shape or lock.dtype!=bool:raise ValueError('invalid lock mask')
    def run(device:torch.device)->tuple[np.ndarray,list[dict]]:
        c=text_features([prompt],model.cfg.text_dim,device);best=a.copy();history=[]
        if audit is not None:
            audit.clear()  # A CPU retry must discard any incomplete GPU attempt.
        prepare = getattr(model, "prepare_score", None)
        score_field = prepare(c) if prepare else lambda x: model.score(x, c)
        def tensor(v:np.ndarray)->Tensor:return torch.from_numpy(v.copy()).to(device)[None,None]
        def assess(v:np.ndarray)->tuple[float,list[float]]:
            q=score_field(tensor(v))[0];return float(utility(q)),q.cpu().tolist()
        value,components=assess(best);history.append(dict(iteration=0,accepted=True,utility=value,components=components))
        for i in range(iterations):
            propose = model.candidates if i == 0 else getattr(model, "local_candidates", model.candidates)
            candidates=propose(tensor(best),c)[0,1:,0].cpu().numpy();winner=None;score=value;stats=[];new_components=components
            for j,v in enumerate(candidates):
                v=v.copy()
                for axis in range(3):np.moveaxis(v,axis,0)[[0,-1]]=model.cfg.truncation
                v[lock]=a[lock]
                if np.array_equal(v,best):
                    if audit is not None:
                        stats.append(dict(candidate=j,status="unchanged"))
                    continue
                try:
                    t=topology(mesh_from_field(v))
                    if any(t[k] for k in ('boundary_edges','nonmanifold_edges','degenerate_faces')):raise ValueError('invalid topology')
                except ValueError:stats.append(dict(candidate=j,status='topology_rejected'));continue
                if audit is not None:
                    audit[i+1,j] = v.copy()
                q,parts=assess(v);stats.append(dict(candidate=j,utility=q,components=parts))
                if np.isfinite(q) and q>score+1e-7 and q>value+model.margin:score=q;winner=v;new_components=parts
            history.append(dict(iteration=i+1,accepted=winner is not None,utility=score,components=new_components,candidates=stats))
            if audit is not None:
                history[-1]["selected"] = next((j for j, v in enumerate(candidates)
                    if (i+1,j) in audit and np.array_equal(audit[i+1,j], winner)), None)
            if winner is None:break
            best=winner;value=score;components=new_components
        return best,history
    estimate=sum(p.numel() for p in model.parameters())*4+n**3*model.cfg.channels*4*20
    return MemoryManager(settings.memory).inference([cast(nn.Module,model)],estimate,run)
