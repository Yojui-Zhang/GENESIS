from __future__ import annotations
from pathlib import Path
import io,json,random
import numpy as np
import torch
from torch import nn,Tensor
import torch.nn.functional as F
from .materials import WorldEncoder,encode_text
from .world.contracts import Emotion,EMOTIONS
from .config import Settings
from .memory import MemoryManager
from .io import atomic_bytes

class EmotionExpert(nn.Module):
    # Independent from geometry and semantics by design; shared only through committed Agent state.
    def __init__(self,width:int=64)->None:
        super().__init__();self.width=width;self.encoder=WorldEncoder(width);self.head=nn.Sequential(nn.Linear(width+7,width),nn.SiLU(),nn.Linear(width,7))
    def forward(self,events:list[str],prior:Tensor)->Tensor:
        geo=torch.zeros((len(events),10),device=prior.device);z=self.encoder(encode_text(events,4096,prior.device),geo)
        return torch.sigmoid(self.head(torch.cat((z,prior),1)))
    @torch.inference_mode()
    def predict(self,event:str,prior:Emotion,settings:Settings)->Emotion:
        manager=MemoryManager(settings.memory);n=sum(p.numel()*p.element_size() for p in self.parameters())
        values=manager.inference([self],n*3,lambda d:self([event],torch.tensor([[getattr(prior,k) for k in EMOTIONS]],device=d))[0].cpu().tolist())
        return Emotion.model_validate(dict(zip(EMOTIONS,values)))


def distill_events(source:Path,out:Path,teacher)->dict:
    from .training import jsonl,write_jsonl
    from .language import check_splits
    rows=jsonl(source);check_splits(rows);accepted=[];rejected=[]
    for r in rows:
        try:
            p=Emotion.model_validate(r['previous']);e=teacher.emotion(r['event'],p);accepted.append({**r,'target':e.model_dump(),'teacher':str(teacher.path)})
        except (ValueError,RuntimeError) as exc:rejected.append({'event':r['event'],'reason':str(exc)})
    write_jsonl(out,accepted);write_jsonl(out.with_suffix('.rejected.jsonl'),rejected);return {'accepted':len(accepted),'rejected':len(rejected)}


def train_emotion(source:Path,out:Path,settings:Settings,epochs:int=3,width:int=64,lr:float=.001)->dict:
    from .training import jsonl
    from .language import check_splits
    if epochs<1 or width<16 or lr<=0 or out.exists():raise ValueError('invalid emotion training options')
    rows=jsonl(source);check_splits(rows);tr=[r for r in rows if r['split']=='train'];va=[r for r in rows if r['split']=='val']
    if not tr or not va:raise ValueError('emotion train and validation required')
    torch.manual_seed(42);rng=random.Random(42);model=EmotionExpert(width);manager=MemoryManager(settings.memory);history=[]
    def loss(r:dict,d:torch.device)->Tensor:
        p=Emotion.model_validate(r['previous']);t=Emotion.model_validate(r['target']);x=torch.tensor([[getattr(p,k) for k in EMOTIONS]],device=d);y=torch.tensor([[getattr(t,k) for k in EMOTIONS]],device=d)
        return F.mse_loss(model([r['event']],x),y)
    with manager.stage([model],sum(p.numel()*20 for p in model.parameters())) as d:
        opt=torch.optim.AdamW(model.parameters(),lr=lr)
        for _ in range(epochs):
            rng.shuffle(tr);model.train();vs=[]
            for r in tr:
                opt.zero_grad(set_to_none=True);l=loss(r,d)
                if not torch.isfinite(l):raise FloatingPointError('nonfinite emotion loss')
                l.backward();opt.step();vs.append(float(l.detach()))
            model.eval()
            with torch.no_grad():v=[float(loss(r,d)) for r in va]
            history.append({'train':sum(vs)/len(vs),'val':sum(v)/len(v)})
        del opt
    buf=io.BytesIO();torch.save({'version':8,'width':width,'state':model.state_dict(),'history':history},buf);atomic_bytes(out,buf.getvalue());return {'history':history}


def load_emotion(path:Path)->EmotionExpert:
    data=torch.load(path,weights_only=True,map_location='cpu')
    if data['version']!=8:raise ValueError('emotion v8 checkpoint required')
    m=EmotionExpert(data['width']);m.load_state_dict(data['state']);return m.eval()
