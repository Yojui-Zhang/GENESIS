from __future__ import annotations
from pathlib import Path
import numpy as np
from pydantic import Field
from ..schema import Strict
from ..world.mesh import load_obj
from .data import ShapeRecord, digest, records_at, write_records
from .field import save_field, signed_distance, validate_field

class Source(Strict):
    id: str = Field(pattern=r'^[A-Za-z0-9_.-]+$')
    prompt: str = Field(min_length=1,max_length=4096)
    source: str = Field(min_length=1)
    license: str = Field(min_length=1)
    revision: str = Field(min_length=1)
    family: str = Field(min_length=1)
    split: str


def import_obj(path: Path, root: Path, meta: Source, resolution: int, max_faces: int=500_000) -> ShapeRecord:
    import trimesh
    if resolution<16 or resolution%4 or resolution>128 or path.stat().st_size>128*1024**2: raise ValueError('mesh import exceeds supported resource budget')
    if meta.split not in ('train','val','test'): raise ValueError('invalid split')
    rows=records_at(root) if (root/'manifest.jsonl').exists() else []
    if any(r.id==meta.id for r in rows): raise ValueError('asset ID already exists')
    mesh=load_obj(path)
    if len(mesh.faces)>max_faces: raise ValueError('mesh face budget exceeded')
    tm=trimesh.Trimesh(vertices=mesh.vertices,faces=mesh.faces,process=True)
    if not tm.is_watertight: raise ValueError('closed watertight mesh required for signed volume; repair or choose another representation')
    center=tm.bounds.mean(0); scale=float(tm.extents.max())/1.5
    if scale<=0: raise ValueError('invalid geometry scale')
    tm.apply_translation(-center);tm.apply_scale(1/scale)
    pitch=2/(resolution-1); vox=tm.voxelized(pitch).fill(); idx=np.rint((vox.points+1)/pitch).astype(int)
    if np.any(idx<0) or np.any(idx>=resolution): raise ValueError('normalized mesh outside domain')
    inside=np.zeros((resolution,)*3,bool);inside[tuple(idx.T)]=True
    field=validate_field(signed_distance(inside),solid=True)
    dst=root/(meta.id+'.npy')
    if dst.exists(): raise FileExistsError(dst)
    save_field(dst,field); h=digest(dst)
    try:
        if any(r.sha256==h and r.split!=meta.split for r in rows): raise ValueError('duplicate geometry across splits')
        record=ShapeRecord(**meta.model_dump(),field=dst.name,sha256=h)
        write_records(root,[*rows,record]); return record
    except BaseException:
        dst.unlink(missing_ok=True); raise
