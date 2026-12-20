"""WL3 paired position and velocity observations, offline only."""
import io
import json
from pathlib import Path
import subprocess
import sys

import numpy as np

from genesis_lite.io import atomic_bytes, digest
from genesis_lite.mechanisms import ONSET_NAMES, design, effects, onset_candidates
from genesis_lite.velocity import BASE, EXTRA, compatible
from scripts.study_noise import initial
from scripts.study_onset import ORDER, STARTS, scores


def generate(folder, states):
    stream = io.StringIO()
    np.savetxt(stream, states, header=str(len(states)), comments='')
    raw = subprocess.run([folder/'tracks', '--velocity'], input=stream.getvalue().encode(),
                         stdout=subprocess.PIPE, check=True).stdout
    atomic_bytes(folder/'tracks.txt', raw)
    native = np.loadtxt(io.BytesIO(raw)).reshape(len(states), len(ORDER), 31, 2)
    t = np.arange(31)/60
    elapsed = [np.maximum(t-k/60, 0.) for k in STARTS]
    z = [2*a*a for a in elapsed]
    v = [4*a for a in elapsed]
    z.extend([1.5*np.maximum(t-.25, 0.)**2, z[0]-z[1]])
    v.extend([3*np.maximum(t-.25, 0.), v[0]-v[1]])
    impulse = .5*(t >= .25)
    step = 4*np.maximum(t-.25, 0.)
    dz = np.vstack([effects(t), *(r for a in z for r in (-a, a))])
    dv = np.vstack([np.zeros_like(t), -impulse, impulse, -step, step,
                    *(r for a in v for r in (-a, a))])
    np.testing.assert_allclose(native[..., 1], (states @ design(t).T)[:, None]+dz, atol=1e-12, rtol=0)
    speed = states[:, 1:2]+states[:, 2:3]*t
    np.testing.assert_allclose(native[..., 0], speed[:, None]+dv, atol=1e-12, rtol=0)
    return native


def evaluate(masks, bound):
    inside = ('original', 'edges', 'interior')
    ids = [ONSET_NAMES.index(k) for k in ORDER if k in ONSET_NAMES]
    result = {}
    for name, keep in masks.items():
        groups = scores(keep)
        shaped = keep.reshape(-1, len(ORDER), len(ONSET_NAMES))
        lost = int((~shaped[:, np.arange(len(ids)), ids]).sum())
        rate = sum(groups[k]['correct'] for k in inside)/sum(groups[k]['n'] for k in inside)
        valid = (not lost and not any(v['wrong'] for v in groups.values())
                 and all(groups[k]['empty'] >= .9*groups[k]['n'] for k in ('weak', 'pulse'))
                 and all(groups[k]['correct'] >= (.9 if bound == .001 else .25)*groups[k]['n']
                         for k in inside))
        result[name] = dict(groups=groups, lost=lost, inside_rate=rate, valid=valid)
    for name, stats in result.items():
        gain = stats['inside_rate']-result['position']['inside_rate']
        stats['gain'] = gain
        stats['passed'] = (stats['valid'] and name.startswith(('sync_', 'corrected_', 'union_'))
                           and gain >= (0. if bound == .001 else .05))
    return result


def trial(folder, key, split, bound, z, native, noise):
    p = z[:, BASE]
    masks = dict(base=onset_candidates(np.asarray(BASE)/60, p, bound),
                 position=compatible(p, z[:, EXTRA], bound, bound, lag=None))
    for error in (.005, .05):
        suffix = str(int(error*1000))
        sync, late = [(native[:, :, np.asarray(EXTRA)+lag, 0]+error*noise).reshape(-1, 4)
                      for lag in (0, 1)]
        masks['sync_'+suffix] = compatible(p, sync, bound, error, lag=0)
        wrong = compatible(p, late, bound, error, lag=0)
        aligned = compatible(p, late, bound, error, lag=1)
        masks['wrong_'+suffix] = wrong
        masks['corrected_'+suffix] = aligned
        masks['union_'+suffix] = wrong | aligned
    if any((keep & ~masks['base']).any() for keep in masks.values()):
        raise ValueError('added hypotheses after measurement')
    file = f'{key}-{int(bound*1000)}mm.npz'
    buf = io.BytesIO()
    np.savez_compressed(buf, **masks)
    atomic_bytes(folder/file, buf.getvalue())
    return dict(seed=key, split=split, bound=bound, file=file, results=evaluate(masks, bound))


def run(folder):
    configs = [(seed+i, split) for seed in (701, 711, 721)
               for i, split in enumerate(('confirm', 'extrapolate'))]
    states = np.vstack([initial({split: (key, 256)}) for key, split in configs])
    if len(np.unique(states, axis=0)) != len(states):
        raise ValueError('duplicate trajectories')
    native = generate(folder, states)
    rows = []
    for (key, split), tracks in zip(configs, np.split(native, len(configs))):
        rng = np.random.default_rng([key, 2])
        noise = np.random.default_rng([key, 3]).uniform(-1, 1, (len(tracks), 1, len(EXTRA)))
        for bound in (.001, .01):
            z = tracks[..., 1]+rng.uniform(-bound, bound, (len(tracks), 1, 31))
            row = trial(folder, key, split, bound, z.reshape(-1, 31), tracks, noise)
            rows.append(row)
            print(key, bound, [k for k, v in row['results'].items() if v['passed']])
    sources = ['scripts/study_velocity.py', 'scripts/study_onset.py', 'scripts/study_noise.py',
               'scripts/test_phase2.sh', 'tests/world_tracks.cpp', 'native/world/history.hpp',
               'genesis_lite/mechanisms.py', 'genesis_lite/velocity.py', 'genesis_lite/uncertainty.py']
    report = dict(protocol='98be584', source='synthetic Gravity60', usage='offline only',
                  numpy=np.__version__, order=ORDER, hypotheses=ONSET_NAMES, base=BASE, extra=EXTRA,
                  velocity_suffix_unit='mm/s', rows=rows,
                  eligible=[k for k in rows[0]['results'] if all(r['results'][k]['passed'] for r in rows)],
                  sources={k: digest(Path(k)) for k in sources},
                  artifacts={p.name: digest(p) for p in folder.iterdir()})
    atomic_bytes(folder/'report.json', json.dumps(report, allow_nan=False, indent=2).encode())


if __name__ == '__main__':
    folder = Path(sys.argv[1])
    if sorted(p.name for p in folder.iterdir()) != ['tracks']:
        raise FileExistsError(folder)
    run(folder)
