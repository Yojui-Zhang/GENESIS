from __future__ import annotations
from pathlib import Path
import io, time
import numpy as np
import torch
from torch import nn, Tensor
from torch.nn import functional as F
from torch.utils.data import DataLoader, TensorDataset
from ..config import Settings
from ..memory import MemoryManager
from ..io import atomic_bytes
from .data import ShapeDataset,digest
from .field import validate_field,mesh_from_field,topology
from .model import GeometryConfig,GeometryExpert,text_features
from .training import load_model

class ResidualExpert(nn.Module):
    """Experimental text-conditioned residual proposal and separate learned critic."""
    def __init__(self,cfg: GeometryConfig) -> None:
        super().__init__(); self.cfg=cfg;c=cfg.channels
        self.condition=nn.Linear(cfg.text_dim,c)
        self.entry=nn.Conv3d(4,c,3,padding=1)
        self.proposal=nn.Sequential(nn.SiLU(),nn.Conv3d(c,c,3,padding=1),nn.SiLU(),nn.Conv3d(c,1,3,padding=1))
        self.critic_condition=nn.Linear(cfg.text_dim,c)
        self.critic_conv=nn.Sequential(nn.Conv3d(4,c,3,2,1),nn.SiLU(),nn.Conv3d(c,c,3,2,1),nn.SiLU(),nn.AdaptiveAvgPool3d(2))
        self.critic_head=nn.Sequential(nn.Linear(c*9,c),nn.SiLU(),nn.Linear(c,1),nn.Sigmoid())
        q=torch.linspace(-1,1,cfg.resolution);self.register_buffer('coords',torch.stack(torch.meshgrid(q,q,q,indexing='ij'))[None],persistent=False)
    def spatial(self,x: Tensor)->Tensor:
        return torch.cat(((x/self.cfg.truncation).clamp(-1,1),self.coords.expand(len(x),-1,-1,-1,-1)),1)
    def update(self,x: Tensor,cond: Tensor)->Tensor:
        return self.proposal(self.entry(self.spatial(x))+self.condition(cond)[:,:,None,None,None])*self.cfg.truncation
    def quality(self,x: Tensor,cond: Tensor)->Tensor:
        return self.critic_head(torch.cat((self.critic_conv(self.spatial(x)).flatten(1),self.critic_condition(cond)),1))[:,0]
    def objective(self,x: Tensor,y: Tensor,cond: Tensor)->tuple[Tensor,Tensor]:
        p=x+self.update(x,cond);target=y.clamp(-self.cfg.truncation,self.cfg.truncation);inside=(y<0).float();outside=1-inside
        weight=.5*inside/inside.mean().clamp_min(.001)+.5*outside/outside.mean().clamp_min(.001)
        proposal=(weight*(p-target).abs()).mean()+.10*(weight*F.binary_cross_entropy_with_logits(-p*20,inside,reduction='none')).mean()
        # Critic sees imperfect and repaired fields, with labels derived only during training.
        candidates=torch.cat((x,p.detach(),target),0);truth=(y<0).repeat(3,1,1,1,1);occ=candidates<0
        axes=(1,2,3,4);iou=(occ&truth).sum(axes)/(occ|truth).sum(axes).clamp_min(1)
        critic=F.mse_loss(self.quality(candidates,cond.repeat(3,1)),iou.float())
        return proposal,critic


def train_refiner(base_path: Path, root: Path, out: Path, settings: Settings, *, epochs: int=20,batch: int=8,seed: int=90210, lr: float=.001, pairs: int=2)->dict:
    if out.exists(): raise FileExistsError('refiner checkpoint already exists; use a new revision')
    if min(epochs,batch,pairs)<1 or not 0<lr<1:raise ValueError('invalid training settings')
    torch.manual_seed(seed);base=load_model(base_path,settings);cfg=base.cfg;model=ResidualExpert(cfg)
    count=sum(p.numel() for p in model.parameters());total=count+sum(p.numel() for p in base.parameters())
    if total>settings.parameter_budget:raise ValueError('combined geometry budget exceeded')
    estimate=total*20+batch*cfg.resolution**3*cfg.channels*4*30;device=MemoryManager(settings.memory).choose(estimate);base.to(device);model.to(device)
    def dataset(split: str)->TensorDataset:
        ds=ShapeDataset(root,split,cfg.resolution); xs=[];ys=[];cs=[];rng=np.random.default_rng(seed+(0 if split=='train' else 100000))
        for i in range(len(ds)):
            p,y=ds[i]; clipped=np.clip(y,-cfg.truncation,cfg.truncation)
            for j in range(pairs):
                # The generated prior is independent of target geometry; additional local corruptions teach repair.
                prior=base.sample(p,16,seed+i*pairs+j+(100000 if split=='val' else 0))
                xs.append(prior);ys.append(y);cs.append(p)
                shift=tuple(int(v) for v in rng.integers(-2,3,3));bad=np.roll(clipped,shift,axis=(0,1,2))+float(rng.uniform(-.08,.08));xs.append(bad);ys.append(y);cs.append(p)
        return TensorDataset(torch.from_numpy(np.stack(xs))[:,None].float(),torch.from_numpy(np.stack(ys))[:,None],text_features(cs,cfg.text_dim,torch.device('cpu')))
    total_assets=sum(len(ShapeDataset(root,split,cfg.resolution)) for split in ('train','val'))
    cache_estimate=total_assets*pairs*2*cfg.resolution**3*4*4
    if cache_estimate>MemoryManager(settings.memory).report(torch.device('cpu'))['ram_available']:
        raise MemoryError('residual pair cache exceeds host budget; reduce pairs or shard dataset')
    start=time.perf_counter();training=dataset('train');validation=dataset('val');base.to('cpu')
    loader=DataLoader(training,batch_size=batch,shuffle=True,generator=torch.Generator().manual_seed(seed));vloader=DataLoader(validation,batch_size=batch)
    optimizer=torch.optim.AdamW(model.parameters(),lr=lr);history=[];best=float('inf');best_state=None
    for ep in range(epochs):
        stats=[]
        for phase,loader_ in [('train',loader),('val',vloader)]:
            model.train(phase=='train');sums=np.zeros(2);n=0
            with torch.set_grad_enabled(phase=='train'):
                for x,y,c in loader_:
                    x,y,c=x.to(device),y.to(device),c.to(device);p,q=model.objective(x,y,c);loss=p+q
                    if not torch.isfinite(loss):raise RuntimeError('nonfinite refiner loss')
                    if phase=='train':optimizer.zero_grad(set_to_none=True);loss.backward();torch.nn.utils.clip_grad_norm_(model.parameters(),1.);optimizer.step()
                    sums+=np.array([float(p.detach()),float(q.detach())])*len(x);n+=len(x)
            stats.extend((sums/n).tolist())
        row=dict(epoch=ep+1,proposal_train=stats[0],critic_train=stats[1],proposal_val=stats[2],critic_val=stats[3]);history.append(row)
        if sum(stats[2:])<best:best=sum(stats[2:]);best_state={k:v.detach().cpu().clone() for k,v in model.state_dict().items()}
        if ep==0 or (ep+1)%5==0 or ep+1==epochs:print(row,flush=True)
    report={'parameters':count,'combined_geometry_parameters':total,'train_pairs':len(training),'val_pairs':len(validation),'history':history,'seconds':time.perf_counter()-start,'seed':seed,'base_sha256':digest(base_path),'manifest_sha256':digest(root/'manifest.jsonl')}
    if best_state is None:raise RuntimeError('no refiner checkpoint')
    buf=io.BytesIO();torch.save({'version':1,'config':cfg.model_dump(),'state':best_state,'report':report},buf);atomic_bytes(out,buf.getvalue());return report


def load_refiner(path: Path, base_path: Path, settings: Settings)->ResidualExpert:
    if path.stat().st_size>settings.parameter_budget*8+16*1024**2:raise ValueError('refiner exceeds configured budget')
    state=torch.load(path,map_location='cpu',weights_only=True)
    if state['version']!=1 or state['report']['base_sha256']!=digest(base_path):raise ValueError('refiner/base checkpoint mismatch')
    model=ResidualExpert(GeometryConfig.model_validate(state['config']))
    if sum(p.numel() for p in model.parameters())>settings.parameter_budget:raise ValueError('refiner parameter budget exceeded')
    model.load_state_dict(state['state'],strict=True);return model.eval()

@torch.inference_mode()
def text_refine(model: ResidualExpert, initial: np.ndarray,prompt: str, iterations: int,settings: Settings, *,locked: np.ndarray|None=None)->tuple[np.ndarray,list[dict]]:
    a=validate_field(initial);n=model.cfg.resolution
    if a.shape!=(n,)*3 or not 0<=iterations<=128:raise ValueError('refiner shape or iteration budget mismatch')
    lock=np.zeros_like(a,dtype=bool) if locked is None else np.asarray(locked)
    if lock.shape!=a.shape or lock.dtype!=bool:raise ValueError('invalid lock mask')
    def run(device: torch.device)->tuple[np.ndarray,list[dict]]:
        cond=text_features([prompt],model.cfg.text_dim,device);best=a.copy();dx=2/(n-1)
        def tensor(x:np.ndarray)->Tensor:return torch.from_numpy(x.copy()).to(device)[None,None]
        quality=float(model.quality(tensor(best),cond)[0]);history=[{'iteration':0,'predicted_iou':quality,'accepted':True}]
        for i in range(iterations):
            delta=model.update(tensor(best),cond)[0,0].cpu().numpy();chosen=None;score=quality
            for factor in (.25,.5,1.):
                candidate=(best+np.clip(factor*delta,-dx,dx)).astype(np.float32)
                for axis in range(3):np.moveaxis(candidate,axis,0)[[0,-1]]=model.cfg.truncation
                candidate[lock]=a[lock]
                try:
                    m=mesh_from_field(candidate);t=topology(m)
                    if any(t[k] for k in ('boundary_edges','nonmanifold_edges','degenerate_faces')):continue
                except ValueError:continue
                q=float(model.quality(tensor(candidate),cond)[0])
                if q>score+1e-5:chosen=candidate;score=q
            history.append({'iteration':i+1,'predicted_iou':score,'accepted':chosen is not None})
            if chosen is None:break
            best=chosen;quality=score
        return best,history
    estimate=sum(p.numel() for p in model.parameters())*4+n**3*model.cfg.channels*4*12
    return MemoryManager(settings.memory).inference([model],estimate,run)
