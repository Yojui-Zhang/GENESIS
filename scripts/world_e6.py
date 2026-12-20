"""Frozen E6 controls. Coarse and adaptive compare identical extraction per pair."""
from itertools import product
from pathlib import Path
import sys

import numpy as np
import trimesh

import check_sections as runner
from study_sections import section_radii, write


def evaluate(out):
    runner.BIN = Path('build/wf/runtime/genesis-sections')
    out.mkdir()
    theta = np.arange(64)*np.pi/32
    data = []
    arms = [('fixed','coarse')] + list(product(['scaled','analytic'],['coarse','adaptive']))
    for seed,h,axes,c in product([17,29,43], ['flat','tall'],
                                  [(1.85,1.35),(2.45,1.75),(2.65,2.15)],[(.3,-.4),(-.55,.25)]):
        target = 1/np.hypot(np.cos(theta)/axes[0],np.sin(theta)/axes[1])
        for profile,detail in arms:
            folder = out/str(len(data))
            req = runner.request(seed,h,axes,c,fixed=profile=='fixed',detail=detail)
            req['profile'] = profile
            r = runner.run(folder,req)
            row = dict(target=axes,request=req,status=r['status'],ms=r['elapsed_ms'],peak=r['peak_kib'],
                       topology=r.get('topology'),hit=False,reason=r.get('reason'))
            data.append(row)
            if r['status']!='PASS':
                continue
            mesh = trimesh.load_mesh(folder/'candidate/mesh.obj',process=False)
            rays = section_radii(mesh,c,64)
            # Projected triangle interior covering the axis blocks a straight bore.
            v = mesh.triangles[:,:,:2]/r['grid_pitch']-c
            u = np.roll(v,-1,axis=1)
            d = v[:,:,0]*u[:,:,1]-u[:,:,0]*v[:,:,1]
            clear = not ((d.min(1)>=0)|(d.max(1)<=0)).any()
            row.update(clear=clear,hit=bool(clear and rays is not None and mesh.is_volume and mesh.euler_number==0))
            if rays is not None:
                row['mae'] = float(np.abs(rays[:,0]-target).mean())
    write(out/'scores.json',dict(rows=data,unsupported=['two bores','multiple parts']))
    for arm in arms:
        rows = [x for x in data if (x['request']['profile'],x['request']['detail'])==arm]
        print(arm,sum(x['hit'] for x in rows),len(rows),max(x['peak'] for x in rows))
        for seed in [17,29,43]:
            group = [x for x in rows if x['request']['seed']==seed]
            print(seed,np.mean([x['mae'] for x in group if 'mae' in x]),np.mean([x['ms'] for x in group]))


if __name__=='__main__':
    evaluate(Path(sys.argv[1]))
