"""Convert pinned teacher outputs to z-up metric fields. No binary occupancy pass."""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from functools import partial
import io
import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory

import igl
import numpy as np
import trimesh

from fetch_household import CONFIG, LOCK, ROOT, sources
from genesis_lite.gre.data import digest
from genesis_lite.io import atomic_bytes
from genesis_lite.gre.layers.grid import active_cells

SIDE=32
DEFAULT=Path('workspace/p2/form_data')


def load_glb(path: Path) -> trimesh.Trimesh:
    raw=path.read_bytes()
    if len(raw)<24 or len(raw)>24*1024**2:
        raise ValueError('invalid GLB size')
    magic,version,total,first,kind=struct.unpack_from('<4sIII4s',raw)
    if magic!=b'glTF' or version!=2 or total!=len(raw) or kind!=b'JSON' or first>len(raw)-20:
        raise ValueError('invalid glTF header')
    header=json.loads(raw[20:20+first].decode('utf-8'))
    if any('uri' in item for key in ('buffers','images') for item in header.get(key,[])):
        raise ValueError('external assets are not resolved')
    mesh=trimesh.load(io.BytesIO(raw),file_type='glb',force='mesh',process=True,skip_materials=True)
    mesh.merge_vertices(merge_tex=True,merge_norm=True)
    if len(mesh.faces)>500000 or not np.isfinite(mesh.vertices).all():
        raise ValueError('invalid mesh')
    return mesh


def convert(row: dict,dest: Path) -> dict:
    folder=dest/row['id']
    path=ROOT/row['path']
    if digest(path)!=row['sha256']:
        raise ValueError('changed teacher output')
    if folder.exists():
        record=json.loads((folder/'record.json').read_text())
        if record['source']!=row or any(digest(folder/k)!=sha for k,sha in record['hashes'].items()):
            raise ValueError('incorrect cache')
        return record
    mesh=load_glb(path)
    record=dict(source=row,faces=len(mesh.faces),pieces=int(mesh.body_count),euler=int(mesh.euler_number))
    with TemporaryDirectory(dir=dest) as tmp:
        work=Path(tmp)
        if not mesh.is_watertight or not mesh.is_winding_consistent or not abs(mesh.volume)>0:
            record['rejected']='open or inconsistent teacher'
        else:
            if mesh.volume<0:
                mesh.invert()
            center=mesh.bounds.mean(0)
            scale=1.6/mesh.extents.max()
            v=np.asarray((mesh.vertices-center)*scale)[:,[0,2,1]].copy()
            v[:,1]*=-1
            f=np.asarray(mesh.faces)
            q=np.linspace(-1,1,SIDE)
            positions=np.stack(np.meshgrid(q,q,q,indexing='ij'),-1).reshape(-1,3)
            dist=igl.signed_distance(positions,v,f,igl.SignedDistanceType.SIGNED_DISTANCE_TYPE_FAST_WINDING_NUMBER)[0]
            field=dist.reshape((SIDE,)*3).astype('f4')
            record.update(center=center.tolist(),scale=float(scale),negative=int((field<0).sum()))
            try:
                record['active']=len(active_cells(field,SIDE,allow_hidden=True))
            except ValueError as exc:
                record['rejected']='invalid field '+str(exc)
            else:
                np.save(work/'field.npy',field)
                np.savez(work/'mesh.npz',v=v,f=f)
        record['hashes']={p.name:digest(p) for p in sorted(work.iterdir())}
        atomic_bytes(work/'record.json',json.dumps(record,allow_nan=False,indent=2).encode())
        work.rename(folder)
    return record


def main() -> None:
    p=argparse.ArgumentParser()
    p.add_argument('--dest',type=Path,default=DEFAULT)
    p.add_argument('--workers',type=int,default=3,choices=range(1,7))
    a=p.parse_args()
    cfg=json.loads(CONFIG.read_text())
    lock=json.loads(LOCK.read_text())
    if lock['config']!=digest(CONFIG) or json.loads((ROOT/'sources.json').read_text())!=lock:
        raise ValueError('changed lock')
    rows=lock['records']
    if sources(cfg)!=[{k:v for k,v in r.items() if k!='sha256'} for r in rows]:
        raise ValueError('record mismatch')
    a.dest.mkdir(exist_ok=True,parents=True)
    with ProcessPoolExecutor(a.workers) as pool:
        records=list(pool.map(partial(convert,dest=a.dest),rows))
    valid=[r for r in records if 'rejected' not in r]
    if len({r['hashes']['field.npy'] for r in valid})!=len(valid):
        raise ValueError('duplicate normalized field')
    payload=dict(format='household-tsdf-v1',source=digest(LOCK),side=SIDE,axis='x,-z,y',
                 credit=cfg['credit'],records=records)
    atomic_bytes(a.dest/'manifest.json',json.dumps(payload,allow_nan=False,indent=2).encode())
    for split in ['train','val','test','unseen']:
        part=[r for r in records if r['source']['split']==split]
        print(split,len(part),'rejected',sum('rejected' in r for r in part),
              'all positive',sum(r.get('negative')==0 for r in part))


if __name__=='__main__':
    main()
