"""Four-domain training checkpoint. Only the timeline heads share temporal gradients."""
import argparse
import json
import math
from pathlib import Path
import torch
from torch import nn
from .config import Settings
from .gre.data import demo_data, digest
from .gre.training import train
from .gre.expected import train_expected
from .gre.model import GeometryConfig, text_features
from .materials import NativeConfig
from .training import demo, train_native, jsonl, write_jsonl
from .memory import MemoryManager
from .language import check_splits, train_lora


class Timeline(nn.Module):
    """Sample actor offset and camera orbit for continuous phase in a shot."""
    def __init__(self):
        super().__init__()
        self.trunk = nn.Sequential(nn.Linear(131,96),nn.SiLU(),nn.Linear(96,64),nn.SiLU())
        self.motion = nn.Linear(64,3)
        self.camera = nn.Linear(64,3)

    def forward(self, text, phase):
        h = self.trunk(torch.cat([text,phase,torch.sin(phase*math.pi),torch.cos(phase*math.pi)],1))
        return self.motion(h), self.camera(h)


def demo_tracks():
    for action in ['rise','slide','stay']:
        for camera in ['orbit','push','wide']:
            for i in range(33):
                t = i/32
                u = (1-math.cos(math.pi*t))/2
                yield dict(prompt=action+' '+camera, family=action+'_'+camera,
                           source='procedural-v1',license='project-generated',
                           split='val' if i%4==1 else 'train', phase=t,
                           motion=[.5*u if action=='slide' else 0,0,.6*u if action=='rise' else 0],
                           camera=[1.6*u if camera=='orbit' else 0,.4,3.5-1.2*u if camera=='push' else 3.5])


def fit_tracks(rows, settings, epochs):
    device = MemoryManager(settings.memory).choose(64*1024**2)
    torch.manual_seed(23)
    net = Timeline().to(device)
    opt = torch.optim.AdamW(net.parameters(),lr=.006)
    batches = []
    seen = set()
    for split in ('train','val'):
        part = [r for r in rows if r['split']==split]
        if not part:
            raise ValueError('empty timeline split')
        for r in part:
            key = (r['prompt'],r['phase'])
            if key in seen or not 0<=r['phase']<=1 or not r['source'] or not r['license']:
                raise ValueError('duplicate, unlicensed or invalid timeline sample')
            seen.add(key)
        text = text_features([r['prompt'] for r in part],128,device)
        values = torch.tensor([[r['phase'],*r['motion'],*r['camera']] for r in part],
                              device=device,dtype=torch.float32)
        if values.shape[1]!=7 or not torch.isfinite(values).all() or (values[:,6]<=0).any():
            raise ValueError('invalid timeline targets')
        batches.append((text,values))
    def loss(batch):
        text,y=batch
        m,c=net(text,y[:,:1])
        return torch.stack([(m-y[:,1:4]).square().mean(),(c-y[:,4:]).square().mean()])
    best=float('inf')
    for epoch in range(epochs):
        opt.zero_grad(set_to_none=True)
        err=loss(batches[0]).sum()
        if not torch.isfinite(err):
            raise RuntimeError('nonfinite timeline loss')
        err.backward()
        opt.step()
        with torch.no_grad():
            val=loss(batches[1])
            if val.sum().item()<best:
                best=val.sum().item()
                result=dict(state={k:v.detach().cpu().clone() for k,v in net.state_dict().items()},
                            epoch=epoch+1, motion_val_mse=val[0].item(),camera_val_mse=val[1].item())
    return result


def mix_scenes(supervised, teacher):
    rows=jsonl(supervised)
    labels=jsonl(teacher)
    if not labels or any(r['split']!='train' or not r.get('teacher') or r.get('verified')!='curated' for r in labels):
        raise ValueError('expected verified training-only teacher labels')
    check_splits(rows+labels)
    merged={}
    for row in rows+labels:
        if row['split'] not in ('train','val'):
            raise ValueError('test data excluded')
        key=(row['prompt'],json.dumps(row['world'],sort_keys=True))
        prev=merged.get(key)
        if prev and (prev['split']!=row['split'] or prev['expected']!=row['expected']):
            raise ValueError('conflicting label or split')
        merged[key]=row
    return list(merged.values())


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--config',type=Path,default=Path('configs/train_cuda.json'))
    for key in ('geometry','materials','tracks','scenes','distilled','student'):
        p.add_argument('--'+key,type=Path)
    for key,n in [('codec',35),('flow',60),('refine',20),('appearance',12),('timeline',300)]:
        p.add_argument('--'+key,type=int,default=n)
    a=p.parse_args()
    if min(a.codec,a.flow,a.refine,a.appearance,a.timeline)<1:
        p.error('epoch counts must be positive')
    if any([a.scenes,a.distilled,a.student]) and not all([a.scenes,a.distilled,a.student]):
        p.error('optional semantic training needs --scenes, --distilled and --student')
    s=Settings.model_validate_json(a.config.read_text())
    device=MemoryManager(s.memory).choose(1)
    print('device',device,flush=True)
    torch.set_num_threads(2)
    root=a.out
    root.mkdir(parents=True,exist_ok=False)
    g=a.geometry or root/'geometry'
    m=a.materials or root/'materials'
    if not a.geometry:
        demo_data(g,100,24,300)
    if not a.materials:
        demo(m,48,32)
    rows=jsonl(a.tracks) if a.tracks else list(demo_tracks())
    write_jsonl(root/'tracks.jsonl',rows)
    if a.scenes:
        write_jsonl(root/'mixed.jsonl',mix_scenes(a.scenes,a.distilled))
    torch.use_deterministic_algorithms(True)
    train(g,root/'base.pt',GeometryConfig(conditioning='spatial_anchor'),s,
          codec_epochs=a.codec,flow_epochs=a.flow,lr=.001)
    train_expected(root/'base.pt',g,root/'expected.pt',s,epochs=a.refine)
    torch.use_deterministic_algorithms(False)
    train_native(m,root/'material.pt',s,NativeConfig(size=32),epochs=a.appearance)
    track=fit_tracks(rows,s,a.timeline)
    print('timeline',track['motion_val_mse'],track['camera_val_mse'],flush=True)
    bundle=dict(version=1,timeline=track,device=str(device),
                data={str(x):digest(x) for x in [g/'manifest.jsonl',m/'materials.jsonl',m/'ranking.jsonl',root/'tracks.jsonl']})
    for name in ['base','expected','material']:
        bundle[name]=(root/(name+'.pt')).read_bytes()
    if a.scenes:
        train_lora(root/'mixed.jsonl',a.student,root/'adapter',s,epochs=1,accum=2)
        bundle['semantic']=dict(student=str(a.student),mixed_sha256=digest(root/'mixed.jsonl'),
                                adapter={f.name:f.read_bytes() for f in (root/'adapter').iterdir() if f.is_file()})
    torch.save(bundle,root/'production.pt.tmp')
    (root/'production.pt.tmp').rename(root/'production.pt')


if __name__=='__main__':
    main()
