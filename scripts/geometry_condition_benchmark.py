from __future__ import annotations
from pathlib import Path
import argparse,json
import numpy as np
import torch
from genesis_lite.gre.training import load_model,generate
from genesis_lite.gre.data import ShapeDataset,PROMPTS
from genesis_lite.config import Settings
from genesis_lite.schema import MemoryConfig
from genesis_lite.io import atomic_bytes


def main()->None:
    p=argparse.ArgumentParser();p.add_argument('--global-checkpoint',type=Path,required=True);p.add_argument('--anchor-checkpoint',type=Path,required=True);p.add_argument('--data',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--device',default='cpu');a=p.parse_args();torch.set_num_threads(2)
    s=Settings(memory=MemoryConfig(device=a.device));rows=[];base=load_model(a.global_checkpoint,s);d=ShapeDataset(a.data,'test',base.cfg.resolution);targets:dict[str,list[np.ndarray]]={}
    for i,r in enumerate(d.rows[:10]):targets.setdefault(r.family,[]).append(d[i][1]<0)
    if set(targets)!=set(PROMPTS):raise ValueError('expected all synthetic families in first ten records')
    for label,model in [('global',base),('spatial_anchor',load_model(a.anchor_checkpoint,s))]:
        if model.cfg.resolution!=base.cfg.resolution:raise ValueError('mismatched resolution')
        for family,prompt in PROMPTS.items():
            for seed in [42,43]:
                pred=generate(model,prompt,32,seed,s)<0;ious={f:float(np.mean([(pred&t).sum()/max((pred|t).sum(),1) for t in ts])) for f,ts in targets.items()};nearest=max(ious,key=ious.get);rows.append({'model':label,'family':family,'seed':seed,'nearest_family':nearest,'iou_by_family':ious,'correct':nearest==family})
    summary=[{'model':label,'count':sum(r['model']==label for r in rows),'correct':sum(r['model']==label and r['correct'] for r in rows),'mean_target_iou':float(np.mean([r['iou_by_family'][r['family']] for r in rows if r['model']==label]))} for label in ['global','spatial_anchor']]
    atomic_bytes(a.out,json.dumps({'mode':'synthetic nearest-family occupancy IoU; not natural-language semantic benchmark','summary':summary,'rows':rows},indent=2).encode())

if __name__=='__main__':main()
