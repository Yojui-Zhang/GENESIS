"""Evaluate blinded native WF3a trials. Only the evaluator has held-out results."""
import json
from pathlib import Path
import sys

import numpy as np

from genesis_lite.io import atomic_bytes, digest

POLICIES = ('fixed', 'random', 'active')
POOL = {200, 225, 240, 250, 260, 275, 290, 305, 317}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def score(rows, held, error):
    for row in rows:
        readings = {}
        for name in POLICIES:
            trace = row[name]
            loads = [s['load'] for s in trace]
            require(len(loads) == len(set(loads)) == 3 and loads[0] == 317
                    and set(loads) <= POOL, 'observation budget')
            for step in trace:
                s, y = step['load'], step['reading']
                require(abs(y-max(0, s-250)*50) <= error+1e-6, 'observation error')
                require(readings.setdefault(s, y) == y, 'unpaired measurements')
    stats = {}
    for name in POLICIES:
        trials = [r[name] for r in rows]
        box = np.array([[step['predictions'] for step in trial] for trial in trials])
        require(box.shape == (128, 3, 5, 2), 'prediction shape')
        parameters = {}
        for field, values, truth, eps in (
                ('predictions', box, held[:, 1], 1e-6),
                ('Y', np.array([[s['Y'] for s in t] for t in trials]), 250., 1e-6),
                ('H', np.array([[s['H'] for s in t] for t in trials]), 20., 1e-9)):
            low, high = values[..., 0], values[..., 1]
            require(np.isfinite(values).all() and (low <= high).all(), 'invalid bounds')
            require((low <= truth+eps).all() and (high >= truth-eps).all(), 'lost '+field)
            require((np.diff(low, axis=1) >= -eps).all() and
                    (np.diff(high, axis=1) <= eps).all(), 'expanding '+field)
            if field != 'predictions':
                require((high[:, 0]-low[:, 0] > eps).all(), 'false unique '+field)
                parameters[field+'_mean_width'] = float((high-low)[:, -1].mean())
        width = box[..., 1]-box[..., 0]
        mae = abs(box.mean(-1)-held[:, 1])
        stats[name] = dict(**parameters, width_um=width.mean(axis=(0, 2)).tolist(),
                           mae_um=mae.mean(axis=(0, 2)).tolist(),
                           final_by_load_um=np.stack([width[:, -1].mean(0), mae[:, -1].mean(0)], 1).tolist())
    passed = all(stats['active']['width_um'][-1] <= .9*stats[k]['width_um'][-1]
                 and stats['active']['mae_um'][-1] <= stats[k]['mae_um'][-1]
                 for k in ('fixed', 'random'))
    return stats, passed


def run(folder):
    raw = json.loads((folder/'traces.json').read_text())
    held = np.array(raw['held'])
    require(held.shape == (5, 2) and held[:, 0].tolist() == [235, 255, 270, 300, 312]
            and POOL.isdisjoint(held[:, 0]), 'invalid holdout')
    require(len(raw['rows']) == 768, 'missing trials')
    groups = []
    for seed in (1201, 1211, 1221):
        for error in (10, 50):
            rows = [r for r in raw['rows'] if r['seed'] == seed and r['error'] == error]
            require([r['repeat'] for r in rows] == list(range(128)), 'invalid replicates')
            stats, passed = score(rows, held, error)
            groups.append(dict(seed=seed, error_um=error, stats=stats, passed=passed))
            print(seed, error, passed, {k: (s['width_um'][-1], s['mae_um'][-1]) for k,s in stats.items()})
    sources = ['native/world/axial_inverse.hpp', 'native/world/axial.hpp', 'tests/world_loads.cpp',
               'scripts/study_loads.py', 'scripts/test_phase2_loads.sh', 'native/world/bore.hpp']
    report = dict(protocol='e40a146', source='WF3a synthetic', usage='offline only',
                  held=raw['held'], groups=groups, eligible=all(g['passed'] for g in groups),
                  sources={p: digest(Path(p)) for p in sources},
                  artifacts={p.name: digest(p) for p in folder.iterdir()})
    atomic_bytes(folder/'report.json', json.dumps(report, allow_nan=False, indent=2).encode())


if __name__ == '__main__':
    folder = Path(sys.argv[1])
    if (folder/'report.json').exists():
        raise FileExistsError(folder)
    run(folder)
