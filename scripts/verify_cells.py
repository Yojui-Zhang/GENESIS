"""Native sparse inference contract, compared with independent PyTorch accumulation."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

import numpy as np
import torch
import trimesh

from genesis_lite.gre.layers.artifact import load_cells, SparseField
from genesis_lite.gre.layers.grid import DX, HI, PATCH, WIDTH, patches
from genesis_lite.gre.layers.model import load_cell, symmetries
from genesis_lite.gre.layers.feedback import Feedback, load_feedback, messages, neighbours

BINARY = Path("build/runtime/bin/genesis-cells")


@torch.inference_mode()
def reference(field: SparseField, net: torch.nn.Module, count: int,
              feedback: Feedback | None = None, steps: int = 0, gate: bool = False) -> np.ndarray:
    x = torch.from_numpy(patches(field.coarse,field.cells).reshape(len(field.cells),-1))
    values = torch.zeros(len(x),WIDTH**3)
    for order,dest in list(zip(symmetries(PATCH),symmetries(WIDTH)))[:count]:
        values[:,dest] += net(x[:,order]) * (DX/count)
    if feedback is not None:
        adj = torch.from_numpy(neighbours(field.cells))
        start = values/DX
        state = start
        for _ in range(steps):
            candidate,quality = feedback(x,start,state,messages(state,adj))
            state = torch.where(quality[:,1:]>0,candidate,state) if gate else candidate
        values = state*DX
    index = torch.from_numpy(np.ravel_multi_index(tuple(field.nodes()),(HI,)*3)).flatten()
    hits = torch.bincount(index,minlength=HI**3)
    out = torch.zeros(HI**3).index_add_(0,index,values.flatten())
    return (out[index]/hits[index]).numpy().reshape(field.blocks.shape)


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument('model',type=Path)
    p.add_argument('--feedback',type=Path)
    p.add_argument('--coarse',type=Path,default=Path('workspace/p1/gso/24/ACE_Coffee_Mug_Kristen_16_oz_cup.npy'))
    a = p.parse_args()
    net = load_cell(a.model/'best.pt')
    with TemporaryDirectory() as name:
        root=Path(name)
        path=root/'prior.f32'
        v=np.load(a.coarse)
        v.tofile(path)

        def run(model: Path|str, tag: str, *options: str) -> Path:
            folder = root/tag
            subprocess.run([BINARY,path,model,folder,'--no-preview',*options],check=True)
            return folder

        common='--allow-topology'
        plain=load_cells(run('linear','plain',common)/'cells.bin')
        for symmetry in [1,8]:
            folder = run(a.model,str(symmetry),common,'--symmetry',str(symmetry))
            field=load_cells(folder/'cells.bin')
            pred=reference(field,net,symmetry)
            assert field.check_shared()==0
            error=float(np.abs(pred-field.blocks).max())
            changes=int(((pred<0)!=(field.blocks<0)).sum())
            print('symmetry',symmetry,'max error',error,'sign changes',changes,'crossings',field.crossings(),flush=True)
            assert error < 2e-6 and changes==0
            mesh=trimesh.load(folder/'mesh.obj',process=False)
            assert mesh.is_watertight and mesh.is_winding_consistent
            assert len(mesh.vertices)==field.crossings()[0]
        if a.feedback:
            op=load_feedback(a.feedback/'best.pt')
            for steps,gate in [(1,False),(2,False),(4,True)]:
                folder=run(a.feedback,f'loop{steps}',common,'--iterations',str(steps),
                           *(['--gate'] if gate else []))
                field=load_cells(folder/'cells.bin')
                pred=reference(field,net,1,op,steps,gate)
                error=float(np.abs(pred-field.blocks).max())
                changes=int(((pred<0)!=(field.blocks<0)).sum())
                entries=json.loads((folder/'report.json').read_text())['history']
                print('iterations',steps,'gate',gate,'max error',error,'sign changes',changes,flush=True)
                assert field.check_shared()==0 and len(entries)==steps and changes==0 and error<2e-6
                assert all(row['accepted']>0 for row in entries)
                if gate:
                    assert entries[-1]['accepted']<len(field.cells)
            folder=run(a.feedback,'fit',common,'--iterations','2','--metric-steps','4')
            log=json.loads((folder/'report.json').read_text())
            radii=[log['radius_mae']]+[row['after'] for row in log['fit_history'] if row['accepted']]
            assert len(radii)>2 and all(a>b for a,b in zip(radii,radii[1:])) and radii[-1]==log['fit_mae']
            assert load_cells(folder/'cells.bin').check_shared()==0
            print('fit MAE',radii,flush=True)
            skewed=v.copy()
            skewed[10,10,10] += 1.
            skewed.tofile(path)
            folder=run(a.feedback,'skip',common,'--metric-steps','4')
            assert json.loads((folder/'report.json').read_text())['fit_skipped']=='non-metric input'
            v.tofile(path)
        for full in [True,False]:
            mask=np.ones_like(v,dtype='u1')
            if not full:
                mask[:12]=0
            mask.tofile(root/'mask.u8')
            opts=['--iterations','2','--metric-steps','2'] if a.feedback else []
            result=run(a.feedback or a.model,'lock'+str(full),common,'--lock',root/'mask.u8',*opts)
            grid=load_cells(result/'cells.bin')
            assert grid.check_shared()==0
            locked=np.lib.stride_tricks.sliding_window_view(mask,(2,)*3)[tuple(grid.cells.T)].any((1,2,3))
            assert locked.any() and np.array_equal(grid.blocks[locked],plain.blocks[locked])
            if not full:
                assert not np.array_equal(grid.blocks[~locked],plain.blocks[~locked])
        guarded=run(a.model,'guarded')
        report=json.loads((guarded/'report.json').read_text())
        if report.get('rejected'):
            assert report['fallback']=='original24' and not (guarded/'cells.bin').exists()
        print('guard',report.get('rejected','accepted'),'lock drift 0',flush=True)
        bad=root/'bad'
        shutil.copytree(a.model,bad)
        with (bad/'cells.onnx').open('ab') as f:
            f.write(b'changed')
        for model,opts,why in [(bad,[],'digest mismatch'),(a.model,['--max-cells','5'],'cell budget'),
                               (a.model,['--max-faces','1'],'face budget'),
                               (a.model,['--lock',path],'file size'),(a.model,['--symmetry','9'],'symmetry')]:
            r=subprocess.run([BINARY,path,model,root/'fail',*opts],capture_output=True,text=True)
            assert r.returncode==1 and why in r.stderr and not list(root.glob('fail*')),r.stderr
        v[0,0,0]=np.nan
        v.tofile(path)
        r=subprocess.run([BINARY,path,a.model,root/'nan'],capture_output=True,text=True)
        assert r.returncode==1 and 'invalid prior' in r.stderr and not (root/'nan').exists()
        print('native sparse cell checks passed')


if __name__=='__main__':
    main()
