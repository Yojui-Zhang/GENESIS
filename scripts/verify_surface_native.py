"""Verify that the C++ detail stage receives and transforms the same field as PyTorch."""
import argparse
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np
import torch
import trimesh

from genesis_lite.gre.surface_detail import load_detail
from genesis_lite.gre.data import digest


@torch.no_grad()
def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('base', type=Path)
    parser.add_argument('deploy', type=Path)
    parser.add_argument('weights', type=Path)
    args = parser.parse_args()
    model = load_detail(args.weights)
    binary = 'build/runtime/bin/genesis-run'
    accepted = 0
    for prompt in ('round ring with a central hole', 'hollow vase with curved body and open top',
                   'four legged creature with head and tail', '四足動物'):
        with TemporaryDirectory() as folder:
            row = dict(prompt=prompt)
            fields = []
            for package, key, size in [(args.base,'base',24),(args.deploy,'detail',70)]:
                out = Path(folder)/key
                subprocess.run([binary, package, prompt, out, '--iterations','4','--size','256'],
                               check=True, stdout=subprocess.DEVNULL)
                info = json.loads((out/'report.json').read_text())
                if key=='detail' and info.get('surface_rejected'):
                    row['rejected']=info['surface_rejected']
                    size=24
                if info['field_resolution'] != size:
                    raise ValueError('output dimensions')
                mesh = trimesh.load(out/'mesh.obj',process=False)
                row[key] = dict(adjusted=info.get('extraction_adjusted_samples',0),
                                ms=info['total_ms'], peak_kib=info['peak_rss_kib'],
                                faces=len(mesh.faces), pieces=int(mesh.body_count),
                                euler=int(mesh.euler_number), closed=bool(mesh.is_watertight))
                fields.append(np.fromfile(out/'field.f32','f4').reshape((size,)*3))
            if digest(args.weights)!=info['model']['surface_sha256']:
                raise ValueError('weight mismatch')
            pred = model(torch.from_numpy(fields[0])[None,None]).numpy().squeeze()
            if 'rejected' in row:
                pred = fields[0]
            row['max_error']=float(abs(fields[1]-pred).max())
            row['sign_changes']=int(((fields[1]<0)!=(pred<0)).sum())
            np.testing.assert_allclose(fields[1],pred,atol=1e-6,rtol=0)
            if 'rejected' in row:
                np.testing.assert_array_equal(fields[1], fields[0])
            if row['sign_changes']:
                raise ValueError('sign mismatch')
            accepted += 'rejected' not in row
            print(json.dumps(row,ensure_ascii=False),flush=True)
            mask = Path(folder)/'all.u8'
            np.ones(24**3,np.uint8).tofile(mask)
            failed = subprocess.run([binary,args.deploy,prompt,Path(folder)/'locked','--lock',mask],
                                    text=True,capture_output=True)
            if not failed.returncode or 'does not support region locks' not in failed.stderr:
                raise ValueError('missing lock rejection')

    if not accepted:
        raise ValueError('no detail accepted')


if __name__ == '__main__':
    main()
