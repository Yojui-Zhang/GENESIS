"""Offline velocity timing audit. Compatible histories do not certify future forces."""
import io
import json
from pathlib import Path
import resource
import subprocess
import sys

import numpy as np

from genesis_lite.io import digest
from genesis_lite.mechanisms import design, onset_candidates, onset_offsets
from genesis_lite.velocity import BASE, EXTRA, compatible, velocity_offsets
from scripts.study_bounds import GROUPS, IDS
from scripts.study_scale import TIMES, initial, write

PIN = '81cecaad1f64c536a0fa13ff16f983726728bf47c5c2c08904dd86916d9e007d'
CONTROLS = {'weak': slice(17, 19), 'pulse': slice(19, 21), 'late': slice(21, 23)}
END = EXTRA[:3]+(30,)


def offsets(t, velocity=False):
    base = (velocity_offsets if velocity else onset_offsets)(t)[IDS]
    def step(k):
        elapsed = np.maximum(t-k/60, 0.)
        return 4*elapsed if velocity else 2*elapsed**2
    controls = [.75*step(15), *(step(10)-step(end) for end in (20, 29, 31))]
    return np.vstack([base, *(row for a in controls for row in (-a, a))])


def generate(folder, states):
    stream = io.StringIO()
    np.savetxt(stream, states, header=str(len(states)), comments='')
    raw = subprocess.run([folder/'tracks', '--witness'], input=stream.getvalue().encode(),
                         stdout=subprocess.PIPE, check=True).stdout
    native = np.loadtxt(io.BytesIO(raw)).reshape(len(states), 25, 13)
    z = native[:, :, [0, 2, 4, 5, 7, 8, 11, 12]]
    v = native[:, :, [1, 3, 6, 9, 10]]
    t = np.r_[TIMES, 1.]
    u = np.asarray(EXTRA+(30,))/60
    expected_z = (states @ design(t).T)[:, None]+offsets(t)
    expected_v = (states[:, 1:2]+states[:, 2:3]*u)[:, None]+offsets(u, True)
    np.testing.assert_allclose(z, expected_z, atol=1e-12, rtol=0)
    np.testing.assert_allclose(v, expected_v, atol=1e-12, rtol=0)
    np.testing.assert_array_equal(native[:, 5:7, :-1], native[:, 23:, :-1])
    np.testing.assert_allclose(abs(z[:, 5:7, -1]-z[:, 23:, -1]), 2*(29/60)**2,
                               atol=1e-12, rtol=0)
    return z[:, :, :-1], v, z[:, :, -1]


def classify(position, readings):
    x = position.reshape(-1, 7)
    masks = {'position': onset_candidates(TIMES, x, .01)}
    for name, ticks, cols in [('t28', EXTRA, [0, 1, 2, 3]), ('t30', END, [0, 1, 2, 4])]:
        speed = readings[:, :, cols].reshape(-1, 4)
        masks[name] = compatible(x, speed, .01, .005, lag=0, ticks=ticks)
        if (masks[name] & ~masks['position']).any():
            raise ValueError('added candidate')
    return {k: m.reshape(len(position), 25, -1) for k, m in masks.items()}


def score(mask, previous):
    np.testing.assert_array_equal(mask[:, 5:7], mask[:, 23:])
    lost = int((~mask[:, np.arange(len(IDS)), IDS]).sum())
    n = mask.sum(axis=2)
    groups = {}
    for key, cols in {**GROUPS, **CONTROLS, 'future': slice(23, 25)}.items():
        a = n[:, cols]
        groups[key] = dict(n=a.size, empty=int((a == 0).sum()), unique=int((a == 1).sum()),
                           multiple=int((a > 1).sum()))
    remaining = int((n[:, CONTROLS['pulse']][previous] > 0).sum())
    valid = (not lost and not remaining
             and all(groups[k]['unique'] >= .90*groups[k]['n'] for k in GROUPS)
             and all(groups[k]['empty'] >= .90*groups[k]['n'] and not groups[k]['unique']
                     for k in CONTROLS))
    return dict(groups=groups, lost=lost, remaining=remaining, eligible=valid)


def replay(root, report, key, x, keep):
    name = f'{key}-10.npz'
    path = root/name
    if path.is_symlink() or digest(path) != report['artifacts'][name]:
        raise ValueError('unexpected replay file')
    with np.load(path, allow_pickle=False) as f:
        np.testing.assert_array_equal(x[:, :21].reshape(-1, 7), f['x'])
        old = np.isfinite(f['low']).reshape(len(x), 21, -1)
        np.testing.assert_array_equal(keep[:, :21], old)
        if f['accepted'].any():
            raise ValueError('unexpected old release')
    return old[:, CONTROLS['pulse']].sum(axis=2) == 1


def run(folder, root):
    if {p.name for p in folder.iterdir()} != {'tracks'}:
        raise ValueError('fresh tracks directory required')
    path = root/'report.json'
    if digest(path) != PIN:
        raise ValueError('unexpected projection report')
    report = json.loads(path.read_bytes())
    splits = [(s+i, split) for base in (4501, 4601) for s in range(base, base+21, 10)
              for i, split in enumerate(('confirm', 'extrapolate'))]
    states = np.vstack([initial({split: (key, 256)}) for key, split in splits])
    prior = [initial({split: (key-100, 256)}) for key, split in splits[:6]]
    prior += [initial(dict(train=(s, 1024), validation=(s+1, 512), extrapolate=(s+2, 512),
                           confirm=(s+3, 512))) for s in (4301, 4311, 4321)]
    all_states = np.vstack([states, *prior])
    if len(np.unique(all_states, axis=0)) != len(all_states):
        raise ValueError('trajectory overlap')
    z, v, future = generate(folder, states)
    rows = []
    for i, (key, split) in enumerate(splits):
        part = slice(256*i, 256*(i+1))
        rng = np.random.default_rng([key, 2])
        rng.uniform(-.001, .001, (256, 1, 7))
        x = z[part]+rng.uniform(-.01, .01, (256, 1, 7))
        e = np.random.default_rng([key, 3]).uniform(-.005, .005, (256, 1, 4))
        readings = v[part]+e[:, :, [0, 1, 2, 3, 3]]
        masks = classify(x, readings)
        old = key < 4600
        previous = replay(root, report, key, x, masks['position']) if old else np.zeros((256, 2), bool)
        results = {k: score(m, previous) for k, m in masks.items()}
        np.savez_compressed(folder/f'{key}.npz', x=x, speed=readings, future=future[part],
                            previous=previous, **masks)
        rows.append(dict(seed=key, split=split, replay=old, previous=int(previous.sum()), results=results))
    if sum(row['previous'] for row in rows) != 334:
        raise ValueError('wrong replay population')
    passed = {k: all(row['results'][k]['eligible'] for row in rows) for k in ('t28', 't30')}
    paths = ['scripts/study_witness.py', 'scripts/study_bounds.py', 'scripts/study_timing.py',
             'scripts/study_scale.py', 'scripts/study_noise.py', 'scripts/test_phase4.sh',
             'genesis_lite/mechanisms.py', 'genesis_lite/uncertainty.py', 'genesis_lite/velocity.py',
             'tests/world_tracks.cpp', 'native/world/history.hpp']
    write(folder/'report.json', dict(protocol='1d12991', replay=PIN, rows=rows, passed=passed,
          usage='synthetic offline only', future='unknown', numpy=np.__version__,
          rss_kib=resource.getrusage(0).ru_maxrss, sources={p: digest(Path(p)) for p in paths},
          artifacts={p.name: digest(p) for p in folder.iterdir()}))
    print(passed)


if __name__ == '__main__':
    run(Path(sys.argv[1]), Path('workspace/phase4/dense-qUVKkc5Y'))
