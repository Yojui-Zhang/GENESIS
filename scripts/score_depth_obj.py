"""Measure actual native meshes against source triangles, independent of field extraction."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path

import numpy as np
import trimesh

from depth_data import HOLDOUT, sources, surface
from evaluate_surface import distances
from genesis_lite.gre.data import digest
from genesis_lite.io import atomic_bytes


def compare(job: tuple) -> tuple[str,dict]:
    row,folder,case=job
    name=row['id']
    ref=trimesh.Trimesh(*surface(HOLDOUT,row),process=False)
    scores={}
    for key,report in case['native'].items():
        path=folder/name/key/'mesh.obj'
        if 'mesh_rejected' in report:
            scores[key]=dict(f05=0.,rejected=True)
            continue
        pred=trimesh.load(path,process=False)
        p,pn,_=distances(pred,ref)
        r,rn,_=distances(ref,pred)
        prec=(p<.005).mean()
        recall=(r<.005).mean()
        scores[key]=dict(f05=2*prec*recall/max(prec+recall,1e-12),mean_pct=50*(p.mean()+r.mean()),
                         p95_pct=np.percentile(np.r_[p,r],95)*100,degrees=(pn.mean()+rn.mean())/2,
                         topology=bool(pred.is_watertight and pred.is_winding_consistent and
                                       pred.body_count==ref.body_count and pred.euler_number==ref.euler_number),
                         sha256=digest(path))
    return name,scores


def main() -> None:
    parser=argparse.ArgumentParser()
    parser.add_argument('folder',type=Path)
    args=parser.parse_args()
    result=json.loads((args.folder/'results.json').read_text())
    jobs=[(r,args.folder,result['cases'][r['id']]) for r in sources(HOLDOUT,{'test'})]
    with ProcessPoolExecutor(3) as pool:
        scores=dict(pool.map(compare,jobs))
    macro={}
    for key in next(iter(scores.values())):
        rows=[m[key] for m in scores.values()]
        macro[key]={k:float(np.mean([r[k] for r in rows if k in r]))
                    for k in ('f05','mean_pct','p95_pct','degrees','topology') if any(k in r for r in rows)}
        macro[key]['rejected']=sum(bool(r.get('rejected')) for r in rows)
        print(key,macro[key],flush=True)
    atomic_bytes(args.folder/'obj.json',json.dumps(dict(cases=scores,macro=macro),indent=2,allow_nan=False).encode())


if __name__=='__main__':
    main()
