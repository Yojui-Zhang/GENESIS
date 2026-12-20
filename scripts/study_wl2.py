"""Equal-budget offline WL2 diagnostic. No measurements after tick 30."""
import io
import json
from pathlib import Path
import subprocess
import sys

import numpy as np

from genesis_lite.io import atomic_bytes, digest
from genesis_lite.mechanisms import NAMES, design, effects
from genesis_lite.wl2 import POOL, PREFIX, observe
from scripts.study_noise import initial


def generate(folder, states):
    stream = io.StringIO()
    np.savetxt(stream, states, header=str(len(states)), comments='')
    raw = subprocess.run([folder/'tracks', '--wl2'], input=stream.getvalue().encode(),
                         stdout=subprocess.PIPE, check=True).stdout
    atomic_bytes(folder/'tracks.txt', raw)
    native = np.loadtxt(io.BytesIO(raw)).reshape(len(states), 9, 31)
    t = np.arange(31)/60
    early, late = (2*np.maximum(t-start/60, 0.)**2 for start in (10, 20))
    expected = (states @ design(t).T)[:, None, :]+np.vstack((effects(t), -early, early, -late, late))
    np.testing.assert_allclose(native, expected, atol=1e-12, rtol=0)
    return native


def score(picked, masks):
    if (picked[:, 0] == picked[:, 1]).any() or not np.isin(picked, POOL).all():
        raise ValueError('budget violation')
    steps = masks.reshape(-1, 9, 3, 5)
    lost = int((~steps[:, :5].diagonal(axis1=1, axis2=3)).sum())
    added = int((masks[:, 1:] & ~masks[:, :-1]).sum())
    count = steps[:, :, -1].sum(-1)
    stats = dict(lost=lost, added=added, unique=float((count[:, :5] == 1).mean()))
    for label, group in [('early', count[:, 5:7]), ('late', count[:, 7:])]:
        stats[label] = dict(wrong_unique=int((group == 1).sum()), empty=float((group == 0).mean()))
    return stats


def trial(folder, seed, split, tracks, bound, random):
    readings = tracks.reshape(-1, 31)
    results, arrays = {}, {}
    for name, schedule in [('fixed', np.tile([20, 25], (len(readings), 1))),
                           ('random', random), ('active', None)]:
        picked, masks = observe(readings, bound, schedule)
        # Remove every unqueried measurement and repeat the complete selection.
        sparse = np.full_like(readings, np.nan)
        sparse[:, PREFIX] = readings[:, PREFIX]
        idx = np.arange(len(picked))[:, None], picked
        sparse[idx] = readings[idx]
        replay = observe(sparse, bound, schedule)
        if not np.array_equal(replay[0], picked) or not np.array_equal(replay[1], masks):
            raise ValueError('unobserved values changed the outcome')
        results[name] = score(picked, masks)
        arrays[name+'_ticks'], arrays[name+'_keep'] = picked, masks
    file = f'{seed}-{int(bound*1000)}mm.npz'
    buf = io.BytesIO()
    np.savez_compressed(buf, **arrays)
    atomic_bytes(folder/file, buf.getvalue())
    active = results['active']
    gain = active['unique']-max(results[k]['unique'] for k in ('fixed', 'random'))
    safe = all(not s['lost'] and not s['added'] for s in results.values())
    outside = all(active[k]['wrong_unique'] == 0 and active[k]['empty'] >= .90 for k in ('early', 'late'))
    return dict(seed=seed, split=split, bound=bound, file=file, results=results, gain=gain,
                passed=safe and outside and gain >= (.05 if bound == .01 else 0.))


def run(folder):
    configs = [(seed+i, split) for seed in (501, 511, 521)
               for i, split in enumerate(('confirm', 'extrapolate'))]
    states = np.vstack([initial({split: (key, 512)}) for key, split in configs])
    if len(np.unique(states, axis=0)) != len(states):
        raise ValueError('duplicate trajectories')
    native = generate(folder, states)
    rows = []
    for (key, split), tracks in zip(configs, np.split(native, len(configs))):
        rng = np.random.default_rng([key, 2])
        sampler = np.random.default_rng([key, 3])
        random = np.repeat([sampler.choice(POOL, 2, replace=False) for _ in tracks], 9, axis=0)
        for bound in (.001, .01):
            measured = tracks+rng.uniform(-bound, bound, (len(tracks), 1, 31))
            row = trial(folder, key, split, measured, bound, random)
            rows.append(row)
            print(key, bound, row['gain'], row['results']['active'], row['passed'])
    sources = ['scripts/study_wl2.py', 'scripts/study_noise.py', 'scripts/test_phase2.sh',
               'tests/world_tracks.cpp', 'native/world/history.hpp', 'genesis_lite/mechanisms.py',
               'genesis_lite/wl2.py', 'genesis_lite/uncertainty.py']
    report = dict(protocol='2d472b2', source='synthetic Gravity60', usage='offline only',
                  numpy=np.__version__, order=[*NAMES, 'early-', 'early+', 'late-', 'late+'],
                  prefix=PREFIX, pool=POOL, rows=rows, eligible=all(r['passed'] for r in rows),
                  sources={k: digest(Path(k)) for k in sources},
                  artifacts={p.name: digest(p) for p in folder.iterdir()})
    atomic_bytes(folder/'report.json', json.dumps(report, allow_nan=False, indent=2).encode())


if __name__ == '__main__':
    folder = Path(sys.argv[1])
    if sorted(p.name for p in folder.iterdir()) != ['tracks']:
        raise FileExistsError(folder)
    run(folder)
