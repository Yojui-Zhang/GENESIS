from __future__ import annotations
import hashlib, json
from pathlib import Path
from typing import Iterator
import numpy as np
from torch.utils.data import Dataset
from ..schema import Strict
from ..io import atomic_bytes
from .field import load_field, save_field, signed_distance, validate_field
from pydantic import Field

class ShapeRecord(Strict):
    id: str = Field(min_length=1, pattern=r'^[A-Za-z0-9_.-]+$')
    prompt: str = Field(min_length=1, max_length=4096)
    field: str = Field(pattern=r'^[A-Za-z0-9_.-]+\.npy$')
    sha256: str = Field(pattern=r'^[a-f0-9]{64}$')
    split: str
    source: str = Field(min_length=1)
    license: str = Field(min_length=1)
    revision: str = Field(min_length=1)
    family: str = Field(min_length=1)


def digest(path: Path) -> str:
    with path.open('rb') as f:
        h = hashlib.sha256()
        for chunk in iter(lambda: f.read(1024*1024), b''): h.update(chunk)
    return h.hexdigest()


def write_records(root: Path, records: list[ShapeRecord]) -> None:
    if len({r.id for r in records}) != len(records): raise ValueError('duplicate asset ID')
    if any(r.split not in ('train', 'val', 'test') for r in records): raise ValueError('invalid split')
    atomic_bytes(root/'manifest.jsonl', ('\n'.join(r.model_dump_json() for r in records)+'\n').encode())


def records_at(root: Path) -> list[ShapeRecord]:
    rows = [ShapeRecord.model_validate_json(line) for line in (root/'manifest.jsonl').read_text().splitlines() if line.strip()]
    if len({r.id for r in rows}) != len(rows) or any(r.split not in ('train','val','test') for r in rows): raise ValueError('invalid manifest')
    seen: dict[str,str] = {}
    for r in rows:
        if r.sha256 in seen and seen[r.sha256] != r.split: raise ValueError('duplicate geometry across splits')
        seen[r.sha256] = r.split
    return rows

class ShapeDataset(Dataset):
    def __init__(self, root: Path, split: str, resolution: int, max_voxels: int = 128**3) -> None:
        self.root, self.resolution, self.max_voxels = root.resolve(), resolution, max_voxels
        self.rows = [r for r in records_at(root) if r.split == split]
        if not self.rows: raise ValueError('empty split: '+split)
        for r in self.rows:
            path = (self.root/r.field).resolve()
            if path.parent != self.root or digest(path) != r.sha256: raise ValueError('invalid asset path or digest')
    def __len__(self) -> int: return len(self.rows)
    def __getitem__(self, i: int) -> tuple[str, np.ndarray]:
        r = self.rows[i]; a = validate_field(load_field(self.root/r.field, self.max_voxels), solid=True)
        if a.shape != (self.resolution,)*3: raise ValueError('field resolution mismatch')
        return r.prompt, a


def synthetic_level_set(family: str, resolution: int, seed: int) -> np.ndarray:
    """Continuous construction sampled before occupancy quantization, not a metric SDF."""
    rng = np.random.default_rng(seed)
    q = np.linspace(-1, 1, resolution, dtype=np.float32)
    x,y,z = np.meshgrid(q,q,q,indexing='ij')
    def ell(cx: float, cy: float, cz: float, sx: float, sy: float, sz: float) -> np.ndarray:
        return (np.sqrt(((x-cx)/sx)**2+((y-cy)/sy)**2+((z-cz)/sz)**2)-1)*min(sx,sy,sz)
    a,b,c = rng.uniform(.85,1.12,3)
    if family=='ellipsoid': field=ell(0,0,0,.50*a,.44*b,.66*c)
    elif family=='torus': field=np.sqrt((np.sqrt(x*x+y*y)-.48*a)**2+z*z)-.17*b
    elif family=='vase':
        radius=(.36+.13*np.cos((z+.30)*5))*a
        outer=np.maximum(np.sqrt(x*x+y*y)-radius,np.abs(z)-.66)
        inner=np.maximum(np.sqrt(x*x+y*y)-(radius-.15),-.50-z)
        field=np.maximum(outer,-inner)
    elif family=='creature':
        field=np.minimum(ell(-.10,0,.04,.46*a,.28*b,.30*c),ell(.43,0,.30,.23*a,.21*b,.22*c))
        for cx in (-.34,.19):
            for cy in (-.22,.22): field=np.minimum(field,ell(cx,cy,-.35,.13,.13,.36))
        field=np.minimum(field,ell(-.60,0,.20,.25,.09,.10))
    elif family=='double_lobe': field=np.minimum(ell(-.32,0,0,.40*a,.40*b,.48*c),ell(.32,0,0,.40*a,.40*b,.48*c))
    else: raise ValueError('unknown procedural family')
    return field


def synthetic_shape(family: str, resolution: int, seed: int) -> np.ndarray:
    return signed_distance(synthetic_level_set(family, resolution, seed) < 0)

PROMPTS = {'ellipsoid':'smooth tall ellipsoid', 'torus':'round ring with a central hole', 'vase':'hollow vase with curved body and open top', 'creature':'four legged creature with head and tail', 'double_lobe':'two joined rounded lobes'}


def demo_data(root: Path, count: int, resolution: int, seed: int) -> None:
    if count < 25 or not 16 <= resolution <= 128 or resolution % 4: raise ValueError('need >=25 assets, resolution >=16 and divisible by four')
    if (root/'manifest.jsonl').exists(): raise FileExistsError('dataset already exists; use a new path')
    rows=[]; seen=set()
    for i in range(count):
        family=list(PROMPTS)[i%len(PROMPTS)]; ident=f'shape_{i:05d}'; p=root/(ident+'.npy')
        for attempt in range(1000):
            actual_seed=seed+i+attempt*count
            field=synthetic_shape(family,resolution,actual_seed)
            key=hashlib.sha256(field.tobytes()).hexdigest()
            if key not in seen: break
        else: raise ValueError('insufficient unique synthetic fields at this resolution')
        seen.add(key); save_field(p,field)
        # Split by blocks instead of category to keep every family represented.
        split='test' if (i//5)%5==4 else 'val' if (i//5)%5==3 else 'train'
        rows.append(ShapeRecord(id=ident,prompt=PROMPTS[family],field=p.name,sha256=digest(p),split=split,source='GENESIS synthetic',license='project-generated',revision=f'seed:{actual_seed}',family=family))
    if {r.split for r in rows}!={'train','val','test'}: raise ValueError('count must cover 25 or more assets for all splits')
    write_records(root,rows)
