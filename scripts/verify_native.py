"""Compare CPU checkpoints against independent C++ inference. No test targets used."""
import argparse
import json
from pathlib import Path
import resource
import subprocess
import tempfile
from time import perf_counter

import numpy as np
import torch

from genesis_lite.config import Settings
from genesis_lite.gre.training import load_model
from genesis_lite.gre.expected import load_expected
from genesis_lite.gre.ranking import ranked_refine
from genesis_lite.gre.field import mesh_from_field
from genesis_lite.gre.model import text_features
from genesis_lite.production import Timeline
from genesis_lite.training import load_native
from genesis_lite.schema import MemoryConfig


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('run',type=Path)
    parser.add_argument('--binary',type=Path,default=Path('build/runtime/bin/genesis-run'))
    args=parser.parse_args()
    run=args.run
    torch.set_num_threads(2)
    cfg=Settings(memory=MemoryConfig(device='cpu'))
    base_path=run/'train/base.pt'
    base=load_model(base_path,cfg)
    ref=load_expected(run/'train/expected.pt',base_path,cfg)
    mat=load_native(run/'train/material.pt')
    timeline=Timeline()
    bundle=torch.load(run/'train/production.pt',map_location='cpu',weights_only=True)
    timeline.load_state_dict(bundle['timeline']['state'])
    del bundle
    rows=[]
    with tempfile.TemporaryDirectory() as folder, torch.no_grad():
        for i,(prompt,k) in enumerate([('round ring with a central hole',0),
                                      ('round ring with a central hole',4),
                                      ('hollow vase with curved body and open top',8),
                                      ('四足動物',2)]):
            out=Path(folder)/str(i)
            start=perf_counter()
            x=base.sample(prompt,32,42)
            y,h=ranked_refine(ref,x,prompt,k,cfg)
            mesh_from_field(y)
            elapsed=perf_counter()-start
            cmd=[str(args.binary),str(run/'deploy'),prompt,str(out),'--iterations',str(k),
                 '--action','rise orbit','--frames','3','--size','128']
            subprocess.run(cmd,check=True,stdout=subprocess.DEVNULL)
            report=json.loads((out/'report.json').read_text())
            actual=np.fromfile(out/'field.f32',dtype='f4').reshape(y.shape)
            pred=np.loadtxt([line[2:] for line in (out/'mesh.obj').read_text().splitlines() if line.startswith('v ')])
            geo=np.r_[np.log1p(np.ptp(pred,axis=0)),np.arcsinh((pred.min(0)+pred.max(0))/2),np.arcsinh(pred.mean(0)),0]
            cond=mat.condition(['matte ceramic'],torch.tensor(geo[None],dtype=torch.float32),torch.tensor([[.48,.42,.35]]))
            maps=mat.material.sample(cond,32,8,42,8).numpy()
            actual_maps=np.fromfile(out/'material.f32',dtype='f4').reshape(maps.shape)
            text=text_features(['rise orbit']*3,128,torch.device('cpu'))
            poses=torch.cat(timeline(text,torch.tensor([[0.],[.5],[1.]])),1).numpy()
            row=dict(prompt=prompt,k=k,field_max=float(np.abs(actual-y).max()),
                     occupancy_diff=int(((actual<0)!=(y<0)).sum()),
                     texture_max=float(np.abs(maps-actual_maps).max()),
                     poses_max=float(np.abs(poses-np.array(report['poses'])).max()),
                     python_g2_ms=elapsed*1000,native_all_ms=report['total_ms'],
                     native_peak_kib=report['peak_rss_kib'],
                     same_acceptance=[r['accepted'] for r in report['history'][1:]]==[r['accepted'] for r in h[1:]])
            print(json.dumps(row,ensure_ascii=False),flush=True)
            rows.append(row)
    print('verification process peak KiB',resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    if any(not r['same_acceptance'] or r['occupancy_diff'] or max(r['field_max'],r['texture_max'],r['poses_max'])>1e-4 for r in rows):
        raise SystemExit('native parity failure')


if __name__=='__main__':
    main()
