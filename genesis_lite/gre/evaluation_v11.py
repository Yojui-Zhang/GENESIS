from __future__ import annotations
from pathlib import Path
import time
import hashlib
from ..memory import MemoryManager
import numpy as np
import torch
from ..config import Settings
from .data import ShapeDataset, digest
from .model import GeometryExpert
from .training import generate
from .ranking import CandidateRefiner, ranked_refine, quality_targets, utility
from .learned import ResidualExpert, text_refine
from .continuous import ContinuousDetail, detail_field, resize_field
from .evaluation import metrics


def benchmark_ranked(base:GeometryExpert,ranker:CandidateRefiner,root:Path,settings:Settings,*,legacy:ResidualExpert|None=None,steps:int=32,iterations:list[int],seeds:list[int],limit:int|None=None,audit:bool=False)->dict:
    ds=ShapeDataset(root,'test',base.cfg.resolution);rows=[];n=len(ds) if limit is None else min(limit,len(ds))
    if n<1 or not seeds or not iterations or any(k<1 or k>128 for k in iterations):raise ValueError('invalid benchmark')
    if audit:
        needed = 3 * max(iterations) * base.cfg.resolution**3 * 4
        if needed > MemoryManager(settings.memory).report(torch.device("cpu"))["ram_available"] // 2:
            raise MemoryError("audit buffers exceed RAM budget")
    conditions = set()
    def measured(a:np.ndarray,y:np.ndarray)->dict:
        result=metrics(a,y);x=torch.from_numpy(a)[None,None];t=torch.from_numpy(y)[None,None]
        result['true_utility']=float(utility(quality_targets(x,t,base.cfg.truncation))[0]);return result
    for i in range(n):
        prompt,y=ds[i]
        for seed in seeds:
            conditions.add((prompt, seed))
            started=time.perf_counter()
            a=generate(base,prompt,steps,seed,settings)
            generation_seconds=time.perf_counter()-started
            before=measured(a,y)
            rows.append(dict(id=ds.rows[i].id,family=ds.rows[i].family,seed=seed,method='initial',generation_seconds=generation_seconds,field_hash=hashlib.sha256(a.tobytes()).hexdigest(),iterations=0,accepted=0,**before))
            for k in iterations:
                fields = {} if audit else None
                methods=[('ranked',lambda:ranked_refine(ranker,a,prompt,k,settings,audit=fields))]
                if legacy is not None:methods.append(('legacy',lambda:text_refine(legacy,a,prompt,k,settings)))
                for method,run in methods:
                    start=time.perf_counter()
                    b,h=run()
                    elapsed=time.perf_counter()-start
                    scoring=time.perf_counter()
                    m=measured(b,y)
                    if method=="ranked" and fields is not None:
                        parent=a
                        for step in h[1:]:
                            step["parent_hash"]=hashlib.sha256(parent.tobytes()).hexdigest()
                            for candidate in step["candidates"]:
                                v=fields.get((step["iteration"],candidate["candidate"]))
                                if v is None:
                                    continue
                                candidate["field_hash"]=hashlib.sha256(v.tobytes()).hexdigest()
                                candidate["offline"]=measured(v,y)
                                if candidate["candidate"]==step["selected"]:
                                    parent=v
                        fields.clear()
                    rows.append(dict(id=ds.rows[i].id,family=ds.rows[i].family,seed=seed,method=method,iterations=k,accepted=sum(r['accepted'] for r in h[1:]),iou_gain=m['occupancy_iou']-before['occupancy_iou'],utility_gain=m['true_utility']-before['true_utility'],fscore_gain=(m['surface_fscore'] or 0)-(before['surface_fscore'] or 0),seconds=elapsed,offline_seconds=time.perf_counter()-scoring,
                        field_hash=hashlib.sha256(b.tobytes()).hexdigest(),attempted=len(h)-1,
                        stop="no_winner" if not h[-1]["accepted"] else "budget",history=h,**m))
    summary=[]
    for method,k in sorted({(r['method'],r['iterations']) for r in rows}):
        g=[r for r in rows if (r['method'],r['iterations'])==(method,k)];v=[r for r in g if r['valid']];acc=[r for r in g if r['accepted']]
        summary.append(dict(method=method,iterations=k,count=len(g),valid=len(v),accepted_cases=len(acc),accepted_iterations=sum(r['accepted'] for r in g),mean_iou=float(np.mean([r['occupancy_iou'] for r in g])),mean_fscore_all=float(np.mean([(r['surface_fscore'] or 0) if r['valid'] else 0 for r in g])),mean_chamfer_valid_only=float(np.mean([r['chamfer_l1'] for r in v])) if v else None,mean_utility=float(np.mean([r['true_utility'] for r in g])),beneficial_accepted=sum(r.get('utility_gain',0)>.005 for r in acc),harmful_accepted=sum(r.get('utility_gain',0)<-.005 for r in acc),iou_regressions=sum(r.get('iou_gain',0)<-.005 for r in acc)))
    return dict(schema_version=2,steps=steps,ranker=type(ranker).__name__,audit=audit,unique_conditions=len(conditions),mode='text only',dataset_sha256=digest(root/'manifest.jsonl'),summary=summary,rows=rows)


def benchmark_detail(model:ContinuousDetail,root:Path,settings:Settings,*,checkpoint:Path)->dict:
    state=torch.load(checkpoint,map_location='cpu',weights_only=True);fine=state['report']['fine'];ds=ShapeDataset(root,'test',fine);rows=[]
    for i,(prompt,y) in enumerate(ds):
        low=resize_field(torch.from_numpy(y)[None,None],model.coarse);a=resize_field(low,fine)[0,0].numpy();b=detail_field(model,low[0,0].numpy(),prompt,fine,settings)
        for method,v in [('trilinear',a),('continuous',b)]:
            rows.append(dict(id=ds.rows[i].id,family=ds.rows[i].family,method=method,field_mae=float(np.abs(v-y).mean()),**metrics(v,y,threshold=.025)))
    summary=[]
    for method in ('trilinear','continuous'):
        g=[r for r in rows if r['method']==method];v=[r for r in g if r['valid']]
        summary.append(dict(method=method,count=len(g),valid=len(v),mean_iou=float(np.mean([r['occupancy_iou'] for r in g])),mean_fscore_all=float(np.mean([(r['surface_fscore'] or 0) if r['valid'] else 0 for r in g])),mean_chamfer_valid_only=float(np.mean([r['chamfer_l1'] for r in v])) if v else None,mean_normal_angle_valid_only=float(np.mean([r['normal_angle_deg'] for r in v])) if v else None,mean_field_mae=float(np.mean([r['field_mae'] for r in g]))))
    return dict(mode='super-resolution from target-derived coarse samples, not text generation; same coarse input for both paths',dataset_sha256=digest(root/'manifest.jsonl'),summary=summary,rows=rows)
