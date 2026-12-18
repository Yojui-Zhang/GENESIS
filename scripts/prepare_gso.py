"""Derive aligned training SDFs. Retain the original surfaces as the evaluation reference."""
from concurrent.futures import ProcessPoolExecutor
import io
import json
from pathlib import Path
import zipfile

import igl
import numpy as np
import trimesh
from genesis_lite.gre.data import digest, ShapeRecord, write_records, records_at
from genesis_lite.gre.field import validate_field, save_field

ROOT = Path("workspace/p0/gso")


def read_scan(row: dict, root: Path) -> tuple[np.ndarray, np.ndarray, np.ndarray, float] | None:
    name = row["id"]
    archive = root/(name+".zip")
    if digest(archive) != row["sha256"]:
        raise ValueError("archive hash mismatch")
    with zipfile.ZipFile(archive) as z:
        mesh = trimesh.load(io.BytesIO(z.read("meshes/model.obj")),file_type="obj",
                            skip_materials=True,process=True)
    mesh.merge_vertices(merge_tex=True,merge_norm=True)
    if not mesh.is_watertight or not mesh.is_winding_consistent:
        return None
    if mesh.volume < 0:
        mesh.invert()
    center = mesh.bounds.mean(0)
    scale = 1.6/mesh.extents.max()
    vertices = np.asarray((mesh.vertices-center)*scale)
    faces = np.asarray(mesh.faces)
    return vertices, faces, center, float(scale)


def convert(row, root: Path = ROOT):
    name = row["id"]
    scan = read_scan(row, root)
    if scan is None:
        return dict(id=name, rejected="open or inconsistent scan")
    vertices,faces,center,scale=scan
    surface=root/'surfaces'/(name+'.npz')
    np.savez(surface,v=vertices,f=faces)
    # Exact Euclidean distance to triangles, fast generalized winding number for sign.
    # Only the narrow band requires full accuracy at the training resolution.
    axis=np.linspace(-1,1,70)
    xyz=np.stack(np.meshgrid(axis,axis,axis,indexing='ij'),-1)
    d=igl.signed_distance(xyz.reshape(-1,3),vertices,faces,
        igl.SignedDistanceType.SIGNED_DISTANCE_TYPE_FAST_WINDING_NUMBER)[0]
    fine=validate_field(d.reshape((70,)*3),solid=True)
    paths={}
    for grid in (fine[::3,::3,::3],fine):
        grid=validate_field(grid,solid=True)
        path=root/str(len(grid))/(name+'.npy')
        save_field(path,grid)
        paths[str(len(grid))]=digest(path)
    return dict(**row,faces=len(faces),scale=float(scale),center=center.tolist(),
                hashes=paths,surface_sha256=digest(surface))


def main():
    import argparse
    from functools import partial
    parser = argparse.ArgumentParser()
    parser.add_argument('--shells', action='store_true')
    shells = parser.parse_args().shells
    root = Path('workspace/p1/gso') if shells else ROOT
    lock = Path('configs/gso_shells.lock.json' if shells else 'configs/gso_pilot.lock.json')
    rows=json.loads((root/'sources.json').read_text())
    if rows != json.loads(lock.read_text()):
        raise ValueError("source manifest mismatch")
    for sub in ('surfaces','24','70'):
        (root/sub).mkdir(exist_ok=True)
    with ProcessPoolExecutor(3) as pool:
        result=[]
        for r in pool.map(partial(convert,root=root),rows):
            print(r['id'],r.get('rejected',r.get('faces')),flush=True)
            result.append(r)
    (root/'conversion.json').write_text(json.dumps(result,indent=2))
    for n in ('24','70'):
        manifest=[ShapeRecord(id=r['id'],prompt=r['id'].replace('_',' '),family=r['family'],
                  field=r['id']+'.npy',split=r['split'],source=r['url'],license=r['license'],
                  revision=r['revision'] or r['sha256'],sha256=r['hashes'][n])
                  for r in result if 'rejected' not in r]
        write_records(root/n,manifest)
        records_at(root/n)


if __name__=='__main__':
    main()
