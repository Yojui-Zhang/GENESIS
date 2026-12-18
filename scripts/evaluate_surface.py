"""Use original triangles for measurement. No test labels enter the neural model."""
import argparse
import json
from pathlib import Path

import igl
import numpy as np
from scipy.ndimage import maximum_filter
import torch
import trimesh

from genesis_lite.gre.data import digest
from skimage.measure import marching_cubes
from genesis_lite.gre.field import validate_field, signed_distance
from genesis_lite.gre.surface_detail import DX, load_detail


def distances(a, b):
    points, idx = trimesh.sample.sample_surface(a, 8192, seed=123)
    d2, face, _ = igl.point_mesh_squared_distance(points, np.asarray(b.vertices),
                                                  np.asarray(b.faces))
    cos = (a.face_normals[idx] * b.face_normals[face]).sum(1)
    return np.sqrt(d2)/1.6, np.rad2deg(np.arccos(cos.clip(-1, 1))), points


def measure(field, ref, thin):
    # Keep unusable triangles in the diagnostic, record them as failures.
    v, f, _, _ = marching_cubes(validate_field(field, solid=True), 0.,
                               spacing=(2/(len(field)-1),)*3, allow_degenerate=False)
    pred = trimesh.Trimesh(v-1, f, process=False)
    if pred.volume < 0:
        pred.invert()
    p, pn, _ = distances(pred, ref)
    r, rn, pts = distances(ref, pred)
    seam = np.abs(pts).min(axis=1) < DX/2
    result = dict(degenerate=int((pred.area_faces<5e-13).sum()), mean_pct=50*(p.mean()+r.mean()), p95_pct=100*np.percentile(np.r_[p,r],95),
                  degrees=(pn.mean()+rn.mean())/2, seam_pct=100*r[seam].mean(),
                  pieces=int(pred.body_count), euler=int(pred.euler_number),
                  closed=bool(pred.is_watertight), faces=len(pred.faces))
    if len(field)==70 and thin.any():
        result['thin_recall']=float((field[thin]<0).mean())
    for tol in (0.25, 0.5, 1.0):
        precision, recall = (100*p<tol).mean(), (100*r<tol).mean()
        result[f'f{tol}']=2*precision*recall/max(precision+recall,1e-10)
    return result


@torch.no_grad()
def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', type=Path, default=Path('workspace/p0/gso'))
    parser.add_argument('--continuous', type=Path)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('models', type=Path, nargs='+')
    args = parser.parse_args()
    root = args.root
    source = root/'conversion.json'
    models = [load_detail(m) for m in args.models]
    report = dict(source=digest(source), models=[digest(m) for m in args.models], cases={})
    if args.continuous:
        from genesis_lite.gre import continuous
        from genesis_lite.config import Settings
        from genesis_lite.schema import MemoryConfig
        settings = Settings(memory=MemoryConfig(device='cpu'))
        legacy = continuous.load_detail(args.continuous, settings)
        report['continuous']=digest(args.continuous)
    for row in json.loads(source.read_text()):
        if row.get('split')!='test':
            continue
        name = row['id']
        print(name, flush=True)
        paths=[root/n/(name+'.npy') for n in ('24','70')]
        raw=root/'surfaces'/(name+'.npz')
        if digest(raw)!=row['surface_sha256'] or any(digest(f)!=row['hashes'][f.parent.name] for f in paths):
            raise ValueError(name)
        with np.load(raw) as data:
            ref = trimesh.Trimesh(data['v'], data['f'], process=False)
        x, target = map(np.load,paths)
        # Proxy only: shallow local maxima of interior depth.
        thin = (target<0) & (-target<DX/2) & (-target==maximum_filter(-target, size=3))
        t = torch.from_numpy(x)[None,None]
        base = torch.nn.functional.interpolate(t, size=(70,)*3, mode='trilinear', align_corners=True)
        fields = dict(binary=signed_distance(x<0), coarse=x, linear=base.numpy().squeeze(),
                      independent=models[0](t,0).numpy().squeeze(), reference70=target)
        if args.continuous:
            fields['continuous']=continuous.detail_field(legacy,x,name.replace('_',' '),70,settings)
        for i, net in enumerate(models):
            fields[f'net{i}']=net(t).numpy().squeeze()
        halo = models[0](t,3).numpy().squeeze()
        error = float(abs(halo-fields['net0']).max())
        if error>1e-6:
            raise ValueError('tile mismatch')
        report['cases'][name]=dict(halo_max=error, thin_count=int(thin.sum()),
            pieces=int(ref.body_count), euler=int(ref.euler_number),
            metrics={k:measure(f,ref,thin) for k,f in fields.items()})
    cases=list(report['cases'].values())
    report['macro']={}
    for k in cases[0]['metrics']:
        values=[r['metrics'][k] for r in cases]
        report['macro'][k]={m:float(np.mean([v[m] for v in values if m in v]))
                            for m in set().union(*values)}
        print(k,report['macro'][k])
    args.out.write_text(json.dumps(report,indent=2,allow_nan=False))


if __name__=='__main__':
    main()
