"""Predict each geometry independently. No label or pose is available to the neural decoder."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess

from genesis_lite.gre.data import digest
from genesis_lite.io import atomic_bytes

BINARY=Path('build/runtime/bin/genesis-cells')


def main() -> None:
    p=argparse.ArgumentParser()
    p.add_argument('out',type=Path)
    p.add_argument('--data',type=Path,default=Path('workspace/p2/hinges'))
    p.add_argument('--model',type=Path,default=Path('workspace/p2/study/feedback17'))
    p.add_argument('--workers',type=int,choices=range(1,7),default=3)
    p.add_argument('--grid-budget',action='store_true',
                   help='Permit up to (side-1)^3 active blocks, including at side 30')
    args=p.parse_args()
    manifest=json.loads((args.data/'manifest.json').read_text())
    if manifest['format']!='hinge-probes-v1':
        p.error('unsupported benchmark')
    args.out.mkdir(parents=True)

    def infer(row: dict) -> dict:
        folder=args.out/row['id']
        folder.mkdir()
        items={}
        for tag,spec in row['samples'].items():
            field=args.data/row['id']/(tag+'.f32')
            if field.resolve().parent!=(args.data/row['id']).resolve() or digest(field)!=row['hashes'][field.name]:
                raise ValueError('unexpected field')
            dest=folder/tag
            cmd=[BINARY,field,args.model,dest,'--iterations','2','--no-preview','--allow-topology',
                 '--allow-hidden','--side',str(spec['side'])]
            if args.grid_budget:
                cmd+=['--max-cells',str((spec['side']-1)**3)]
            result=subprocess.run(cmd,capture_output=True,text=True)
            if result.returncode==0:
                report=json.loads((dest/'report.json').read_text())
                items[tag]=dict(report=report,mesh=digest(dest/'mesh.obj'),cells=digest(dest/'cells.bin'))
            elif result.returncode==2:
                report=json.loads((dest/'report.json').read_text())
                items[tag]=dict(rejected=report['rejected'],report=report)
            elif result.returncode==1 and any(s in result.stderr for s in
                    ('hidden surface requires metric support','cell budget exceeded','face budget exceeded')):
                items[tag]=dict(rejected=result.stderr.strip())
            else:
                raise RuntimeError(f"{row['id']} {tag} {result.stderr}")
        print(row['id'],[tag for tag,x in items.items() if 'rejected' in x],flush=True)
        atomic_bytes(folder/'predictions.json',json.dumps(items,indent=2).encode())
        return items

    with ThreadPoolExecutor(args.workers) as pool:
        observations=dict(zip([r['id'] for r in manifest['records']],pool.map(infer,manifest['records'])))
    report=dict(data=digest(args.data/'manifest.json'),binary=digest(BINARY),grid_budget=args.grid_budget,
                model=digest(args.model/'manifest.json'),predictions=observations)
    atomic_bytes(args.out/'predictions.json',json.dumps(report,indent=2).encode())


if __name__=='__main__':
    main()
