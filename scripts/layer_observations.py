"""Controlled six-view input variants for evaluation. No training labels or stored model outputs."""
from __future__ import annotations

import json
from pathlib import Path
import re
import subprocess

import numpy as np
import trimesh

from genesis_lite.gre.data import digest

BIN=Path("build/runtime/bin")
RASTER=BIN/'genesis-raster'
DEPTH=BIN/'genesis-depth'
BASE=Path('workspace/p0/deploy')


def prepare(methods: list[str], study: Path, folder: Path, triangles: Path, tmp: Path) -> dict:
    specs = [m.split('-') for m in methods if m.startswith('depth')]
    if not specs:
        return {}
    depth = folder/'depth.f32'
    subprocess.run([RASTER,triangles,depth],check=True)
    meta = dict(observation_sha256=digest(depth),raster_sha256=digest(RASTER),
                depth_binary_sha256=digest(DEPTH),priors={})
    if any('noise' in s for s in specs):
        # Independent Gaussian perturbations on both measured end points.
        # Preserve order on rays where noise would invert a very thin wall.
        d = np.fromfile(depth,'<f4').reshape(3,2,-1)
        lo,hi = d[:,0],-d[:,1]
        mask = lo!=2
        rng = np.random.default_rng(20261215)
        a,b = [z+rng.normal(0,.2/69,z.shape) for z in (lo,hi)]
        lo[mask] = np.minimum(a,b)[mask]
        d[:,1][mask] = -np.maximum(a,b)[mask]
        d.tofile(folder/'noise.f32')
        meta['noise_sha256']=digest(folder/'noise.f32')
    for prior in sorted({s[1] for s in specs}):
        if not re.fullmatch('legacy|(?:wide|cell|control)[0-9]+',prior):
            raise ValueError('unknown depth prior')
        dest=tmp/('prior-'+prior)
        model=BASE if prior=='legacy' else study/prior
        subprocess.run([BIN/'genesis-cells',folder/'coarse.f32',model,dest,
                        '--allow-topology','--prior70','--no-preview','--no-field'],check=True)
        path=folder/(prior+'.f32')
        (dest/'prior.f32').rename(path)
        meta['priors'][prior] = dict(sha256=digest(path),report=json.loads((dest/'report.json').read_text()))
        if any('missing' in s and s[1]==prior for s in specs):
            # The absent z pair is estimated from the PRIOR ALONE. Use the same
            # imputation for all depth methods conditioned on this prior.
            mesh=trimesh.load(dest/'mesh.obj',process=False)
            raw=dest/'imputed.f32'
            np.asarray(mesh.triangles,dtype='<f4').tofile(raw)
            projected=dest/'imputed-depth.f32'
            subprocess.run([RASTER,raw,projected],check=True)
            d=np.fromfile(depth,'<f4').reshape(6,139,139)
            d[-2:]=np.fromfile(projected,'<f4').reshape(d.shape)[-2:]
            outfile=folder/(prior+'-missing.f32')
            d.tofile(outfile)
            meta['priors'][prior]['missing_z_sha256']=digest(outfile)
    return meta


def command(key: str, folder: Path, out: Path, depth_model: Path) -> tuple[list,str]:
    _,prior,mode,*flags=key.split('-')
    if mode not in {'hull','learned','keep','wall'} or not set(flags)<={'snap','noise','missing'}:
        raise ValueError('invalid depth comparison')
    path=folder/'depth.f32'
    source='six_exact_views'
    if 'noise' in flags and 'missing' in flags:
        raise ValueError('separate measurement errors')
    if 'noise' in flags:
        path=folder/'noise.f32'
        source='six_noisy_views'
    if 'missing' in flags:
        path=folder/(prior+'-missing.f32')
        source='four_views_imputed_z'
    cmd=[DEPTH,folder/(prior+'.f32'),path,('hull' if mode=='hull' else depth_model),
         out,'1000000','--no-field']
    if mode=='keep':
        cmd.append('--keep-hull')
    if mode=='wall':
        cmd.append('--wall-support')
    if 'snap' in flags:
        cmd.append('--snap-hits')
    return cmd,source
