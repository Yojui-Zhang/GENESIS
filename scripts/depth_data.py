"""Generate orthographic observations and sparse teacher samples from locked scans."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess

import igl
import numpy as np
import torch

from genesis_lite.gre.data import digest
from genesis_lite.gre.surface_detail import load_detail
from genesis_lite.io import atomic_bytes

BIN = Path('build/runtime/bin')
BASE = Path('workspace/p0/gso')
HOLDOUT = Path('workspace/p1/gso')
PRIOR = Path('workspace/p0/s17/best.pt')
N = 139


def sources(root: Path, splits: set[str]) -> list[dict]:
    lock = Path('configs/gso_shells.lock.json' if root == HOLDOUT else 'configs/gso_pilot.lock.json')
    origins = {r['id']: r for r in json.loads(lock.read_text())}
    rows = json.loads((root/'conversion.json').read_text())
    result = []
    for r in rows:
        if 'rejected' in r:
            continue
        if any(r[k] != v for k,v in origins[r['id']].items()):
            raise ValueError('source changed')
        if r['split'] in splits:
            result.append(r)
    if not result or len({r['mesh_sha256'] for r in result}) != len(result):
        raise ValueError('empty or duplicate data')
    return result


def surface(root: Path, row: dict) -> tuple[np.ndarray,np.ndarray]:
    path = root/'surfaces'/(row['id']+'.npz')
    if digest(path)!=row['surface_sha256']:
        raise ValueError('changed surface')
    with np.load(path) as mesh:
        return mesh['v'],mesh['f']


@torch.no_grad()
def observe(root: Path, row: dict, out: Path, net: torch.nn.Module) -> None:
    path = root/'24'/(row['id']+'.npy')
    if digest(path)!=row['hashes']['24']:
        raise ValueError('changed prior')
    v,f = surface(root,row)
    out.mkdir()
    with TemporaryDirectory() as folder:
        triangles = Path(folder)/'triangles.f32'
        v[f].astype('f4').tofile(triangles)
        subprocess.run([BIN/'genesis-raster',triangles,out/'depth.f32'],check=True)
    net(torch.from_numpy(np.load(path))[None,None]).numpy().tofile(out/'prior.f32')


def main() -> None:
    parser=argparse.ArgumentParser()
    parser.add_argument('out', type=Path)
    args=parser.parse_args()
    args.out.mkdir(parents=True)
    rows=sources(BASE,{'train','val'})
    if set(r['mesh_sha256'] for r in rows) & {r['mesh_sha256'] for r in sources(HOLDOUT,{'test'})}:
        raise ValueError('test overlap')
    net=load_detail(PRIOR)
    rng=np.random.default_rng(17)
    manifest=dict(format='depth-samples-v1', prior=digest(PRIOR), source=digest(BASE/'conversion.json'), samples=[])
    for row in rows:
        with TemporaryDirectory() as folder:
            out=Path(folder)/'inputs'
            observe(BASE,row,out,net)
            subprocess.run([BIN/'genesis-depth',out/'prior.f32',out/'depth.f32','features',out/'train'],check=True)
            data=np.fromfile(out/'train/features.f32','f4').reshape(-1,11)
            sampled=data[rng.choice(len(data),min(32768,len(data)),replace=False)]
        xyz=np.stack(np.unravel_index(sampled[:,0].astype(int),(N,)*3),1)/69.-1
        v,f=surface(BASE,row)
        sdf=igl.signed_distance(xyz,v,f,igl.SignedDistanceType.SIGNED_DISTANCE_TYPE_FAST_WINDING_NUMBER)[0]
        sampled[:,0]=np.clip(sdf*69,-5,5)
        if not np.isfinite(sampled).all():
            raise ValueError('invalid supervision')
        path=args.out/(row['id']+'.npy')
        np.save(path,sampled)
        manifest['samples'].append(dict(name=path.name,split=row['split'],sha256=digest(path)))
        print(row['id'],len(data),flush=True)
    atomic_bytes(args.out/'manifest.json',json.dumps(manifest,indent=2).encode())


if __name__=='__main__':
    main()
