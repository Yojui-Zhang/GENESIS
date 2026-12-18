"""Blind object evaluation. Only prior and six first-hit images cross the inference boundary."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import subprocess

import igl
import numpy as np
from scipy.ndimage import map_coordinates
import trimesh

from depth_data import BIN, HOLDOUT, PRIOR, N, observe, sources, surface
from evaluate_surface import measure
from genesis_lite.gre.data import digest
from genesis_lite.gre.surface_detail import DX, load_detail
from genesis_lite.io import atomic_bytes


def wall_probes(ref: trimesh.Trimesh) -> np.ndarray:
    # First opposite-facing intersection along a surface normal.
    v,f=np.asarray(ref.vertices),np.asarray(ref.faces)
    tree=igl.AABB()
    tree.init(v,f)
    p,faces=trimesh.sample.sample_surface(ref,8192,seed=457)
    n=ref.face_normals[faces]
    ids,t,_=tree.intersect_ray_first(v,f,p-1e-6*n,-n)
    t+=1e-6
    valid=(ids>=0)&(t>=1/69)&(t<DX)&((n*ref.face_normals[ids]).sum(1)<-.75)
    q=p[valid]
    direction=n[valid]
    dist=t[valid,None]
    probes=np.stack([q-direction*dist*.5,q+direction/69,q-direction*(dist+1/69)])
    # Discard adjacent contacts or folds whose probe labels are ambiguous.
    if not len(q):
        return probes
    sdf=igl.signed_distance(probes.reshape(-1,3),v,f,
        igl.SignedDistanceType.SIGNED_DISTANCE_TYPE_FAST_WINDING_NUMBER)[0].reshape(3,-1)
    return probes[:,(sdf[0]<0)&(sdf[1]>0)&(sdf[2]>0)]


def score(field: np.ndarray, ref: trimesh.Trimesh, probes: np.ndarray) -> dict:
    m=measure(field,ref,np.array([],bool))
    if probes.shape[1]:
        values=map_coordinates(field,((1+probes)*(len(field)-1)/2).transpose(2,0,1),order=1)
        m['inside']=float((values[0]<0).mean())
        m['wall']=float(((values[0]<0)&(values[1]>0)&(values[2]>0)).mean())
    m['topology_match']=bool(m['closed'] and not m['degenerate'] and
                              m['pieces']==ref.body_count and m['euler']==ref.euler_number)
    return m


def evaluate(job: tuple) -> tuple[str,dict]:
    row,models,root=job
    name=row['id']
    folder=root/name
    observe(HOLDOUT,row,folder,load_detail(PRIOR))
    ref=trimesh.Trimesh(*surface(HOLDOUT,row),process=False)
    probes=wall_probes(ref)
    m={'prior':score(np.fromfile(folder/'prior.f32','f4').reshape((70,)*3),ref,probes)}
    native={}
    for key,mode in [('hull','hull')]+[(p.name,p) for p in models]+[('wall_support',models[0]),('keep_hull',models[0])]:
        out=folder/key
        policies={'wall_support':'--wall-support','keep_hull':'--keep-hull'}
        args=['1000000',policies[key]] if key in policies else []
        run=subprocess.run([BIN/'genesis-depth',folder/'prior.f32',folder/'depth.f32',mode,out,*args])
        if run.returncode not in (0,2):
            raise RuntimeError(name)
        native[key]=json.loads((out/'report.json').read_text())
        field=np.fromfile(out/'field.f32','f4').reshape((N,)*3)
        if key=='keep_hull':
            hull=np.fromfile(folder/'hull/field.f32','f4')
            if not np.array_equal(hull<0,field.ravel()<0):
                raise ValueError('hull sign violation')
        m[key]=score(field,ref,probes)
        native[key]['field_sha256']=digest(out/'field.f32')
        if run.returncode==0:
            obj=trimesh.load(out/'mesh.obj',process=False)
            native[key].update(obj_closed=bool(obj.is_watertight),obj_pieces=int(obj.body_count),
                               obj_euler=int(obj.euler_number),obj_winding=bool(obj.is_winding_consistent))
        native[key]['obj_match']=bool(run.returncode==0 and obj.is_watertight and
            obj.is_winding_consistent and obj.body_count==ref.body_count and obj.euler_number==ref.euler_number)
    result=dict(metrics=m,probes=probes.shape[1],euler=int(ref.euler_number),
                pieces=int(ref.body_count),native=native,depth_sha256=digest(folder/'depth.f32'))
    atomic_bytes(folder/'metrics.json',json.dumps(result,allow_nan=False).encode())
    print(name,probes.shape[1],flush=True)
    return name,result


def main() -> None:
    p=argparse.ArgumentParser()
    p.add_argument('out',type=Path)
    p.add_argument('models',type=Path,nargs='+')
    p.add_argument('--workers',type=int,default=2)
    args=p.parse_args()
    names=[m.name for m in args.models]
    if len(set(names+['prior','hull','features','wall_support','keep_hull']))!=len(names)+5 or not 1<=args.workers<=8:
        p.error('use distinct model names and 1–8 workers')
    args.out.mkdir(parents=True)
    jobs=[(r,args.models,args.out) for r in sources(HOLDOUT,{'test'})]
    with ProcessPoolExecutor(args.workers) as pool:
        cases=dict(pool.map(evaluate,jobs))
    macro={}
    for k in ['prior','hull']+names+['wall_support','keep_hull']:
        metrics=[v['metrics'][k] for v in cases.values()]
        macro[k]={n:float(np.mean([m[n] for m in metrics if n in m])) for n in set().union(*metrics)}
        print(k,macro[k])
    report=dict(prior=digest(PRIOR),source=digest(HOLDOUT/'conversion.json'),
                binary=digest(BIN/'genesis-depth'),cases=cases,macro=macro)
    atomic_bytes(args.out/'results.json',json.dumps(report,indent=2,allow_nan=False).encode())


if __name__=='__main__':
    main()
