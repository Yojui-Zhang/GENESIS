from __future__ import annotations
from pathlib import Path
import io, time
import numpy as np
import torch
from torch.utils.data import DataLoader
from ..config import Settings
from ..memory import MemoryManager, training_telemetry
from ..io import atomic_bytes
from .data import ShapeDataset, digest
from .model import GeometryConfig, GeometryExpert, text_features


def train(root: Path, out: Path, cfg: GeometryConfig, settings: Settings, *, codec_epochs: int=20, flow_epochs: int=30, batch: int=8, lr: float=.002, seed: int=42) -> dict:
    if out.exists(): raise FileExistsError('checkpoint already exists; use a new revision')
    if min(codec_epochs,flow_epochs,batch)<1 or not 0<lr<1: raise ValueError('invalid training settings')
    torch.manual_seed(seed); model=GeometryExpert(cfg); count=sum(p.numel() for p in model.parameters())
    if count>settings.parameter_budget: raise ValueError('geometry parameter budget exceeded')
    train_set=ShapeDataset(root,'train',cfg.resolution); val_set=ShapeDataset(root,'val',cfg.resolution)
    loader=DataLoader(train_set,batch_size=batch,shuffle=True,generator=torch.Generator().manual_seed(seed))
    val_loader=DataLoader(val_set,batch_size=batch,shuffle=False)
    estimate=count*20+batch*cfg.resolution**3*cfg.channels*4*24
    manager=MemoryManager(settings.memory); device=manager.choose(estimate); model.to(device)
    history=[]; start=time.perf_counter()
    for stage,epochs in [('codec',codec_epochs),('flow',flow_epochs)]:
        for name,p in model.named_parameters(): p.requires_grad_(name.startswith(('encoder','decoder')) if stage=='codec' else not name.startswith(('encoder','decoder')))
        optimizer=torch.optim.AdamW([p for p in model.parameters() if p.requires_grad],lr=lr)
        best=float('inf'); best_state=None
        for epoch in range(epochs):
            model.train(); total=0.; n=0
            for prompts,fields in loader:
                x=fields[:,None].to(device); optimizer.zero_grad(set_to_none=True)
                loss=model.codec_loss(x) if stage=='codec' else model.flow_loss(x,text_features(list(prompts),cfg.text_dim,device))
                if not torch.isfinite(loss): raise RuntimeError('nonfinite training loss')
                loss.backward(); torch.nn.utils.clip_grad_norm_([p for p in model.parameters() if p.requires_grad],1.); optimizer.step()
                total+=float(loss.detach())*len(x); n+=len(x)
            model.eval(); vt=0.; vn=0
            with torch.no_grad(), torch.random.fork_rng(devices=[device.index or 0] if device.type=='cuda' else []):
                torch.manual_seed(seed+10000)
                for prompts,fields in val_loader:
                    x=fields[:,None].to(device); loss=model.codec_loss(x) if stage=='codec' else model.flow_loss(x,text_features(list(prompts),cfg.text_dim,device)); vt+=float(loss)*len(x);vn+=len(x)
            record={'stage':stage,'epoch':epoch+1,'train':total/n,'val':vt/vn}; history.append(record)
            if vt/vn<best:
                best=vt/vn; best_state={k:v.detach().cpu().clone() for k,v in model.state_dict().items()}
            if epoch==0 or (epoch+1)%5==0 or epoch+1==epochs: print(record,flush=True)
        if best_state is None: raise RuntimeError('no valid checkpoint')
        model.load_state_dict(best_state)
    report={**training_telemetry(device),"parameters":count,'train':len(train_set),'val':len(val_set),'seconds':time.perf_counter()-start,'history':history,'seed':seed,'manifest_sha256':digest(root/'manifest.jsonl'),'config':cfg.model_dump()}
    buf=io.BytesIO(); torch.save({'version':1,'config':cfg.model_dump(),'state':model.cpu().state_dict(),'report':report},buf); atomic_bytes(out,buf.getvalue())
    return report


def load_model(path: Path, settings: Settings) -> GeometryExpert:
    if path.stat().st_size > settings.parameter_budget*8+16*1024**2: raise ValueError('checkpoint exceeds configured budget')
    state=torch.load(path,map_location='cpu',weights_only=True)
    if state['version']!=1: raise ValueError('unsupported geometry checkpoint')
    model=GeometryExpert(GeometryConfig.model_validate(state['config']))
    if sum(p.numel() for p in model.parameters())>settings.parameter_budget: raise ValueError('geometry parameter budget exceeded')
    model.load_state_dict(state['state'],strict=True); return model.eval()


def generate(model: GeometryExpert, prompt: str, steps: int, seed: int, settings: Settings, integrator: str='euler') -> np.ndarray:
    cfg=model.cfg; estimate=sum(p.numel() for p in model.parameters())*4+cfg.resolution**3*cfg.channels*4*12
    return MemoryManager(settings.memory).inference([model],estimate,lambda _: model.sample(prompt,steps,seed,integrator=integrator))
