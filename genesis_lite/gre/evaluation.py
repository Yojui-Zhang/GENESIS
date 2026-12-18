from __future__ import annotations
from pathlib import Path
import time
from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from .learned import ResidualExpert
import numpy as np
from scipy.spatial import cKDTree
from .field import mesh_from_field, topology, validate_field
from .observe import observe, refine, score
from .data import ShapeDataset,digest
from .training import generate
from .model import GeometryExpert
from ..config import Settings
from ..world.mesh import Mesh


def surface_points(mesh: Mesh, count: int=2048, seed: int=0) -> tuple[np.ndarray,np.ndarray]:
    tri=np.asarray(mesh.vertices)[np.asarray(mesh.faces)]; norm=np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0]); area=np.linalg.norm(norm,axis=1);rng=np.random.default_rng(seed)
    ids=rng.choice(len(tri),size=count,p=area/area.sum()); t=tri[ids]; u=np.sqrt(rng.random(count))[:,None]; v=rng.random(count)[:,None]
    return (1-u)*t[:,0]+u*(1-v)*t[:,1]+u*v*t[:,2],norm[ids]/area[ids,None]


def metrics(candidate: np.ndarray, target: np.ndarray, threshold: float=.10) -> dict:
    target=validate_field(target,solid=True); candidate=validate_field(candidate)
    a,b=candidate<0,target<0
    iou=float((a&b).sum()/max((a|b).sum(),1));result={'occupancy_iou':iou,'valid':False,'chamfer_l1':None,'surface_fscore':None,'normal_angle_deg':None,'topology':None}
    try: m=mesh_from_field(candidate); t=mesh_from_field(target)
    except ValueError: return result
    p,pn=surface_points(m);q,qn=surface_points(t,seed=1);d1,i1=cKDTree(q).query(p);d2,i2=cKDTree(p).query(q)
    precision=(d1<=threshold).mean();recall=(d2<=threshold).mean();angle=np.degrees(np.arccos(np.clip((pn*qn[i1]).sum(1),-1,1)))
    topo=topology(m);valid=not any(topo[k] for k in ('boundary_edges','nonmanifold_edges','degenerate_faces'))
    result.update(valid=valid,chamfer_l1=float((d1.mean()+d2.mean())/2),surface_fscore=float(2*precision*recall/max(precision+recall,1e-12)),normal_angle_deg=float(angle.mean()),topology=topo)
    return result


def benchmark(model: GeometryExpert, root: Path, settings: Settings, *, steps: list[int], iterations: list[int], seeds: list[int], limit: int|None=None) -> dict:
    ds=ShapeDataset(root,'test',model.cfg.resolution);rows=[];n=len(ds) if limit is None else min(len(ds),limit)
    if n<1 or not steps or not iterations or not seeds: raise ValueError('empty benchmark')
    for i in range(n):
        prompt,target=ds[i]; rec=ds.rows[i]; given=[observe(target,a,r) for a in (0,1) for r in (False,True)];held=[observe(target,2,r) for r in (False,True)]
        for seed in seeds:
            for step in steps:
                start=time.perf_counter();candidate=generate(model,prompt,step,seed,settings);generation=time.perf_counter()-start
                for k in iterations:
                    start=time.perf_counter()
                    refined,history=refine(candidate,given,k) if k else (candidate,[])
                    refine_s=time.perf_counter()-start;result=metrics(refined,target);rows.append({'id':rec.id,'family':rec.family,'seed':seed,'steps':step,'refinement':k,'actual_iterations':max(0,len(history)-1),'generation_s':generation,'refinement_s':refine_s,'observed':score(refined,given),'heldout':score(refined,held),**result})
    summary=[]
    for step in steps:
        for k in iterations:
            group=[r for r in rows if r['steps']==step and r['refinement']==k]; valid=[r for r in group if r['valid']]
            summary.append({'steps':step,'refinement':k,'count':len(group),'valid':len(valid),'mean_iou':float(np.mean([r['occupancy_iou'] for r in group])),'mean_heldout_iou':float(np.mean([r['heldout']['silhouette_iou'] for r in group])),'mean_observed_iou':float(np.mean([r['observed']['silhouette_iou'] for r in group])),'mean_fscore_all':float(np.mean([r['surface_fscore'] if r['valid'] else 0. for r in group])),'mean_fscore_valid_only':float(np.mean([r['surface_fscore'] for r in valid])) if valid else None,'mean_chamfer_valid_only':float(np.mean([r['chamfer_l1'] for r in valid])) if valid else None,'mean_generation_s':float(np.mean([r['generation_s'] for r in group])),'mean_refinement_s':float(np.mean([r['refinement_s'] for r in group]))})
    return {'dataset_sha256':digest(root/'manifest.jsonl'),'mode':'synthetic matched prompt; four input depth views, two withheld axial views; no target SDF passed to refinement','threshold_normalized':.10,'summary':summary,'rows':rows}


def benchmark_text(model: GeometryExpert, expert: ResidualExpert, root: Path, settings: Settings, *, steps: int, iterations: list[int], seeds: list[int], limit: int|None=None) -> dict:
    from .learned import text_refine, ResidualExpert
    if not isinstance(expert,ResidualExpert):raise TypeError('expected ResidualExpert')
    ds=ShapeDataset(root,'test',model.cfg.resolution);n=len(ds) if limit is None else min(len(ds),limit);rows=[]
    if n<1 or not iterations or not seeds:raise ValueError('empty benchmark')
    for i in range(n):
        prompt,target=ds[i]
        for seed in seeds:
            initial=generate(model,prompt,steps,seed,settings)
            for k in iterations:
                start=time.perf_counter();a,h=text_refine(expert,initial,prompt,k,settings);elapsed=time.perf_counter()-start
                rows.append({'id':ds.rows[i].id,'family':ds.rows[i].family,'seed':seed,'steps':steps,'refinement':k,'history':h,'seconds':elapsed,**metrics(a,target)})
    summary=[]
    for k in iterations:
        g=[r for r in rows if r['refinement']==k];v=[r for r in g if r['valid']]
        summary.append({'refinement':k,'count':len(g),'valid':len(v),'mean_iou':float(np.mean([r['occupancy_iou'] for r in g])),'mean_fscore_all':float(np.mean([r['surface_fscore'] if r['valid'] else 0. for r in g])),'mean_chamfer_valid_only':float(np.mean([r['chamfer_l1'] for r in v])) if v else None,'mean_predicted_iou':float(np.mean([r['history'][-1]['predicted_iou'] for r in g])),'mean_seconds':float(np.mean([r['seconds'] for r in g])),'accepted_iterations':sum(sum(x['accepted'] for x in r['history'][1:]) for r in g)})
    return {'mode':'text-only; no test depth or target geometry provided to refinement; critic estimates IoU learned from training assets','dataset_sha256':digest(root/'manifest.jsonl'),'summary':summary,'rows':rows}


def benchmark_controls(model: GeometryExpert,root: Path,settings: Settings,limit: int|None=None)->dict:
    import torch
    from .data import synthetic_shape
    from .observe import reconstruct_hull
    from ..memory import MemoryManager
    ds=ShapeDataset(root,'test',model.cfg.resolution);n=len(ds) if limit is None else min(len(ds),limit);rows=[]
    if n<1:raise ValueError('empty control benchmark')
    for i in range(n):
        _,y=ds[i];x=synthetic_shape('ellipsoid',len(y),123);views=[observe(y,a,r) for a in (0,1) for r in (False,True)]
        def codec(device):
            with torch.inference_mode():return model.decode(model.encode(torch.from_numpy(y)[None,None].to(device)))[0,0].cpu().numpy().copy()
        recon=MemoryManager(settings.memory).inference([model],sum(p.numel() for p in model.parameters())*4+len(y)**3*model.cfg.channels*4*12,codec)
        for axis in range(3):np.moveaxis(recon,axis,0)[[0,-1]]=model.cfg.truncation
        for name,fn in [('ellipsoid',lambda:x),('ellipsoid_refined',lambda:refine(x,views,8)[0]),('direct_carving_hull',lambda:reconstruct_hull(views,len(y))),('codec_oracle_reconstruction',lambda:recon)]:
            start=time.perf_counter()
            try: a=fn();result=metrics(a,y)
            except ValueError as e: result={'valid':False,'occupancy_iou':0.,'surface_fscore':None,'error':str(e)}
            rows.append({'id':ds.rows[i].id,'family':ds.rows[i].family,'method':name,'seconds':time.perf_counter()-start,**result})
    summary=[]
    for name in sorted({r['method'] for r in rows}):
        g=[r for r in rows if r['method']==name];summary.append({'method':name,'count':len(g),'valid':sum(r['valid'] for r in g),'mean_iou':float(np.mean([r['occupancy_iou'] for r in g])),'mean_fscore_all':float(np.mean([r['surface_fscore'] if r['valid'] else 0. for r in g]))})
    return {'mode':'ellipsoid controls and 4-view direct carving; codec oracle sees complete target and is not a generator','dataset_sha256':digest(root/'manifest.jsonl'),'summary':summary,'rows':rows}
