from __future__ import annotations
from pathlib import Path
import io
import time
import numpy as np
import torch
from torch import nn, Tensor
from torch.utils.data import DataLoader
from torch.nn import functional as F
from ..config import Settings
from ..io import atomic_bytes
from ..memory import MemoryManager, training_telemetry
from .data import ShapeDataset,digest
from .model import GeometryConfig,text_features
from .ranking import SpatialPrior,RankedRefiner,field_loss,quality_targets,utility,ranked_refine
from .training import load_model,generate


class ExpectedFieldRefiner(nn.Module):
    """Lean alternative to a learned scalar/metric head: compare to a separately predicted field."""
    def __init__(self,cfg:GeometryConfig)->None:
        super().__init__();self.cfg=cfg;self.prior=SpatialPrior(cfg);self.critic_prior=SpatialPrior(cfg);self.margin=0.
        self.detail = self.detail_critic = None

    def enable_detail(self):
        # Low-rank, full-grid residuals supplement the coarse 4³ spatial seed.
        n = self.cfg.resolution
        def head():
            return nn.Sequential(nn.Linear(self.cfg.text_dim, 8), nn.Tanh(),
                                 nn.Linear(8, n**3, bias=False), nn.Unflatten(1, (1,n,n,n)))
        self.detail, self.detail_critic = head(), head()

    def target(self, c: Tensor) -> Tensor:
        coarse = self.critic_prior(c)
        return coarse if self.detail_critic is None else coarse + self.detail_critic(c)

    def local_candidates(self, x: Tensor, c: Tensor) -> Tensor:
        if self.detail is None:
            return self.candidates(x, c)
        # Recompute a moving interface from the last accepted field. Interior
        # voxels only become editable when the surface advances to them.
        inside = (x < 0).float()
        band = (F.max_pool3d(inside, 3, 1, 1) + F.max_pool3d(-inside, 3, 1, 1)) > 0
        dx = 2 / (self.cfg.resolution - 1)
        residual = self.prior(c) + self.detail(c) - x
        update = residual.clamp(-dx, dx) * band
        return torch.stack([x, x + .5*update, x + update, x + update * (residual.abs() > dx/2)], 1)

    def prepare_score(self, c: Tensor):
        # The critic field depends only on this request, never on a candidate.
        target = self.target(c)
        return lambda x: quality_targets(x, target, self.cfg.truncation)

    def score(self,x:Tensor,c:Tensor)->Tensor:
        y=self.target(c)
        return quality_targets(x,y,self.cfg.truncation)
    def candidates(self,x:Tensor,c:Tensor)->Tensor:
        delta=(self.prior(c)-x).clamp(-4/(self.cfg.resolution-1),4/(self.cfg.resolution-1))
        return torch.stack([x]+[x+factor*delta for factor in (.25,.5,1.)],1)


def fit_expected(base_path:Path,root:Path,settings:Settings,*,epochs:int=20,batch:int=8,seed:int=90210)->tuple[ExpectedFieldRefiner,dict]:
    if min(epochs,batch)<1:raise ValueError('invalid training budget')
    torch.manual_seed(seed);base=load_model(base_path,settings);cfg=base.cfg
    # Match the initialization of the full ranking experiment, then discard unused heads.
    template=RankedRefiner(cfg);rng_state=torch.get_rng_state();model=ExpectedFieldRefiner(cfg);model.prior=template.prior;model.critic_prior=template.critic_prior;del template
    model.enable_detail()
    # Start with no correction and retain v3 coarse training shuffle order.
    for head in (model.detail, model.detail_critic):
        nn.init.zeros_(head[2].weight)
    torch.set_rng_state(rng_state)
    count=sum(p.numel() for p in model.parameters());total=count+sum(p.numel() for p in base.parameters())
    if total>settings.parameter_budget:raise ValueError('combined parameter budget exceeded')
    device=MemoryManager(settings.memory).choose(total*20+batch*cfg.resolution**3*cfg.channels*4*24);model.to(device)
    ds=[ShapeDataset(root,s,cfg.resolution) for s in ('train','val')];loaders=[DataLoader(d,batch_size=batch,shuffle=i==0) for i,d in enumerate(ds)]
    opt=torch.optim.AdamW(model.parameters(),lr=.002);best=float('inf');state=None;history=[];start=time.perf_counter()
    for ep in range(epochs):
        vals=[]
        for i,loader in enumerate(loaders):
            model.train(i==0);total_loss=0.;n=0
            with torch.set_grad_enabled(i==0):
                for prompts,y in loader:
                    y=y[:,None].to(device);c=text_features(list(prompts),cfg.text_dim,device)
                    loss=field_loss(model.prior(c),y,cfg.truncation)+field_loss(model.critic_prior(c),y,cfg.truncation)
                    if not torch.isfinite(loss):raise RuntimeError('nonfinite expected-field loss')
                    if i==0:opt.zero_grad(set_to_none=True);loss.backward();opt.step()
                    total_loss+=float(loss.detach())*len(y);n+=len(y)
            vals.append(total_loss/n)
        history.append(dict(epoch=ep+1,train=vals[0],val=vals[1]))
        if vals[1]<best:best=vals[1];state={k:v.detach().cpu().clone() for k,v in model.state_dict().items()}
        if ep==0 or (ep+1)%5==0 or ep+1==epochs:print(history[-1],flush=True)
    if state is None:raise RuntimeError('missing expected-field state')
    model.load_state_dict(state)
    model.prior.requires_grad_(False)
    model.critic_prior.requires_grad_(False)
    opt = torch.optim.AdamW([*model.detail.parameters(), *model.detail_critic.parameters()], lr=.004)
    best = float('inf')
    for ep in range(epochs):
        vals = []
        for i, loader in enumerate(loaders):
            loss_sum = 0.
            with torch.set_grad_enabled(i == 0):
                for prompts, y in loader:
                    y = y[:, None].to(device)
                    c = text_features(list(prompts), cfg.text_dim, device)
                    loss = field_loss(model.prior(c)+model.detail(c), y, cfg.truncation)
                    loss = loss + field_loss(model.target(c), y, cfg.truncation)
                    if not torch.isfinite(loss):
                        raise RuntimeError('nonfinite detail loss')
                    if i == 0:
                        opt.zero_grad(set_to_none=True)
                        loss.backward()
                        opt.step()
                    loss_sum += float(loss.detach()) * len(y)
            vals.append(loss_sum / len(loader.dataset))
        history.append(dict(stage='detail', epoch=ep+1, train=vals[0], val=vals[1]))
        if vals[1] < best:
            best = vals[1]
            state = {k:v.detach().cpu().clone() for k,v in model.state_dict().items()}
    model.load_state_dict(state);model.cpu().eval()
    return model,dict(**training_telemetry(device),parameters=count,combined_geometry_parameters=total,history=history,base_sha256=digest(base_path),manifest_sha256=digest(root/'manifest.jsonl'),seed=seed,seconds=time.perf_counter()-start)


def calibrate_expected(model:ExpectedFieldRefiner,base_path:Path,root:Path,settings:Settings,*,seed:int=90210)->list[dict]:
    base=load_model(base_path,settings);ds=ShapeDataset(root,'val',base.cfg.resolution);rows=[];manager=MemoryManager(settings.memory)
    device=manager.choose(sum(p.numel() for p in base.parameters())*4+base.cfg.resolution**3*base.cfg.channels*4*16)
    with torch.inference_mode():
        base.to(device);samples=[(prompt,base.sample(prompt,32,seed+100000+i),target) for i,(prompt,target) in enumerate(ds)];base.cpu()
    for margin in (0.,.005,.015,.03):
        model.margin=margin;gains=[];accept=0
        for prompt,x,y in samples:
            try:out,h=ranked_refine(model,x,prompt,4,settings)
            except ValueError:out=x;h=[]
            v=torch.from_numpy(y)[None,None];initial=torch.from_numpy(x)[None,None];final=torch.from_numpy(out)[None,None]
            gain=float(utility(quality_targets(final,v,model.cfg.truncation))[0]-utility(quality_targets(initial,v,model.cfg.truncation))[0]);gains.append(gain);accept+=int(any(z['accepted'] for z in h[1:]))
        rows.append(dict(margin=margin,accepted=accept,mean_gain=float(np.mean(gains)),harmful=sum(x<-.005 for x in gains)))
    choice=max(rows,key=lambda r:(r['mean_gain']-.05*r['harmful']/len(samples),-r['margin']));model.margin=choice['margin'];return rows


def train_expected(base_path:Path,root:Path,out:Path,settings:Settings,*,epochs:int=20,batch:int=8,seed:int=90210)->dict:
    if out.exists():raise FileExistsError(out)
    model,report=fit_expected(base_path,root,settings,epochs=epochs,batch=batch,seed=seed);report['validation_calibration']=calibrate_expected(model,base_path,root,settings,seed=seed);report['margin']=model.margin
    buf=io.BytesIO();torch.save(dict(version=4,config=model.cfg.model_dump(),state=model.state_dict(),report=report),buf);atomic_bytes(out,buf.getvalue());return report


def load_expected(path:Path,base:Path,settings:Settings)->ExpectedFieldRefiner:
    if path.stat().st_size>settings.parameter_budget*8+16*1024**2:raise ValueError('checkpoint too large')
    state=torch.load(path,map_location='cpu',weights_only=True)
    if state['version'] not in (3,4) or state['report']['base_sha256']!=digest(base):raise ValueError('expected-field/base mismatch')
    model=ExpectedFieldRefiner(GeometryConfig.model_validate(state['config']))
    if state['version'] == 4: model.enable_detail()
    if sum(p.numel() for p in model.parameters())>settings.parameter_budget:raise ValueError('parameter budget exceeded')
    model.load_state_dict(state['state']);model.margin=float(state['report']['margin'])
    if not 0<=model.margin<=1:raise ValueError('invalid critic margin')
    return model.eval()
