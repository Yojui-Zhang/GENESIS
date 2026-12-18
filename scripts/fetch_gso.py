"""Fetch pinned Fuel v1 Google scans. Keep original archives and per-asset licenses."""
import hashlib
import json
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from zipfile import ZipFile

ROOT = Path('workspace/p0/gso')
LICENSE = 'Creative Commons Attribution 4.0 International'


def fetch(item, root: Path = ROOT):
    split, family, name = item
    if not re.fullmatch('[A-Za-z0-9_]+', name):
        raise ValueError(name)
    url = f'https://fuel.gazebosim.org/1.0/GoogleResearch/models/{name}/1/{name}.zip'
    dest = root / (name + '.zip')
    tmp = dest if dest.exists() else dest.with_suffix('.partial')
    if not dest.exists():
        subprocess.run(['curl','-fsSL','--retry','3','--max-time','180','--max-filesize',
                        '80000000','-o',str(tmp),url],check=True)
    with ZipFile(tmp) as z:
        if sum(i.file_size for i in z.infolist()) > 200_000_000:
            raise ValueError('oversize archive')
        meta=z.read('metadata.pbtxt').decode()
        if LICENSE not in meta or 'Google LLC' not in meta or f'name: "{name}"' not in meta:
            raise ValueError((name,meta[:350]))
        obj=z.read('meshes/model.obj')
        if z.testzip() is not None:
            raise ValueError('invalid zip')
        revision=z.comment.decode()
    sha=hashlib.sha256(tmp.read_bytes()).hexdigest()
    if tmp!=dest:
        tmp.rename(dest)
    print(name,flush=True)
    return dict(id=name,family=family,split=split,url=url,sha256=sha,revision=revision,
                mesh_sha256=hashlib.sha256(obj).hexdigest(),license='CC-BY-4.0',
                attribution='Google Scanned Objects, Copyright 2020 Google LLC, https://creativecommons.org/licenses/by/4.0/')


if __name__=='__main__':
    import argparse
    from functools import partial
    parser = argparse.ArgumentParser()
    parser.add_argument('--shells', action='store_true')
    shells = parser.parse_args().shells
    root = Path('workspace/p1/gso') if shells else ROOT
    config = Path('configs/gso_shells.json' if shells else 'configs/gso_pilot.json')
    root.mkdir(parents=True,exist_ok=True)
    groups=json.loads(config.read_text())
    jobs=[(s,f,n) for s,g in groups.items() for f,names in g.items() for n in names]
    if len({n for _,_,n in jobs})!=len(jobs):
        raise ValueError('duplicate scan')
    with ThreadPoolExecutor(8) as pool:
        rows=list(pool.map(partial(fetch, root=root),jobs))
    if len({r['mesh_sha256'] for r in rows})!=len(rows):
        raise ValueError('duplicate geometry')
    lock = config.with_suffix('.lock.json')
    if rows!=json.loads(lock.read_text()):
        raise ValueError('pinned source or content changed')
    out=root/'sources.json'
    if out.exists() and json.loads(out.read_text())!=rows:
        raise ValueError('snapshot changed')
    out.write_text(json.dumps(rows,indent=2))
