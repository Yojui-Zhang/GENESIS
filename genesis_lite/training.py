from __future__ import annotations
from pathlib import Path
from typing import Sequence
import io, json, random
import numpy as np
import torch
from torch import Tensor
import torch.nn.functional as F
from PIL import Image
from .materials import NativeModel,NativeConfig,MaterialRecord,records,spatial_features,linear_to_srgb
from .planning import summary
from .world.registry import builtin
from .config import Settings
from .memory import MemoryManager
from .io import atomic_bytes


def jsonl(path: Path)->list[dict]:
    return [json.loads(s) for s in path.read_text(encoding='utf-8').splitlines() if s.strip()]

def write_jsonl(path: Path, rows: Sequence[dict])->None:
    atomic_bytes(path,(''.join(json.dumps(row,ensure_ascii=False)+'\n' for row in rows)).encode())


def demo(root: Path,count: int=24,size: int=32)->None:
    if count<8 or size<16:raise ValueError('demo requires at least eight materials')
    root.mkdir(parents=True,exist_ok=True);rows=[];rank=[];scene=[];emotions=[]
    rng=np.random.default_rng(48);catalog={k:summary(v) for k,v in builtin().items()};names=sorted(catalog)
    xx,yy=np.meshgrid(np.linspace(0,2*np.pi,size,endpoint=False),np.linspace(0,2*np.pi,size,endpoint=False))
    for i in range(count):
        folder=root/f'asset-{i}';folder.mkdir(exist_ok=True);base=rng.uniform(.1,.8,3);phase=rng.uniform(0,2*np.pi);metal=float(i%3==0)
        signal=np.sin((1+i%4)*xx+phase)*np.cos((1+i%5)*yy)
        rgb=np.clip(base[None,None,:]+.08*signal[...,None],0,1);rough=np.clip(.6-.25*metal+.1*signal,0,1);normal=np.stack((.5+.1*np.sin(xx),.5+.1*np.cos(yy),np.full_like(xx,.98)),-1)
        for name,array in [('albedo',linear_to_srgb(rgb)),('roughness',rough),('normal',normal)]:Image.fromarray(np.uint8(np.clip(array,0,1)*255)).save(folder/f'{name}.png')
        split='val' if i%5==0 else 'train';prompt='brushed metal' if metal else 'matte ceramic';kind=names[i%len(names)]
        rows.append(dict(asset_id=folder.name,prompt=prompt,albedo=f'{folder.name}/albedo.png',roughness=f'{folder.name}/roughness.png',metallic_constant=metal,normal=f'{folder.name}/normal.png',license='synthetic-demo',split=split,geometry_summary=catalog[kind]))
        rank.append(dict(prompt=f'create {kind}',catalog=catalog,target=kind,split=split))
    write_jsonl(root/'materials.jsonl',rows);write_jsonl(root/'ranking.jsonl',rank)


def save_native(path: Path,model: NativeModel,history: dict)->None:
    buf=io.BytesIO();torch.save({'version':8,'config':model.cfg.model_dump(),'state':model.state_dict(),'history':history},buf);atomic_bytes(path,buf.getvalue())

def load_native(path: Path)->NativeModel:
    data=torch.load(path,map_location='cpu',weights_only=True)
    if data['version']!=8:raise ValueError('v0.8 native checkpoint required')
    m=NativeModel(NativeConfig.model_validate(data['config']));m.load_state_dict(data['state']);return m.eval()


def train_native(root: Path,out: Path,settings: Settings,cfg: NativeConfig,epochs: int=3,batch: int=4,lr: float=.001,threads: int=2)->dict:
    if min(epochs,batch,threads)<1 or lr<=0 or out.exists():raise ValueError('invalid training options or existing output')
    torch.manual_seed(42);torch.set_num_threads(threads);rng=random.Random(42);m=NativeModel(cfg)
    if m.count()>settings.parameter_budget:raise ValueError('native parameter budget exceeded')
    train,val=records(root/'materials.jsonl','train'),records(root/'materials.jsonl','val')
    ranks=jsonl(root/'ranking.jsonl');rt=[r for r in ranks if r['split']=='train'];rv=[r for r in ranks if r['split']=='val']
    if not all((train,val,rt,rv)):raise ValueError('material and ranking train/val sets required')
    manager=MemoryManager(settings.memory);history={};params=list(m.parameters())
    # Actual joint objective: the same world encoder receives ranking and material-flow gradients in one update.
    def losses(items:list[MaterialRecord],r:dict,device:torch.device)->tuple[Tensor,Tensor,Tensor]:
        maps=torch.stack([a.load(root,cfg.size) for a in items]).to(device)
        cond=m.condition([a.prompt for a in items],torch.tensor([spatial_features(a.geometry_summary) if a.geometry_summary else [0.]*10 for a in items],device=device),maps[:,:3].mean((2,3)))
        recon,flow=m.material.loss(maps,cond)
        catalog=r['catalog'];names=sorted(catalog);g=torch.tensor([spatial_features(catalog[k]) for k in names],device=device)
        scores=m.rank(r['prompt'],[k+' '+catalog[k]['description'] for k in names],g)
        rank=F.cross_entropy(scores,torch.tensor([names.index(r['target'])],device=device));return recon,flow,rank
    estimate=m.count()*20+batch*cfg.size**2*cfg.channels*64
    with manager.stage([m],estimate) as d:
        opt=torch.optim.AdamW(params,lr=lr);micro=batch
        for epoch in range(epochs):
            m.train();rng.shuffle(train);tot=np.zeros(3);n=0
            for i in range(0,len(train),batch):
                items=train[i:i+batch];r=rt[(i//batch+epoch)%len(rt)]
                while True:
                    opt.zero_grad(set_to_none=True);sums=np.zeros(3);oom=False
                    try:
                        for j in range(0,len(items),micro):
                            chunk=items[j:j+micro];w=len(chunk)/len(items);values=losses(chunk,r,d)
                            loss=(values[0]+values[1]+.3*values[2])*w
                            if not torch.isfinite(loss):raise FloatingPointError('nonfinite training loss')
                            loss.backward();sums+=np.array([float(x.detach()) for x in values])*w
                            del loss,values
                    except torch.OutOfMemoryError:oom=True
                    if not oom:break
                    opt.zero_grad(set_to_none=True);manager.release()
                    if micro==1 or d.type!='cuda':raise RuntimeError('native training OOM at minimum microbatch')
                    micro=max(1,micro//2)
                torch.nn.utils.clip_grad_norm_(params,1.,error_if_nonfinite=True);opt.step();tot+=sums;n+=1
            m.eval();vv=[]
            with torch.no_grad():
                for i in range(0,len(val),micro):vv.append([float(x) for x in losses(val[i:i+micro],rv[i%len(rv)],d)])
            history[str(epoch+1)]={'train':(tot/n).tolist(),'val':np.mean(vv,axis=0).tolist(),'device':str(d),'microbatch':micro}
            print(history[str(epoch+1)],flush=True)
        del opt
    save_native(out,m,history);return history
