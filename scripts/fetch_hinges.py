"""Fetch only visual links and metadata from the frozen NJC evaluation set."""
from __future__ import annotations
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import re
import subprocess

from genesis_lite.io import atomic_bytes

ROOT=Path('workspace/p2/parts')
LOCK=Path('configs/hinge.lock.json')
SOURCE='https://huggingface.co/datasets/leejason2025/njc-articulated-hinge'


def manifest() -> dict:
    m=json.loads(LOCK.read_text())
    if (m['source']!=SOURCE or m['license']!='CC-BY-4.0'
            or not re.fullmatch('[0-9a-f]{40}',m['revision'])):
        raise ValueError('invalid source manifest')
    return m


def path_for(row: dict) -> Path:
    name=row['path']
    if not re.fullmatch(r'(?:assets/[a-z-]+/)?[a-zA-Z_0-9-]+\.[a-z]+',name):
        raise ValueError('unexpected file name')
    file=ROOT/name
    if not file.resolve().is_relative_to(ROOT.resolve()) or file.is_symlink():
        raise ValueError('path outside local dataset')
    if not 1<=row['size']<=32*1024**2:
        raise ValueError('file exceeds budget')
    return file


def checked(row: dict, payload: bytes) -> str:
    sha=hashlib.sha256(payload).hexdigest()
    if 'sha256' in row:
        valid=sha==row['sha256']
    else:
        expected=hashlib.sha1(f'blob {len(payload)}\0'.encode()+payload).hexdigest()
        valid=expected==row['git_sha1']
    if len(payload)!=row['size'] or not valid:
        raise ValueError('invalid source content '+row['path'])
    return sha


def main() -> None:
    m=manifest()

    def get(row: dict) -> str:
        path=path_for(row)
        if path.exists():
            return checked(row,path.read_bytes())
        url=f'{SOURCE}/resolve/{m["revision"]}/{row["path"]}'
        # Redirect responses can be larger than a small metadata file.
        data=subprocess.check_output(['curl','-fsSL','--proto','=https','--retry','3','--max-time',
                                      '90','--max-filesize',str(max(4096,row['size'])),url])
        sha=checked(row,data)
        path.parent.mkdir(parents=True,exist_ok=True)
        atomic_bytes(path,data)
        print(path,flush=True)
        return sha

    with ThreadPoolExecutor(5) as pool:
        hashes=dict(zip([row['path'] for row in m['files']],pool.map(get,m['files'])))
    atomic_bytes(ROOT/'sources.json',json.dumps(dict(**m,hashes=hashes),indent=2).encode())
    print(len(hashes),'assets and metadata checked')


if __name__=='__main__':
    main()
