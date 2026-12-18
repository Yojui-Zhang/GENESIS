"""Score closed whole and separate fields, then independently verify native joint replay."""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from functools import partial
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from igl.copyleft.cgal import intersect_other
import numpy as np
from scipy.spatial.transform import Rotation
import trimesh

from genesis_lite.gre.data import digest
from genesis_lite.gre.layers.metrics import audit, mesh_metrics, off_axis, views
from genesis_lite.io import atomic_bytes
from prepare_hinges import DATA, NAMES

BIN=Path('build/runtime/bin/genesis-assemble')
METHODS=['whole24','global19','local19','whole30','global24','local24']
POSES={'closed':0.,'half':.5,'open':1.}


def geometry(mesh: trimesh.Trimesh) -> tuple[np.ndarray,np.ndarray]:
    return np.asarray(mesh.vertices),np.asarray(mesh.faces)


def collision(a: trimesh.Trimesh, b: trimesh.Trimesh) -> int:
    return int(len(intersect_other(*geometry(a),*geometry(b),detect_only=True)[0]))


def rotate(part: trimesh.Trimesh,r: dict,angle: float) -> trimesh.Trimesh:
    v,f=geometry(part)
    p=np.asarray(r['hinge'])
    op=Rotation.from_rotvec(np.asarray(r['axis'])*angle)
    return trimesh.Trimesh(op.apply(v-p)+p,f,process=False)


def score(ref: trimesh.Trimesh,mesh: trimesh.Trimesh,images: np.ndarray|None) -> dict:
    result=mesh_metrics(ref,mesh)
    # Part normals and distances are measured against the unmodified visual mesh.
    # Open inputs have no dependable solid topology.
    del result['match']
    if images is not None:
        result.update(views(images,off_axis(mesh),float(ref.extents.max())))
    return result


def assembly(tag: str,row: dict,pred: dict,folder: Path) -> tuple[Path,dict]:
    links=[]
    meshes={}
    for key in NAMES:
        ident=tag+'-'+key
        info=row['parts'][key]
        local=tag.startswith('local')
        data=dict(id=ident,center=info['center'] if local else [0]*3,
                  scale=info['scale'] if local else 1.,sha256=pred[ident]['cells'])
        if key=='lid':
            data.update(parent=links[0]['id'],joint=dict(type='revolute',axis=row['axis'],
                        pivot=row['hinge'],limit=[0.,row['limit']]))
        links.append(data)
        obj=folder/ident/'mesh.obj'
        if digest(obj)!=pred[ident]['mesh']:
            raise ValueError('predicted mesh changed')
        link=trimesh.load(obj,process=False)
        link.vertices=link.vertices*data['scale']+data['center']
        meshes[key]=link
    dest=folder/(tag+'.json')
    metadata=dict(format='assembly-fields-v1',units='normalized',meters_per_unit=row['meters_per_unit'],links=links)
    atomic_bytes(dest,json.dumps(metadata,indent=2).encode())
    return dest,meshes


def verify_pose(manifest: Path,meshes: dict,tag: str,pose: str,row: dict,dest: Path,
                keep: bool) -> tuple[trimesh.Trimesh,dict]:
    angle=POSES[pose]*row['limit']
    control=dest/(pose+'.json')
    atomic_bytes(control,json.dumps({tag+'-lid':angle}).encode())
    cmd=[BIN,manifest,dest/pose,'--joints',control,'--max-faces','1500000']
    if not keep:
        cmd.append('--no-preview')
    proc=subprocess.run(cmd,capture_output=True,text=True)
    if proc.returncode:
        raise RuntimeError(proc.stderr)
    native=trimesh.load(dest/pose/'mesh.obj',process=False)
    lid=rotate(meshes['lid'],row,angle)
    control_mesh=trimesh.util.concatenate([meshes['base'],lid])
    drift=float(np.abs(native.vertices-control_mesh.vertices).max())
    if drift>2.e-9 or not np.array_equal(native.faces,control_mesh.faces):
        raise ValueError(f'pose replay error {drift}')
    result=json.loads((dest/pose/'report.json').read_text())
    return native,dict(angle=angle,vertex_max_error=drift,contact_pairs=collision(meshes['base'],lid),
                       replay_ms=result['ms'],replay_peak_kib=result['peak_kib'])


def evaluate(row: dict,*,data: Path,root: Path,out: Path,retry: bool) -> tuple[str,dict]:
    name=row['id']
    folder=root/name
    dest=out/name
    dest.mkdir()
    pred=json.loads((folder/'predictions.json').read_text())
    p=folder/'retry-whole30'
    if retry and 'rejected' in pred['whole30'] and p.exists():
        pred['whole30']=dict(report=json.loads((p/'report.json').read_text()),mesh=digest(p/'mesh.obj'),
                             cells=digest(p/'cells.bin'),retry=pred['whole30']['rejected'])
    truth={}
    for key in NAMES:
        path=data/name/(key+'.npz')
        if digest(path)!=row['hashes'][path.name]:
            raise ValueError('source changed')
        with np.load(path,allow_pickle=False) as src:
            truth[key]=trimesh.Trimesh(src['v'],src['f'],process=False)
    references={}
    contact={}
    for pose,ratio in POSES.items():
        lid=rotate(truth['lid'],row,ratio*row['limit'])
        references[pose]=trimesh.util.concatenate([truth['base'],lid])
        contact[pose]=collision(truth['base'],lid)
    cameras=off_axis(references['closed'])
    result=dict(family=row['family'],source_contact=contact,parts=row['parts'],
                source_audit={key:audit(mesh) for key,mesh in truth.items()},methods={})
    for tag in METHODS:
        whole=tag.startswith('whole')
        targets=[tag] if whole else [tag+'-'+key for key in NAMES]
        rows=[pred[t] for t in targets]
        rejected=[item['rejected'] for item in rows if 'rejected' in item]
        if rejected:
            result['methods'][tag]=dict(valid=False,rejected=rejected,f05=0.)
            continue
        logs=[item['report'] for item in rows]
        measured=dict(ms=sum(x['ms'] for x in logs),peak_kib=max(x['peak_kib'] for x in logs),
                      blocks=sum(x['blocks'] for x in logs),points=sum(x['side']**3 for x in logs),
                      hidden=sum(not x['interior_sampled'] for x in logs))
        if whole:
            directory='retry-whole30' if 'retry' in rows[0] else tag
            if directory!=tag:
                measured['retry']=rows[0]['retry']
            obj=folder/directory/'mesh.obj'
            if digest(obj)!=rows[0]['mesh']:
                raise ValueError('whole mesh changed')
            m=trimesh.load(obj,process=False)
            measured.update(score(references['closed'],m,cameras))
            checked=audit(m)
            measured['geometry_audit']=checked
            if any(checked.values()):
                measured.update(valid=False,f05=0.)
        else:
            spec,parts=assembly(tag,row,pred,folder)
            checks={key:audit(mesh) for key,mesh in parts.items()}
            measured['geometry_audit']=checks
            measured['poses']={}
            keep=tag=='local24'
            with TemporaryDirectory(dir=dest) as temp:
                target=dest/tag if keep else Path(temp)
                target.mkdir(exist_ok=True)
                for pose in POSES:
                    m,detail=verify_pose(spec,parts,tag,pose,row,target,keep)
                    comparison=score(references[pose],m,cameras if pose=='closed' else None)
                    if pose=='closed':
                        measured.update(comparison)
                    detail.update(comparison)
                    detail['new_contact']=bool(detail['contact_pairs'] and not contact[pose])
                    measured['poses'][pose]=detail
            if any(any(x.values()) for x in checks.values()):
                measured.update(valid=False,f05=0.)
        result['methods'][tag]=measured
    print(name,*(round(m['f05'],4) for m in result['methods'].values()),flush=True)
    atomic_bytes(dest/'metrics.json',json.dumps(result,allow_nan=False,indent=2).encode())
    return name,result


def summary(cases: dict) -> dict:
    result={}
    for method in METHODS:
        rows=[r['methods'][method] for r in cases.values()]
        usable=[r for r in rows if 'rejected' not in r]
        rec=dict(valid=sum(r['valid'] for r in rows),produced=len(usable),total=len(rows),
                 f05=float(np.mean([r['f05'] for r in rows])))
        if usable:
            for key in ['mean_pct','degrees','p95_pct','silhouette','view_depth_pct','blocks','pieces','ms','peak_kib']:
                rec[key]=float(np.mean([r[key] for r in usable]))
            if 'poses' in usable[0]:
                rec['poses']={}
                for pose in POSES:
                    e=[r['poses'][pose] for r in usable]
                    rec['poses'][pose]=dict(contacts=sum(v['contact_pairs']>0 for v in e),
                                 new_contacts=sum(v['new_contact'] for v in e),
                                 max_error=max(v['vertex_max_error'] for v in e),
                                 mean_pct=float(np.mean([v['mean_pct'] for v in e])),
                                 f05=float(np.mean([v['f05'] for v in e])))
        result[method]=rec
    return result


def main() -> None:
    p=argparse.ArgumentParser()
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--data',type=Path,default=DATA)
    p.add_argument('--include-retry',action='store_true')
    p.add_argument('--workers',type=int,choices=range(1,5),default=2)
    a=p.parse_args()
    data=json.loads((a.data/'manifest.json').read_text())
    predictions=json.loads((a.root/'predictions.json').read_text())
    if predictions['data']!=digest(a.data/'manifest.json'):
        raise ValueError('source mismatch')
    for ident,pred in predictions['predictions'].items():
        if json.loads((a.root/ident/'predictions.json').read_text())!=pred:
            raise ValueError('prediction changed')
    a.out.mkdir(parents=True)
    run=partial(evaluate,data=a.data,root=a.root,out=a.out,retry=a.include_retry)
    with ProcessPoolExecutor(a.workers) as pool:
        cases=dict(pool.map(run,data['records']))
    report=dict(source=predictions['data'],predictions=digest(a.root/'predictions.json'),assembly=digest(BIN),
                include_retry=a.include_retry,cases=cases,summary=summary(cases),credit=data['credit'])
    atomic_bytes(a.out/'results.json',json.dumps(report,indent=2,allow_nan=False).encode())
    print(json.dumps(report['summary'],indent=2))


if __name__=='__main__':
    main()
