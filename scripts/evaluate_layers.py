"""Paired mesh, ray and camera measurements; no reference on the prediction path."""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory

import numpy as np
import trimesh

from genesis_lite.gre.data import digest, ShapeRecord
from genesis_lite.gre.field import signed_distance
from genesis_lite.gre.layers.metrics import Intersections, audit, layers, mesh_metrics, off_axis, views
from genesis_lite.gre.layers.samples import Scan, scans
from genesis_lite.io import atomic_bytes
import layer_observations

BIN=Path("build/runtime/bin")
CROSS=BIN/'genesis-crossings'
CELLS=BIN/'genesis-cells'
ORIGINAL=Path('workspace/p0/deploy')


def scan_mesh(mesh: trimesh.Trimesh,folder: Path,tag: str) -> tuple[Path,Intersections|None]:
    path=folder/(tag+'.f32')
    np.asarray(mesh.triangles,dtype='f4').tofile(path)
    result=subprocess.run([CROSS,'scan',path,folder/tag,'--side','139'],capture_output=True,text=True)
    if result.returncode:
        if 'odd ray parity' not in result.stderr:
            raise RuntimeError(result.stderr)
        return path,None
    return path,Intersections.read(folder/tag/'crossings.bin')


def infer(key: str, coarse: Path, triangles: Path, out: Path, args: argparse.Namespace) -> tuple[list, str]:
    mode,*flags=key.split('-')
    if mode.startswith('rays'):
        return [CROSS,'encode',triangles,out,'--side',mode[4:]],'teacher'
    if mode=='depth':
        return layer_observations.command(key,coarse.parent,out,args.depth_model)
    if not re.fullmatch(r'(?:legacy|linear|(?:control|cell|ref|dual|wide|reflect|feedback)[0-9]+|no_extrema|compact)',mode):
        raise ValueError(key)
    model={'legacy':ORIGINAL,'linear':'linear'}.get(mode,args.study/mode)
    cmd=[CELLS,coarse,model,out,'--no-field','--allow-topology']
    for option in flags:
        if option in ('8','48'):
            cmd+=['--symmetry',option]
        elif re.fullmatch('i[0-9]+',option):
            cmd+=['--iterations',option[1:]]
        elif re.fullmatch('f[0-9]+',option):
            cmd+=['--metric-steps',option[1:]]
        elif option=='gate':
            cmd.append('--gate')
        elif option=='guard':
            cmd.append('--fit-preserve')
        elif re.fullmatch('r[0-9]+',option):
            if args.condition=='measured':
                raise ValueError('restoration is not for measured inputs')
            cmd+=['--restore',args.study/('restore'+option[1:])]
        elif option=='70':
            cmd+=['--stride','2']
        else:
            raise ValueError(option)
    return cmd,{'measured':'coarse_only','quantized':'coarse_edt','synthetic':'synthetic_edt'}[args.condition]


def synthetic_controls(root: Path, split: str) -> list[Scan]:
    meta=json.loads((root/'manifest.json').read_text())
    if meta['format']!='quantized-shape-probe-v1':
        raise ValueError('unexpected control manifest')
    samples=[]
    for record in meta['records']:
        row=ShapeRecord.model_validate(record['source'])
        folder=(root/row.id).resolve()
        if row.source!='GENESIS synthetic' or folder.parent!=root.resolve():
            raise ValueError('unexpected synthetic item')
        if row.split==split:
            samples.append(Scan(folder,record))
    if not samples or len({s.name for s in samples})!=len(samples):
        raise ValueError('empty control split or duplicate item')
    return samples


def evaluate(job: tuple[Scan,argparse.Namespace]) -> tuple[str,dict]:
    sample,args=job
    folder=args.out/sample.name
    folder.mkdir()
    base=sample.coarse()
    if args.condition=='quantized':
        base=signed_distance(base<0)
    base.tofile(folder/'coarse.f32')
    ref=trimesh.Trimesh(*sample.surface(),process=False)
    cameras=off_axis(ref)
    result=dict(family=sample.family,source=sample.record['source']['sha256'],coarse_sha256=digest(folder/'coarse.f32'),
                reference=dict(pieces=int(ref.body_count),euler=int(ref.euler_number)),
                methods={})
    if args.audit:
        result['reference'].update(audit(ref))
    with TemporaryDirectory(dir=folder) as tmp:
        work=Path(tmp)
        triangles,rays=scan_mesh(ref,work,'ref')
        result['reference']['rays_valid']=rays is not None
        result['observations']=layer_observations.prepare(args.methods,args.study,folder,triangles,work)
        for key in args.methods:
            with TemporaryDirectory(dir=work) as run:
                temp=Path(run)
                dest=temp/'output'
                cmd,source=infer(key,folder/'coarse.f32',triangles,dest,args)
                if key not in args.keep:
                    cmd.append('--no-preview')
                proc=subprocess.run(cmd,text=True,capture_output=True)
                if proc.returncode:
                    reason=proc.stderr.strip()
                    if proc.returncode==2:
                        diagnostic=json.loads((dest/'report.json').read_text())
                        reason=diagnostic.get('rejected') or diagnostic['mesh_rejected']
                    if not any(word in reason for word in
                               ('triangle','orientation','edge','ray parity','surface','face budget','loop','endpoint','empty mesh')):
                        raise RuntimeError(f"unexpected error {sample.name} {key}: {reason}")
                    result['methods'][key]=dict(input=source,rejected=reason,valid=False,match=False,f025=0.,f05=0.,f1=0.)
                    continue
                log=json.loads((dest/'report.json').read_text())
                if 'fallback' in log:
                    raise RuntimeError('Never score a silent fallback')
                mesh=trimesh.load(dest/'mesh.obj',process=False)
                score=dict(input=source,report=log,obj_sha256=digest(dest/'mesh.obj'))
                score.update(mesh_metrics(ref,mesh,check_geometry=args.audit))
                score.update(views(cameras,off_axis(mesh),float(ref.extents.max())))
                _,est=scan_mesh(mesh,temp,'pred')
                if est is not None and rays is not None:
                    score.update(layers(rays,est))
                score['ray_valid']=est is not None and rays is not None
                result['methods'][key]=score
                if key in args.keep:
                    if not score['valid']:
                        atomic_bytes(dest/'REJECTED.json',json.dumps(
                            {k:score.get(k) for k in ('valid','nonmanifold_vertices','intersection_pairs')}).encode())
                    dest.rename(folder/key)
        atomic_bytes(folder/'metrics.json',json.dumps(result,indent=2,allow_nan=False).encode())
    print(sample.name,*(round(score['f05'],3) for score in result['methods'].values()),flush=True)
    return sample.name,result


def aggregate(cases: dict, methods: list[str]) -> dict:
    means={}
    for key in methods:
        rows=[case['methods'][key] for case in cases.values()]
        summary={}
        for name in ('valid','match','f025','f05','f1','mean_pct','degrees','p95_pct','silhouette',
                     'view_depth_pct','multi_f','thin','gap','sub_thin','sub_gap','ray_valid'):
            valid=[row[name] for row in rows if name in row]
            if valid:
                summary[name]=float(np.mean(valid))
                if len(valid)!=len(rows):
                    summary[name+'_count']=len(valid)
        summary['rejected']=sum('rejected' in r for r in rows)
        summary['intersecting']=sum(r.get('intersection_pairs',0)>0 for r in rows)
        for metric in ('thin','gap','sub_thin','sub_gap'):
            total=sum(r.get(metric+'_n',0) for r in rows)
            if total:
                summary[metric+'_micro']=sum(r.get(metric+'_hits',0) for r in rows)/total
                summary[metric+'_samples']=total
        for k in ['ms','predict_ms','extract_ms','peak_kib','blocks']:
            values=[r['report'][k] for r in rows if k in r.get('report',{})]
            if values:
                summary['median_'+k]=float(np.median(values))
        means[key]=summary
    return means


def main() -> None:
    p=argparse.ArgumentParser()
    p.add_argument('out',type=Path)
    p.add_argument('methods',nargs='+')
    p.add_argument('--root',type=Path,default=Path('workspace/p2/data'))
    p.add_argument('--condition',choices=['measured','quantized','synthetic'],default='measured')
    p.add_argument('--study',type=Path,default=Path('workspace/p2/study'))
    p.add_argument('--depth-model',type=Path,default=Path('workspace/p1/s17'))
    p.add_argument('--keep',nargs='*',default=[])
    p.add_argument('--split',choices=('val','test'),default='val')
    p.add_argument('--workers',type=int,default=3,choices=range(1,9))
    p.add_argument('--audit',action='store_true',help='Run independent vertex and self-intersection checks')
    args=p.parse_args()
    if (not set(args.keep).issubset(args.methods) or len(set(args.methods))!=len(args.methods) or
            any(not re.fullmatch('[a-z0-9_-]+',m) for m in args.methods)):
        p.error('invalid method name or keep set')
    args.out.mkdir(parents=True)
    samples=(synthetic_controls if args.condition=='synthetic' else scans)(args.root,args.split)
    with ProcessPoolExecutor(args.workers) as pool:
        cases=dict(pool.map(evaluate,[(r,args) for r in samples]))
    means=aggregate(cases,args.methods)
    report=dict(split=args.split,condition=args.condition,data=digest(args.root/'manifest.json'),cases=cases,summary=means,audit=args.audit,
                runtime={p.name:digest(p) for p in (CROSS,CELLS)})
    atomic_bytes(args.out/'results.json',json.dumps(report,indent=2,allow_nan=False).encode())
    for key,s in means.items():
        print(key,' '.join(f'{k}={v:.5g}' for k,v in s.items()),flush=True)


if __name__=='__main__':
    main()
