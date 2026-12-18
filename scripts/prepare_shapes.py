"""Paired analytic controls for coarse quantization. Never used as targets for free text."""
from __future__ import annotations
import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from skimage.measure import marching_cubes
import trimesh

from genesis_lite.gre.data import ShapeRecord, digest, records_at, synthetic_level_set, synthetic_shape
from genesis_lite.gre.layers.grid import RES
from genesis_lite.io import atomic_bytes
from prepare_layers import sample_field

FORMAT = 'quantized-shape-probe-v1'


def reference(row: ShapeRecord, root: Path, dest: Path) -> dict:
    if row.source!='GENESIS synthetic' or row.license!='project-generated' or row.split not in ('val','test'):
        raise ValueError('Only existing synthetic evaluation items are eligible')
    seed = int(row.revision.removeprefix('seed:'))
    raw = root/row.field
    quantized = synthetic_shape(row.family, RES, seed)
    if digest(raw)!=row.sha256 or not np.array_equal(np.load(raw,allow_pickle=False),quantized):
        raise ValueError('original generator or coarse labels changed')
    # Odd side with 6 sub-intervals per step of the original grid.
    continuous = synthetic_level_set(row.family,139,seed)
    v,f,*_ = marching_cubes(continuous,level=0,spacing=(1/69,)*3,allow_degenerate=False)
    mesh = trimesh.Trimesh(np.asarray(v,dtype=float)-1.,f,process=True)
    if mesh.volume<0:
        mesh.invert()
    if not mesh.is_volume:
        raise ValueError('invalid paired surface')
    metric = sample_field(np.asarray(mesh.vertices),np.asarray(mesh.faces),RES)
    with TemporaryDirectory(dir=dest) as d:
        tmp = Path(d)
        np.savez(tmp/'mesh.npz',v=np.asarray(mesh.vertices),f=np.asarray(mesh.faces))
        np.save(tmp/'coarse.npy', quantized)
        np.save(tmp/'metric.npy',metric)
        result = dict(source=row.model_dump(), longest=float(mesh.extents.max()),
                      hashes={p.name:digest(p) for p in sorted(tmp.iterdir())})
        tmp.rename(dest/row.id)
    return result


def main() -> None:
    p=argparse.ArgumentParser()
    p.add_argument('out',type=Path)
    p.add_argument('--root',type=Path,default=Path('workspace/production-wtjButX4/train/geometry'))
    a=p.parse_args()
    a.out.mkdir(parents=True)
    # Training of the restorer uses only the 143 real training objects.
    rows=[r for r in records_at(a.root) if r.split in ('val','test')]
    with ProcessPoolExecutor(3) as pool:
        records=list(pool.map(partial(reference,root=a.root,dest=a.out),rows))
    data=dict(format=FORMAT,source=digest(a.root/'manifest.jsonl'),records=records)
    atomic_bytes(a.out/'manifest.json',json.dumps(data,indent=2).encode())
    print('matched original fields',len(records))


if __name__=='__main__':
    main()
