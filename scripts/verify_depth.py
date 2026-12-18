"""Check native query parity, observation conventions, error paths and wall probes."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

import numpy as np
import torch
import trimesh

from depth_data import BIN, N
from evaluate_depth import wall_probes
from train_depth import model


@torch.no_grad()
def main() -> None:
    parser=argparse.ArgumentParser()
    parser.add_argument('model',type=Path)
    parser.add_argument('case',type=Path)
    args=parser.parse_args()
    net=model().eval()
    net.load_state_dict(torch.load(args.model/'best.pt',map_location='cpu',weights_only=True)['state'])
    with TemporaryDirectory() as folder:
        root=Path(folder)
        prior=args.case/'prior.f32'
        depth=args.case/'depth.f32'
        binary=BIN/'genesis-depth'
        target=root/'candidate'
        subprocess.run([binary,prior,depth,'features',root/'queries'],check=True)
        subprocess.run([binary,prior,depth,args.model,target],check=True)
        rows=np.fromfile(root/'queries/features.f32','f4').reshape(-1,11)
        ids=rows[:,0].astype(int)
        assert len(np.unique(ids))==len(ids)<N**3
        y=torch.cat([net(x) for x in torch.from_numpy(rows[:,1:]).split(8192)])
        expected=y.flatten().clamp(-5,5).numpy()/69
        actual=np.fromfile(target/'field.f32','f4')[ids]
        np.testing.assert_allclose(actual,expected,atol=2e-6,rtol=0)
        assert np.array_equal(actual<0,expected<0)
        print('Active nodes, max error, sign changes',len(ids),abs(actual-expected).max(),0)
        assert trimesh.load(target/'mesh.obj',process=False).is_watertight
        assert len(list(target.glob('view_*.png')))==4
        subprocess.run([binary,prior,depth,'hull',root/'hull'],check=True)
        subprocess.run([binary,prior,depth,args.model,root/'keep','1000000','--keep-hull'],check=True)
        hull=np.fromfile(root/'hull/field.f32','f4')
        keep=np.fromfile(root/'keep/field.f32','f4')
        assert np.array_equal(hull<0,keep<0) and not np.array_equal(hull,keep)
        assert json.loads((root/'keep/report.json').read_text())['euler']==json.loads(
            (root/'hull/report.json').read_text())['euler']
        print('Preserved hull signs and component Euler characteristics')
        aligned=root/'aligned'
        subprocess.run([binary,prior,depth,args.model,aligned,'--keep-hull','--snap-hits',
                        '--no-preview'],check=True)
        info=json.loads((aligned/'report.json').read_text())
        before=trimesh.load(root/'keep/mesh.obj',process=False)
        after=trimesh.load(aligned/'mesh.obj',process=False)
        assert info['aligned_hits']>0 and info['mean_displacement']>0
        assert not list(aligned.glob('view_*.png'))
        assert np.array_equal(before.faces,after.faces)
        assert np.array_equal(keep,np.fromfile(aligned/'field.f32','f4'))
        delta=np.abs(after.vertices-before.vertices)
        assert delta.max()<1/69 and ((delta>2e-7).sum(axis=1)<=1).all()
        assert np.abs(after.volume-before.volume)<.05*before.volume
        print('Bracketed hits, unchanged indices, maximum displacement',info['aligned_hits'],delta.max())
        box=trimesh.creation.box([.6,.4,.04])
        box.apply_translation([.1,-.1,.2])
        probes=wall_probes(box)
        assert probes.shape[1]>5000
        np.testing.assert_allclose(probes[0,:,2],.2,atol=1e-6)
        np.asarray(box.triangles,dtype='f4').tofile(root/'box')
        subprocess.run([BIN/'genesis-raster',root/'box',root/'rays'],check=True)
        rays=np.fromfile(root/'rays','f4').reshape(6,N,N)
        np.testing.assert_allclose(rays[4:,76,62],[.18,-.22],atol=1e-6)
        assert (rays[:,0,0]==2).all()
        bad=root/'bad'
        arr=np.fromfile(depth,'f4')
        arr[0]=np.nan
        arr.tofile(bad)
        shutil.copytree(args.model,root/'altered')
        with (root/'altered/depth.onnx').open('ab') as f:
            f.write(b'changed')
        for error,source,mode,extra in [
            ('invalid policy',depth,'hull',['1000000','--keep-hull']),
            ('invalid policy',depth,'features',['--snap-hits']),
            ('invalid policy',depth,args.model,['--keep-hull','--wall-support']),
            ('budget exceeded',depth,'hull',['100']),
            ('invalid value',bad,'hull',[]),
            ('digest mismatch',depth,root/'altered',[]),
            ('wrong input size',root/'box','hull',[]),
        ]:
            fail=root/'fail'
            process=subprocess.run([binary,prior,source,mode,fail,*extra],text=True,capture_output=True)
            assert process.returncode==1 and error in process.stderr,process.stderr
            assert not fail.exists() and not list(root.glob('fail.tmp-*'))
        print('Depth, wall probes, model integrity, malformed input and budget checks passed')
        print(json.loads((target/'report.json').read_text())['ms'],'ms')


if __name__=='__main__':
    main()
