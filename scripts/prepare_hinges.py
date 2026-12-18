"""Source-to-field conversion for the independent, evaluation-only two-link study."""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from functools import partial
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import igl
import numpy as np
import trimesh

from fetch_hinges import ROOT, LOCK, manifest, checked, path_for
from genesis_lite.gre.data import digest
from genesis_lite.gre.field import validate_field
from genesis_lite.io import atomic_bytes

DATA = Path('workspace/p2/hinges')
NAMES=('base','lid')


def frame(verts: np.ndarray) -> tuple[np.ndarray,float]:
    lo,hi=verts.min(0),verts.max(0)
    length=float((hi-lo).max())
    if not np.isfinite(length) or length<1.e-7:
        raise ValueError('invalid asset scale')
    return (lo+hi)/2,1.6/length


def sdf(geometry: trimesh.Trimesh, side: int) -> np.ndarray:
    x=np.linspace(-1,1,side)
    q=np.stack(np.meshgrid(x,x,x,indexing='ij'),-1).reshape(-1,3)
    d=igl.signed_distance(q,np.asarray(geometry.vertices),np.asarray(geometry.faces),
                          igl.SignedDistanceType.SIGNED_DISTANCE_TYPE_FAST_WINDING_NUMBER)[0]
    return validate_field(d.reshape((side,)*3))


def prepare(item: dict,out: Path) -> dict:
    name=item['id']
    src=ROOT/item['path']
    joint=json.loads((src/'web_joint.json').read_text())
    source_joint=json.loads((src/'meta.json').read_text())['joint']
    hinge=np.array(joint['hinge'])
    axis=np.array(joint['open_axis'])
    limit=joint['open_limit']
    if not (source_joint['type']=='revolute' and np.allclose(source_joint['hinge'],hinge)
            and np.allclose(source_joint['axis'],axis) and np.allclose(np.linalg.norm(axis),1)
            and np.allclose(source_joint['range_rad'],[0,limit]) and 0<limit<=np.pi):
        raise ValueError('incompatible joint definitions')
    meshes={}
    for link in NAMES:
        data=(src/f'{link}_final.obj').read_bytes()
        m=trimesh.load(io.BytesIO(data),file_type='obj',skip_materials=True,process=True)
        m.merge_vertices(merge_tex=True,merge_norm=True)
        if not np.isfinite(m.vertices).all() or not m.is_winding_consistent:
            raise ValueError('invalid visual geometry')
        if m.volume<0:
            m.invert()
        # OBJ is in URDF link coordinates. The lid origin is its joint, not the
        # center of the combined object. Apply the closed transform exactly once.
        if link=='lid':
            m.apply_translation(hinge)
        meshes[link]=m
    center,scale=frame(np.vstack([m.vertices for m in meshes.values()]))
    metadata=dict(id=name,family=item['class'],origin=center.tolist(),scale=scale,
                  meters_per_unit=item['scale_m_per_unit']/scale,
                  hinge=((hinge-center)*scale).tolist(),axis=axis.tolist(),limit=limit,parts={})
    with TemporaryDirectory(dir=out) as folder:
        dest=Path(folder)
        for link,m in meshes.items():
            m.vertices=(m.vertices-center)*scale
            np.savez(dest/(link+'.npz'),v=m.vertices,f=m.faces)
            c,k=frame(m.vertices)
            metadata['parts'][link]=dict(center=c.tolist(),scale=1/k,closed=bool(m.is_watertight),
                                          components=int(m.body_count),triangles=len(m.faces))
        samples={}
        def save(tag: str,x: np.ndarray) -> None:
            status=dict(side=len(x),negative=int((x<0).sum()),min=float(x.min()))
            try:
                validate_field(x,solid=True)
            except ValueError as exc:
                status['unusable']=str(exc)
            x.tofile(dest/(tag+'.f32'))
            samples[tag]=status
        for n in (19,24,30):
            parts={key:sdf(m,n) for key,m in meshes.items()}
            if n!=19:
                save(f'whole{n}',np.minimum.reduce(list(parts.values())))
            if n!=30:
                for link,m in meshes.items():
                    save(f'global{n}-{link}',parts[link])
                    c,k=frame(m.vertices)
                    local=trimesh.Trimesh((m.vertices-c)*k,m.faces,process=False)
                    save(f'local{n}-{link}',sdf(local,n))
        metadata.update(samples=samples,hashes={p.name:digest(p) for p in sorted(dest.iterdir())})
        atomic_bytes(dest/'record.json',json.dumps(metadata,indent=2,allow_nan=False).encode())
        dest.rename(out/name)
    return metadata


def main() -> None:
    p=argparse.ArgumentParser()
    p.add_argument('--out',type=Path,default=DATA)
    args=p.parse_args()
    source=manifest()
    for row in source['files']:
        checked(row,path_for(row).read_bytes())
    items=[json.loads(line) for line in (ROOT/'metadata.jsonl').read_text().splitlines()]
    expected={row['path'].split('/')[1] for row in source['files'] if row['path'].endswith('/base_final.obj')}
    if (len(items)!=len(expected) or {r['id'] for r in items}!=expected
            or any(r['path']!='assets/'+r['id'] for r in items)):
        raise ValueError('source list mismatch')
    args.out.mkdir(parents=True)
    with ProcessPoolExecutor(3) as pool:
        records=list(pool.map(partial(prepare,out=args.out),items))
    for row in records:
        print(row['id'],[t for t,s in row['samples'].items() if 'unusable' in s])
    payload=dict(format='hinge-probes-v1',source=digest(LOCK),credit=source['credit'],records=records)
    atomic_bytes(args.out/'manifest.json',json.dumps(payload,indent=2).encode())


if __name__=='__main__':
    main()
