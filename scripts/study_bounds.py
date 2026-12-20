"""Offline timing ambiguity audit of frozen Phase 4 predictions."""
import json
from pathlib import Path
import resource
import sys

import numpy as np
from scipy.optimize import linprog
import torch

from genesis_lite.capacity import build
from genesis_lite.io import digest
from genesis_lite.mechanisms import ONSET_NAMES, onset_candidates, onset_intervals, onset_offsets
from scripts import study_onset, study_timing
from scripts.study_scale import TIMES, encode, initial, shape, write

PIN = '0696af9c5198fe8f87b661dfc9b0118f5435d6e7fd51dd4efe447af1df00039e'
GROUPS = {'original': slice(5), **{f't{t}': slice(5+2*i, 7+2*i)
                                 for i, t in enumerate(study_timing.TICKS)}}
IDS = np.array([*range(5), *(ONSET_NAMES.index(f'step{sign}@{tick}')
                             for tick in study_timing.TICKS for sign in '-+')])


def frozen(root):
    path = root/'report.json'
    if digest(path) != PIN:
        raise ValueError('unexpected timing report')
    report = json.loads(path.read_bytes())
    for s in study_timing.SEEDS:
        for label in ('single', 'varied'):
            name = f'{s}-{label}.pt'
            p = root/name
            if p.is_symlink() or p.stat().st_size > 4000000 or digest(p) != report['artifacts'][name]:
                raise ValueError('unexpected frozen model')
    return report


@torch.no_grad()
def predict(root, report, seed, x):
    tokens, fixed, residual = encode(x)
    weights = next(r['linear'] for r in report['rows'] if r['seed'] == seed and r['varied'])
    predictions = {'linear': fixed+residual @ weights}
    for label in ('single', 'varied'):
        model = build(shape(128))
        model.load_state_dict(torch.load(root/f'{seed}-{label}.pt', weights_only=True))
        model.eval()
        predictions[label] = torch.cat([model(b)[:, -1] for b in tokens.split(256)]).numpy()+fixed[:, None]
    if not all(np.isfinite(v).all() for v in predictions.values()):
        raise ValueError('non-finite prediction')
    return predictions


def reference(x, bound, column):
    # Independent primal LP; ordinary polynomial coefficients, all unrestricted.
    a = np.vander(TIMES, 3)
    y = x-onset_offsets(TIMES)[column]
    offset = onset_offsets(np.array([1.]))[column, 0]
    ends = []
    for sign in (1, -1):
        sol = linprog(sign*np.ones(3), np.vstack((a, -a)), np.r_[y+bound, bound-y],
                      bounds=(None, None), options={"threads": 1, "primal_feasibility_tolerance": 1e-10,
                                                    'dual_feasibility_tolerance': 1e-10})
        if not sol.success:
            raise ArithmeticError(sol.message)
        ends.append(sign*sol.fun+offset)
    return ends


def errors(low, high, y, pred):
    result = {}
    for name, values in pred.items():
        point = values if values.ndim == 1 else values[:, 1]
        gap = np.nanmin(np.maximum(0, np.maximum(low-point[:, None], point[:, None]-high)), axis=1)
        err = abs(point-y)
        if np.any(gap > err+1e-9):
            raise ArithmeticError('invalid lower bound')
        stats = dict(abs_sum=err.sum(), gap_sum=gap.sum(), outside=int((gap > 1e-9).sum()))
        if values.ndim == 2:
            l, m, h = values.T
            stats.update(covered=int(((l <= y) & (y <= h)).sum()),
                         crossed=int(((l > m) | (m > h)).sum()))
        result[name] = stats
    return result


def evaluate(x, truth, bound, pred):
    low, high = onset_intervals(TIMES, x, bound)
    count = np.isfinite(low).sum(1)
    ids = np.tile(IDS, len(truth))
    idx = np.arange(len(ids))
    y = truth.ravel()
    if not ((low[idx, ids] <= y+1e-9) & (high[idx, ids] >= y-1e-9)).all():
        raise ArithmeticError('lost mechanism or height')
    groups = {}
    for name, cols in GROUPS.items():
        rows = idx.reshape(truth.shape)[:, cols].ravel()
        delta = 0.
        for i in rows[:2]:
            ends = reference(x[i], bound, ids[i])
            delta = max(delta, abs(ends[0]-low[i, ids[i]]), abs(ends[1]-high[i, ids[i]]))
        if delta > 1e-8:
            raise ArithmeticError('LP disagreement')
        detail = {}
        for key, mask in [('all', count > 0), ('unique', count == 1), ('multiple', count > 1)]:
            j = rows[mask[rows]]
            entry = dict(n=len(j))
            if len(j):
                width = np.nanmax(high[j], axis=1)-np.nanmin(low[j], axis=1)
                entry.update(width_m=width.mean(), scores=errors(low[j], high[j], y[j],
                                                               {k: v[j] for k, v in pred.items()}))
            detail[key] = entry
        groups[name] = dict(lp_delta=delta, empty=0, **detail)
    return groups, low, high


def decide(rows):
    t20 = [r['groups']['t20'] for r in rows if r['bound'] == .001]
    if len(t20) != 6 or len(rows) != 12:
        raise ValueError('incomplete audit')
    scores = [g['all']['scores']['varied'] for g in t20]
    return dict(identified=all(g['unique']['n'] >= .9*g['all']['n'] for g in t20),
                model_gap=all(v['abs_sum'] > 0 and v['gap_sum'] >= .5*v['abs_sum'] for v in scores),
                rejection={str(b): all(c['unique'] == 0 and c['empty'] >= .9*c['n']
                                       for r in rows if r['bound'] == b for c in r['outside'].values())
                           for b in (.001, .01)})


def run(folder, root):
    if {p.name for p in folder.iterdir()} != {'tracks'}:
        raise ValueError('fresh tracks directory required')
    report = frozen(root)
    splits = [(s, s+100+i, split) for s in study_timing.SEEDS
              for i, split in enumerate(('confirm', 'extrapolate'))]
    states = np.vstack([initial({split: (key, 256)}) for _, key, split in splits])
    all_states = np.vstack([states, *(initial(split) for split in report['splits'].values())])
    if len(np.unique(all_states, axis=0)) != len(all_states):
        raise ValueError('trajectory overlap')
    native = study_timing.generate(folder, states)
    outside = study_onset.generate(folder, states)
    np.testing.assert_allclose(native[:, :13, :7], outside[:, :13], atol=1e-12, rtol=0)
    rows = []
    for i, (s, key, split) in enumerate(splits):
        part = slice(256*i, 256*(i+1))
        rng = np.random.default_rng([key, 2])
        for bound in (.001, .01):
            noise = rng.uniform(-bound, bound, (256, 1, 7))
            x = (native[part, :, :7]+noise).reshape(-1, 7)
            y = native[part, :, 7]
            pred = predict(root, report, s, x) if bound == .001 else {}
            groups, low, high = evaluate(x, y, bound, pred)
            controls = {}
            for label in ('weak', 'pulse'):
                obs = outside[part, study_onset.GROUPS[label]]+noise
                n = onset_candidates(TIMES, obs.reshape(-1, 7), bound).sum(1)
                controls[label] = dict(n=len(n), empty=int((n == 0).sum()), unique=int((n == 1).sum()),
                                       multiple=int((n > 1).sum()))
            file = f'{key}-{int(1000*bound)}.npz'
            np.savez_compressed(folder/file, x=x, truth=y, low=low, high=high, **pred)
            rows.append(dict(seed=key, model=s, split=split, bound=bound, file=file,
                             groups=groups, outside=controls))
    decision = decide(rows)
    paths = ['scripts/study_bounds.py', 'scripts/study_onset.py', 'scripts/study_timing.py',
             'scripts/study_scale.py', 'scripts/test_phase4.sh', 'scripts/study_noise.py',
             'genesis_lite/capacity.py', 'genesis_lite/mechanisms.py', 'genesis_lite/uncertainty.py',
             'tests/world_tracks.cpp', 'native/world/history.hpp']
    write(folder/'report.json', dict(protocol='290d832', frozen=PIN, rows=rows, **decision,
          usage='Gravity60 synthetic offline only', torch=torch.__version__, numpy=np.__version__,
          rss_kib=resource.getrusage(0).ru_maxrss, sources={p: digest(Path(p)) for p in paths},
          artifacts={p.name: digest(p) for p in folder.iterdir()}))
    print(decision)


if __name__ == '__main__':
    run(Path(sys.argv[1]), Path('workspace/phase4/dense-CEwFTP5J'))
