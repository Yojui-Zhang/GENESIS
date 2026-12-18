"""Reproduce the evaluation and output-distillation subset without executing remote code."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import json
from pathlib import Path
import re
import subprocess

from genesis_lite.gre.data import digest
from genesis_lite.io import atomic_bytes

ROOT=Path('workspace/p2/forms')
CONFIG=Path('configs/household.json')
LOCK=Path('configs/household.lock.json')
REPO='leejason2025/njc-household'


def acquire(path: Path,url: str,limit: int,expected: str|None=None) -> str:
    if not path.resolve().is_relative_to(ROOT.resolve()) or path.is_symlink():
        raise ValueError('path escapes cache')
    if path.exists():
        if path.stat().st_size>limit:
            raise ValueError('cached size exceeds limit')
        sha=digest(path)
        if expected and sha!=expected:
            raise ValueError('cached digest mismatch')
        return sha
    result=subprocess.run(['curl','-fsSL','--proto','=https','--retry','4','--connect-timeout','15',
                           '--retry-max-time','120','--max-time','120','--max-filesize',str(limit),url],
                          capture_output=True)
    if result.returncode:
        raise ValueError(f'failed to fetch {path.name}, curl status {result.returncode}')
    payload=result.stdout
    if path.suffix=='.glb' and (payload[:4]!=b'glTF' or len(payload)!=int.from_bytes(payload[8:12],'little')):
        raise ValueError('bad GLB transport')
    sha=hashlib.sha256(payload).hexdigest()
    if expected and sha!=expected:
        raise ValueError('downloaded digest mismatch')
    atomic_bytes(path,payload)
    return sha


def sources(cfg: dict) -> list[dict]:
    data=[json.loads(x) for x in (ROOT/'metadata.jsonl').read_text().splitlines()]
    result=[]
    for group in cfg['classes']+cfg['unseen']:
        rows=[r for r in data if r['object']==group and r['geometry']['watertight'] and not r['extra_items']]
        # No best-of selection using a reference score.
        rows.sort(key=lambda r: hashlib.sha256(('G2-probe-20261216/'+r['id']).encode()).digest())
        for i,r in enumerate(rows):
            name=r['id']
            file=f'assets/{name}/mesh_normalized.glb'
            if (not re.fullmatch('njc-household-[0-9]{5}',name) or r['files']['mesh_normalized']!=file
                    or r['license']!='CC-BY-4.0' or not r['provenance']['mesh_model'].startswith('microsoft/TRELLIS-image-large')):
                raise ValueError('invalid asset record')
            split='unseen' if group in cfg['unseen'] else 'test' if i<3 else 'val' if i<5 else 'train'
            result.append(dict(id=name,path=file,split=split,object=group,caption=r['caption'],
                               source=r['source_id'],image_seed=r['provenance']['image_seed']))
    for key in ('id','source','image_seed'):
        if len({r[key] for r in result})!=len(result):
            raise ValueError('duplicate source')
    return result


def main() -> None:
    p=argparse.ArgumentParser()
    p.add_argument('--initialize-lock',action='store_true')
    p.add_argument('--workers',type=int,choices=range(1,9),default=5)
    args=p.parse_args()
    if LOCK.exists()==args.initialize_lock:
        p.error('invalid initialization state')
    cfg=json.loads(CONFIG.read_text())
    if cfg['dataset']!=REPO or cfg['license']!='CC-BY-4.0' or not re.fullmatch('[a-f0-9]{40}',cfg['revision']):
        raise ValueError('unsupported source')
    url=f"https://huggingface.co/datasets/{REPO}/resolve/{cfg['revision']}/"
    for name,sha in cfg['metadata'].items():
        if name not in {'README.md','LICENSE','THIRD-PARTY-LICENSES.md','metadata.jsonl'}:
            raise ValueError('unexpected metadata')
        acquire(ROOT/name,url+name,16*1024**2,sha)
    rows=sources(cfg)
    wanted={} if args.initialize_lock else {r['id']:r['sha256'] for r in json.loads(LOCK.read_text())['records']}
    errors=[]
    with ThreadPoolExecutor(args.workers) as pool:
        tasks={pool.submit(acquire,ROOT/r['path'],url+r['path'],24*1024**2,
                           None if args.initialize_lock else wanted[r['id']]):r for r in rows}
        for i,task in enumerate(as_completed(tasks),1):
            row=tasks[task]
            try:
                row['sha256']=task.result()
            except ValueError as err:
                errors.append(row['id'])
                print('error',row['id'],err,flush=True)
            if i%20==0:
                print('files',i,'of',len(rows),'failures',len(errors),flush=True)
    if errors:
        raise ValueError(f'{len(errors)} failed requests, valid cache retained')
    if len({r['sha256'] for r in rows})!=len(rows):
        raise ValueError('duplicate meshes')
    payload=dict(config=digest(CONFIG),records=rows)
    if args.initialize_lock:
        with LOCK.open('x') as f:
            json.dump(payload,f,indent=2)
    elif payload!=json.loads(LOCK.read_text()):
        raise ValueError('dataset snapshot mismatch')
    atomic_bytes(ROOT/'sources.json',json.dumps(payload,indent=2).encode())
    print('verified',len(rows),'files')


if __name__=='__main__':
    main()
