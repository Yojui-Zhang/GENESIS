"""WL3 offline trial. Score abstention on identical branches for all policies."""
import io
import json
from pathlib import Path
import subprocess
import sys

import numpy as np

from genesis_lite.io import atomic_bytes, digest
from genesis_lite.mechanisms import (ONSET_NAMES, candidates, classify_onsets, design,
                                     effects, onset_candidates)
from scripts.study_noise import TIMES, initial

STARTS = (10, 20, 12, 18)
ORDER = (*ONSET_NAMES[:5], *(f'step{s}@{k}' for k in STARTS for s in '-+'),
         'weak-', 'weak+', 'pulse-', 'pulse+')
GROUPS = dict(original=slice(0, 5), edges=slice(5, 9), interior=slice(9, 13),
              weak=slice(13, 15), pulse=slice(15, 17))


def generate(folder, states):
    stream = io.StringIO()
    np.savetxt(stream, states, header=str(len(states)), comments='')
    raw = subprocess.run([folder/'tracks', '--onset'], input=stream.getvalue().encode(),
                         stdout=subprocess.PIPE, check=True).stdout
    atomic_bytes(folder/'tracks.txt', raw)
    native = np.loadtxt(io.BytesIO(raw)).reshape(len(states), len(ORDER), len(TIMES))
    shifted = [2*np.maximum(TIMES-k/60, 0.)**2 for k in STARTS]
    shifted.extend([1.5*np.maximum(TIMES-.25, 0.)**2, shifted[0]-shifted[1]])
    offsets = np.vstack([effects(TIMES), *(v for z in shifted for v in (-z, z))])
    expected = (states @ design(TIMES).T)[:, None, :]+offsets
    np.testing.assert_allclose(native, expected, atol=1e-12, rtol=0)
    return native


def scores(keep):
    full, coarse = classify_onsets(keep)
    answer = full.reshape(-1, len(ORDER))
    partial = coarse.reshape(answer.shape)
    truth = np.array([ONSET_NAMES.index(k) if k in ONSET_NAMES else -3 for k in ORDER])
    kind = np.where(truth >= 3, 3+(truth-3)%2, truth)
    result = {}
    for group, ids in GROUPS.items():
        pred = answer[:, ids]
        correct = pred == truth[ids]
        n = pred.size
        result[group] = dict(n=n, correct=int(correct.sum()),
                             wrong=int(((pred >= 0) & ~correct).sum()),
                             empty=int((pred == -2).sum()), multiple=int((pred == -1).sum()),
                             partial_only=int(((pred == -1) & (partial[:, ids] == kind[ids])).sum()))
    return result


def trial(folder, key, split, bound, tracks):
    x = tracks.reshape(-1, len(TIMES))
    keep = np.vstack([onset_candidates(TIMES, batch, bound) for batch in np.array_split(x, 16)])
    fixed = np.zeros_like(keep)
    fixed[:, :5] = candidates(TIMES, x, bound)[0]
    np.testing.assert_array_equal(fixed[:, :5], keep[:, :5])
    results = dict(fixed=scores(fixed), variable=scores(keep))
    results['abstain'] = {k: dict(n=v['n'], correct=0, wrong=0, abstained=v['n'])
                          for k, v in results['variable'].items()}
    inside = [ONSET_NAMES.index(k) for k in ORDER if k in ONSET_NAMES]
    rows = keep.reshape(len(tracks), len(ORDER), -1)
    lost = int((~rows[:, np.arange(len(inside)), inside]).sum())
    variable = results['variable']
    threshold = .9 if bound == .001 else .25
    passed = (not lost and not any(v['wrong'] for v in variable.values())
              and all(variable[k]['empty'] >= .9*variable[k]['n'] for k in ('weak', 'pulse'))
              and all(variable[k]['correct'] >= threshold*variable[k]['n']
                      for k in ('original', 'edges', 'interior'))
              and variable['original']['correct'] >= results['fixed']['original']['correct']
              -.05*variable['original']['n'])
    file = f'{key}-{int(bound*1000)}mm.npz'
    buf = io.BytesIO()
    np.savez_compressed(buf, fixed=fixed, variable=keep)
    atomic_bytes(folder/file, buf.getvalue())
    return dict(seed=key, split=split, bound=bound, file=file, lost=lost,
                results=results, passed=passed)


def run(folder):
    configs = [(seed+i, split) for seed in (601, 611, 621)
               for i, split in enumerate(('confirm', 'extrapolate'))]
    states = np.vstack([initial({split: (key, 512)}) for key, split in configs])
    if len(np.unique(states, axis=0)) != len(states):
        raise ValueError('duplicate trajectories')
    native = generate(folder, states)
    rows = []
    for (key, split), tracks in zip(configs, np.split(native, len(configs))):
        rng = np.random.default_rng([key, 2])
        for bound in (.001, .01):
            measured = tracks+rng.uniform(-bound, bound, (len(tracks), 1, len(TIMES)))
            row = trial(folder, key, split, bound, measured)
            rows.append(row)
            print(key, bound, row['passed'], row['lost'], row['results']['variable'])
    sources = ['scripts/study_onset.py', 'scripts/study_noise.py', 'scripts/test_phase2.sh',
               'tests/world_tracks.cpp', 'native/world/history.hpp', 'genesis_lite/mechanisms.py',
               'genesis_lite/uncertainty.py']
    report = dict(protocol='ff18a8b', source='synthetic Gravity60', usage='offline only',
                  numpy=np.__version__, order=ORDER, hypotheses=ONSET_NAMES, times_s=TIMES.tolist(),
                  rows=rows, eligible=all(r['passed'] for r in rows),
                  sources={k: digest(Path(k)) for k in sources},
                  artifacts={p.name: digest(p) for p in folder.iterdir()})
    atomic_bytes(folder/'report.json', json.dumps(report, allow_nan=False, indent=2).encode())


if __name__ == '__main__':
    folder = Path(sys.argv[1])
    if sorted(p.name for p in folder.iterdir()) != ['tracks']:
        raise FileExistsError(folder)
    run(folder)
