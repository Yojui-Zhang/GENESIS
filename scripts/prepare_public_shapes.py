"""Prepare a small family-disjoint CC0 smoke dataset from pinned Khronos GLBs."""
import json
import subprocess
from pathlib import Path

import numpy as np
import trimesh
from genesis_lite.gre.data import ShapeRecord, ShapeDataset, digest, write_records
from genesis_lite.gre.field import signed_distance, save_field

REV = '6927e3f720516e33929f0361d564a2c075f4b3d2'
RAW = Path('workspace/public')
OUT = RAW / 'fields24'
ASSETS = {
    'Avocado': ('train', 'half an avocado with a pit'),
    'BoomBox': ('train', 'portable stereo with two speakers'),
    'Corset': ('train', 'a fitted corset'),
    'Lantern': ('train', 'a lantern with a curved handle'),
    'WaterBottle': ('train', 'a water bottle with a cap'),
    'BarramundiFish': ('val', 'a barramundi fish'),
    'ToyCar': ('test', 'a toy car with four wheels'),
}


def obtain(path: Path, url: str):
    if not path.exists():
        tmp = path.with_suffix(path.suffix + '.partial')
        subprocess.run(['curl','-fsSL','--retry','3',url,'-o',str(tmp)],check=True)
        tmp.replace(path)


def prepare():
    OUT.mkdir(exist_ok=True, parents=True)
    rows, sources = [], []
    for name, (split, prompt) in ASSETS.items():
        url = f'https://raw.githubusercontent.com/KhronosGroup/glTF-Sample-Assets/{REV}/Models/{name}'
        card = RAW / (name+'.md')
        glb = RAW / (name+'.glb')
        obtain(card, url+'/README.md')
        licenses = [s for s in card.read_text().splitlines() if '&copy;' in s]
        if not licenses or any('publicdomain/zero/1.0' not in s for s in licenses):
            raise ValueError(name)
        source = url+'/glTF-Binary/'+glb.name
        obtain(glb, source)
        mesh = trimesh.load(glb, force='mesh', process=False)
        mesh.apply_translation(-mesh.bounds.mean(axis=0))
        mesh.apply_scale(18 / mesh.extents.max())
        # glTF Y-up to Z-up, then voxelize and fill enclosed cavities.
        mesh.apply_transform(trimesh.transformations.rotation_matrix(np.pi/2,[1,0,0]))
        points = np.rint(mesh.voxelized(pitch=1.).fill().points).astype(int)+12
        if points.min() < 1 or points.max() > 22:
            raise ValueError('surface touches boundary')
        mask = np.zeros((24,)*3, dtype=bool)
        mask[tuple(points.T)] = True
        path = OUT / (name+'.npy')
        save_field(path, signed_distance(mask))
        rows.append(ShapeRecord(id=name,prompt=prompt,field=path.name,sha256=digest(path),
                    split=split,source=source,license='CC0-1.0',revision=REV,family=name))
        sources.append(dict(name=name,url=source,sha256=digest(glb),card_sha256=digest(card),
                            occupied=int(mask.sum())))
    write_records(OUT, rows)
    (OUT/'sources.json').write_text(json.dumps(sources,indent=2))
    for split in ('train','val','test'):
        print(split, len(list(ShapeDataset(OUT,split,24))))


if __name__ == '__main__':
    prepare()
