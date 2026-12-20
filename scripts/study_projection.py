"""Phase 4 offline comparison of raw, projected and model-free T60 estimates."""
from pathlib import Path
import resource
import sys
from time import perf_counter

import numpy as np
import torch

from genesis_lite.capacity import build
from genesis_lite.io import digest
from genesis_lite.mechanisms import feasible_point, onset_intervals
from scripts import study_onset, study_timing
from scripts.study_bounds import GROUPS, IDS, PIN, frozen
from scripts.study_scale import TIMES, encode, initial, shape, write


def allowed(count, bound):
    return (count == 1) & (bound == .001)


def counts(n, bound):
    return dict(n=len(n), empty=int((n == 0).sum()), unique=int((n == 1).sum()),
                multiple=int((n > 1).sum()), answered=int(allowed(n, bound).sum()))


@torch.no_grad()
def decode(x, bound, model):
    start = perf_counter()
    lo, hi = onset_intervals(TIMES, x, bound)
    times = {'intervals': perf_counter()-start}
    outputs = {}
    if bound == .001:
        start = perf_counter()
        tokens, fixed, _ = encode(x)
        outputs['raw'] = fixed+torch.cat([model(b)[:, -1, 1] for b in tokens.split(256)]).numpy()
        times['raw'] = perf_counter()-start
        for key, target in [('projected', outputs['raw']), ('analytic', None)]:
            start = perf_counter()
            outputs[key] = feasible_point(lo, hi, target)
            times[key] = perf_counter()-start
    return lo, hi, outputs, times


def score(lo, hi, outputs, truth, bound):
    y = truth.ravel()
    ids = np.tile(IDS, len(truth))
    idx = np.arange(len(ids))
    if not ((lo[idx, ids] <= y+1e-9) & (y <= hi[idx, ids]+1e-9)).all():
        raise ArithmeticError('lost mechanism or truth')
    count = np.isfinite(lo).sum(axis=1)
    outside = {}
    for key, point in outputs.items():
        outside[key] = ~((lo-1e-9 <= point[:, None]) & (point[:, None] <= hi+1e-9)).any(axis=1)
        if not np.isfinite(point).all() or (key != 'raw' and outside[key].any()):
            raise ArithmeticError('invalid estimate')
    groups = {}
    for name, cols in GROUPS.items():
        rows = idx.reshape(truth.shape)[:, cols].ravel()
        group = counts(count[rows], bound)
        for tag, mask in [('all', count > 0), ('one', count == 1), ('many', count > 1)]:
            j = rows[mask[rows]]
            group[tag] = {}
            if len(j):
                for key, point in outputs.items():
                    error = abs(point[j]-y[j])
                    group[tag][key] = dict(mae=error.mean(), p95=np.quantile(error, .95),
                                           outside=int(outside[key][j].sum()))
        groups[name] = group
    return groups


def decide(rows):
    keys = {(s+200+i, b) for s in study_timing.SEEDS for i in (0, 1) for b in (.001, .01)}
    if len(rows) != len(keys) or {(r['seed'], r['bound']) for r in rows} != keys:
        raise ValueError('incomplete paired evaluation')
    checks = []
    for row in rows:
        if row['bound'] == .001:
            scores = {k: row['groups'][k]['all'] for k in GROUPS}
            late = scores['t20']
            p = late['projected']['mae']
            checks.append(dict(seed=row['seed'], local=bool(p <= .90*late['raw']['mae']),
                               gain=bool(p <= .95*late['analytic']['mae']),
                               retain=all(v['projected']['mae'] <= 1.05*v['analytic']['mae']
                                          for k, v in scores.items() if k != 't20')))
    safe = all(not row['controls'][k]['answered'] for row in rows for k in ('weak', 'pulse'))
    return dict(checks=checks, safe=safe, local=all(c['local'] for c in checks),
                neural_gain=safe and all(c['local'] and c['gain'] and c['retain'] for c in checks))


def run(folder, root):
    if {p.name for p in folder.iterdir()} != {'tracks'}:
        raise ValueError('fresh tracks directory required')
    report = frozen(root)
    splits = [(s, s+200+i, split) for s in study_timing.SEEDS
              for i, split in enumerate(('confirm', 'extrapolate'))]
    states = np.vstack([initial({split: (key, 256)}) for _, key, split in splits])
    previous = [initial({split: (key-100, 256)}) for _, key, split in splits]
    all_states = np.vstack([states, *previous, *(initial(v) for v in report['splits'].values())])
    if len(np.unique(all_states, axis=0)) != len(all_states):
        raise ValueError('trajectory overlap')
    native = study_timing.generate(folder, states)
    outside = study_onset.generate(folder, states)
    np.testing.assert_allclose(native[:, :13, :7], outside[:, :13], atol=1e-12, rtol=0)
    rows = []
    for i, (s, key, split) in enumerate(splits):
        model = build(shape(128))
        model.load_state_dict(torch.load(root/f'{s}-varied.pt', weights_only=True))
        model.eval()
        part = slice(i*256, (i+1)*256)
        rng = np.random.default_rng([key, 2])
        for bound in (.001, .01):
            noise = rng.uniform(-bound, bound, (256, 1, 7))
            # One blind pass. Only the scorer knows the four last branches are controls.
            observations = np.concatenate((native[part, :, :7], outside[part, 13:]), axis=1)
            x = (observations+noise).reshape(-1, 7)
            lo, hi, outputs, times = decode(x, bound, model)
            idx = np.arange(len(x)).reshape(256, 21)
            inside = idx[:, :17].ravel()
            n = np.isfinite(lo).sum(axis=1)
            controls = {k: counts(n[idx[:, cols].ravel()], bound)
                        for k, cols in [('weak', slice(17, 19)), ('pulse', slice(19, 21))]}
            y = native[part, :, 7]
            groups = score(lo[inside], hi[inside], {k: v[inside] for k, v in outputs.items()}, y, bound)
            file = f'{key}-{round(1000*bound)}.npz'
            np.savez_compressed(folder/file, x=x, truth=y, low=lo, high=hi, accepted=allowed(n, bound),
                                **outputs)
            rows.append(dict(seed=key, model=s, split=split, bound=bound, file=file,
                             groups=groups, controls=controls, seconds=times))
    decision = decide(rows)
    paths = ['scripts/study_projection.py', 'scripts/study_bounds.py', 'scripts/study_onset.py',
             'scripts/study_timing.py', 'scripts/study_scale.py', 'scripts/test_phase4.sh',
             'scripts/study_noise.py', 'genesis_lite/capacity.py', 'genesis_lite/mechanisms.py',
             'genesis_lite/uncertainty.py', 'tests/world_tracks.cpp', 'native/world/history.hpp']
    write(folder/'report.json', dict(protocol='c027902', frozen=PIN, rows=rows, **decision,
          usage='Gravity60 synthetic offline only', torch=torch.__version__, numpy=np.__version__,
          rss_kib=resource.getrusage(0).ru_maxrss, sources={p: digest(Path(p)) for p in paths},
          artifacts={p.name: digest(p) for p in folder.iterdir()}))
    print(decision)


if __name__ == '__main__':
    run(Path(sys.argv[1]), Path('workspace/phase4/dense-CEwFTP5J'))
