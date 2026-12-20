"""Phase 3 paired E4b replays. No weights, historical assets or worlds are updated."""
from collections import Counter
import json
from pathlib import Path
from statistics import mean
import sys
import time

import numpy as np
import trimesh

from check_sections import BIN, bundle, run
from genesis_lite.io import digest
from study_gauge import check_receipt
from study_sections import SEEDS, section_radii, write
from verify_review import bound

SOURCE = "1073fd23a995e6a6d42f397ae9941343ae90463d22a04f44b0ca299abad4bd84"
RADII = (70, 115, 130, 185)


def capacity(mesh, center, pitch):
    tri = mesh.triangles[:, :, :2] - np.asarray(center)*pitch
    diff = np.roll(tri, -1, axis=1) - tri
    cross = tri[:, :, 0]*diff[:, :, 1] - tri[:, :, 1]*diff[:, :, 0]
    if (cross > 0).all(1).any() or (cross < 0).all(1).any():
        return 0.
    squared = (diff*diff).sum(2)
    t = np.divide(-(tri*diff).sum(2), squared, out=np.zeros_like(squared), where=squared > 0)
    return float(np.linalg.norm(tri + np.clip(t, 0, 1)[:, :, None]*diff, axis=2).min())


def radial(rays, axes):
    angle = np.arange(64)*np.pi/32
    expected = 1/np.hypot(np.cos(angle)/axes[0], np.sin(angle)/axes[1])
    return float(np.abs(rays[:, 0]-expected).mean())


def evaluate(folder, req, frozen):
    r = run(folder, req)
    check_receipt(r, req)
    pin = req['pin']
    return measure(folder, req, frozen, r, not pin['guide'] or pin['radius'] == .7)


def measure(folder, req, frozen, r, locked):
    dest = folder/'candidate'
    pin = req['pin']
    if locked and r['field_sha256'] != frozen['field']:
        raise ValueError('frozen geometry changed')
    if r['support']['max_shift'] > req['wall']['allowance']:
        raise ValueError('support exceeded')
    out = dict(status=r['status'], reason=r.get('reason'), axes=r['effective_axes'],
               report=digest(dest/'report.json'), ms=r['elapsed_ms'], peak_kib=r['peak_kib'])
    if r['status'] != 'PASS':
        return out
    if locked and r['mesh_sha256'] != frozen['mesh']:
        raise ValueError('frozen mesh changed')
    mesh = trimesh.load_mesh(dest/'mesh.obj', process=False)
    rays = section_radii(mesh, req['center'], 64)
    pitch = r['grid_pitch']
    margin = capacity(mesh, req['center'], pitch)-(pin['radius']+pin['gap'])*pitch
    if (not r['topology'] or r['components'] != [0] or not mesh.is_watertight or
            rays is None or not np.isfinite(rays).all() or np.diff(rays).min() < .75 or
            not margin > 1e-10):
        raise ValueError(f'failed independent validation: {folder}')
    out.update(mesh=r['mesh_sha256'], margin=margin, thickness=float(np.diff(rays).min()),
               radial=radial(rays, out['axes']), original=radial(rays, req['axes']))
    return out


def summarize(rows):
    counts = {}
    for d in RADII:
        group = [r for r in rows if r['radius'] == d]
        counts[d] = {k: dict(Counter(r[k]['status'] for r in group)) for k in ('fixed','guided','selected')}
        counts[d]['circle_pass'] = sum(r['circle_pass'] for r in group)
    valid = [r for r in rows if r['radius'] in (115,130) and r['selected']['status']=='PASS']
    lost = [r['id'] for r in rows if r['fixed']['status']=='PASS' and r['guided']['status']!='PASS']
    gain = sum(r['fixed']['status']=='FAIL' for r in valid)
    error = mean(r['selected']['radial'] for r in valid) if valid else None
    frozen = mean(r['baseline'] for r in valid) if valid else None
    advance = (len(rows)==72 and not lost and gain>0 and error <= frozen+.01 and
               all(r[k]['status']!='UNVERIFIED' and
                   (r['radius']!=70 or r[k]['status']=='PASS') and
                   (r['radius']!=185 or r[k]['status']=='FAIL')
                   for r in rows for k in ('fixed','guided')))
    return dict(counts=counts, gained=gain, lost=lost, radial=error, frozen=frozen, advance=advance,
                original=mean(r['selected']['original'] for r in valid) if valid else None)


def study(out):
    root = Path('workspace/ed/e4b')
    data = json.loads(bound(root/'scores.json', SOURCE).read_bytes())
    binary = digest(BIN)
    start = time.monotonic()
    if not data['advance'] or data['manifest'] != bundle() or len(data['rows'])!=54:
        raise ValueError('invalid source')
    out.mkdir()
    rows = []
    for ref in data['rows']:
        name, frozen = ref['id'], ref['support']
        src = root/name/'support/candidate'
        receipt = json.loads(bound(src/'report.json', frozen['report']).read_bytes())
        req = receipt['request']
        mesh = trimesh.load_mesh(bound(src/'mesh.obj', frozen['mesh']), process=False)
        pitch = receipt['grid_pitch']
        free = capacity(mesh, req['center'], pitch)
        for d in RADII:
            folder = out/f'{name}-{d}'
            folder.mkdir()
            row = dict(id=folder.name, seed=req['seed'], radius=d, baseline=frozen['radial'],
                       circle_pass=free-(d/100+.06)*pitch > 1e-10)
            for arm in ('fixed','guided'):
                pin = dict(radius=d/100, gap=.06, growth=.35, guide=arm=='guided')
                row[arm] = evaluate(folder/arm, req | dict(pin=pin), frozen)
            if row['fixed']['status']=='PASS' and not row['circle_pass']:
                raise ValueError('unsafe fixed acceptance')
            row['selected'] = row['guided'] if row['fixed']['status']=='FAIL' else row['fixed']
            rows.append(row)
        if len(rows)%24==0:
            print(name,len(rows),round(time.monotonic()-start,2),flush=True)
            if sum(p.stat().st_size for p in out.rglob('*') if p.is_file()) > 1000*2**20:
                raise RuntimeError('disk budget')
    if binary!=digest(BIN):
        raise RuntimeError('binary changed')
    groups = {s:summarize([r for r in rows if r['seed']==s]) for s in SEEDS}
    write(out/'scores.json',dict(protocol='4eefc21', source=SOURCE, manifest=bundle(), binary=binary,
                                  rows=rows, groups=groups, seconds=time.monotonic()-start,
                                  advance=all(g['advance'] for g in groups.values())))
    print(groups)


if __name__ == '__main__':
    study(Path(sys.argv[1]))
