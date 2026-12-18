from __future__ import annotations
from pathlib import Path
import numpy as np
import torch
from .training import load_native
from .materials import records,normalize_maps,spatial_features
from .memory import MemoryManager
from .config import Settings


def map_metrics(target: torch.Tensor, predicted: torch.Tensor) -> dict[str,float]:
    normal_angle=torch.rad2deg(torch.acos(((target[:,5:]*2-1)*(predicted[:,5:]*2-1)).sum(1).clamp(-1,1))).mean()
    return {'albedo_mae':float((target[:,:3]-predicted[:,:3]).abs().mean()),'roughness_mae':float((target[:,3]-predicted[:,3]).abs().mean()),'metallic_mae':float((target[:,4]-predicted[:,4]).abs().mean()),'normal_angle_deg':float(normal_angle),'metallic_mean_error':float((target[:,4].mean((1,2))-predicted[:,4].mean((1,2))).abs().mean()),'albedo_detail_mae':float(((target[:,:3,:,1:]-target[:,:3,:,:-1])-(predicted[:,:3,:,1:]-predicted[:,:3,:,:-1])).abs().mean())}

@torch.inference_mode()
def evaluate_material(root:Path,checkpoint:Path,settings:Settings,split:str='test',*,seeds:tuple[int,...]=(42,43,44),steps:int=20,integrator:str='euler')->dict:
    ds=records(root/'materials.jsonl',split)
    if not ds or not seeds or len(set(seeds))!=len(seeds):raise ValueError('held-out material split and unique sampling seeds required')
    m=load_native(checkpoint);manager=MemoryManager(settings.memory);c=m.cfg
    stats=[]
    with manager.stage([m],m.count()*12+c.size**2*c.channels*64) as d:
        for r in ds:
            target=r.load(root,c.size)[None].to(d);recon=normalize_maps(m.material.decode(m.material.encode(target)))
            g=torch.tensor([spatial_features(r.geometry_summary) if r.geometry_summary else [0.]*10],device=d);condition=m.condition([r.prompt],g,target[:,:3].mean((2,3)))
            generated=[m.material.sample(condition,c.size,steps,seed,c.latent,integrator) for seed in seeds]
            gstats=[map_metrics(target,x) for x in generated];row={'asset':r.asset_id,**map_metrics(target,recon),'generated':{k:float(np.mean([a[k] for a in gstats])) for k in gstats[0]},'generated_range_valid':all(bool(torch.isfinite(x).all() and x.min()>=0 and x.max()<=1) for x in generated),'generated_albedo_std':float(torch.stack(generated)[:,:,:3].std(0,unbiased=False).mean())}
            stats.append(row)
    keys=list(stats[0]['generated']);return {'split':split,'n':len(stats),'seeds':list(seeds),'steps':steps,'integrator':integrator,'reconstruction':{k:float(np.mean([r[k] for r in stats])) for k in keys},'generated_paired':{k:float(np.mean([r['generated'][k] for r in stats])) for k in keys},'generated_range_valid':all(r['generated_range_valid'] for r in stats),'generated_albedo_std':float(np.mean([r['generated_albedo_std'] for r in stats])),'details':stats,'note':'Autoencoder reconstruction differs from conditional sampling. Paired generation errors are diagnostics (a valid stochastic material need not match one target); no realism claim.'}
