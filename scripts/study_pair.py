"""Phase 2 offline paired inverse/forecast comparison on Gravity60."""
import io
import json
from pathlib import Path
import subprocess
import sys

import numpy as np

from genesis_lite.io import atomic_bytes, digest
from genesis_lite.shared_linear import fit_pair, predict_pair
from scripts.study_noise import batches, initial, MASKS, TIMES

SEEDS = (201, 211, 221)


def run(folder):
    rows, fits, trajectories = [], [], []
    for seed in SEEDS:
        splits = dict(train=(seed, 4096), confirm=(seed+1, 2048), extrapolate=(seed+2, 2048))
        states = initial(splits)
        trajectories.append(states)
        stream = io.StringIO()
        np.savetxt(stream, states, header=str(len(states)), comments='')
        raw = subprocess.run([folder/'tracks'], input=stream.getvalue().encode(),
                             stdout=subprocess.PIPE, check=True).stdout
        atomic_bytes(folder/f'{seed}.txt', raw)
        data = batches(np.loadtxt(io.BytesIO(raw)), splits)
        groups, labels = data['train']
        for key, (features, _, _) in groups.items():
            points, sigma = key
            indices = next(m for m in MASKS if len(m) == points)
            models, gradients = fit_pair(features[:, indices], labels)
            counts = {k: sum(a.size for a in v) for k, v in models.items()}
            config = dict(seed=seed, points=points, sigma_m=sigma)
            fits.append(dict(**config, times_s=TIMES[list(indices)].tolist(), parameters=counts,
                             gradients=gradients.tolist(),
                             weights={k: [a.tolist() for a in v] for k, v in models.items()}))
            for split in ('confirm', 'extrapolate'):
                tests, truth = data[split]
                inputs, analytic, _ = tests[key]
                outputs = {k: predict_pair(inputs[:, indices], v) for k, v in models.items()}
                outputs['analytic'] = analytic
                mae = {k: abs(v-truth).mean(0) for k, v in outputs.items()}
                limit = 1.05*np.minimum(mae['analytic'], mae['independent'])
                rows.append(dict(**config, split=split, passed=(mae['shared'] <= limit).tolist(),
                                 mae={k: v.tolist() for k, v in mae.items()}))
    all_states = np.vstack(trajectories)
    if len(np.unique(all_states, axis=0)) != len(all_states):
        raise ValueError('overlapping trajectories')
    summary = []
    for seed in SEEDS:
        for split in ('confirm', 'extrapolate'):
            group = [r for r in rows if r['seed'] == seed and r['split'] == split]
            means = {k: np.mean([r['mae'][k] for r in group], axis=0).tolist()
                     for k in group[0]['mae']}
            controls = all(means['shared'][1] <= .9*means[k][1] for k in ('stop', 'mismatch'))
            summary.append(dict(seed=seed, split=split, means=means, controls=controls,
                                passed=np.sum([r['passed'] for r in group], axis=0).tolist()))
    eligible = (all(min(f['gradients']) > 1e-8 and f['parameters']['shared'] <
                    f['parameters']['independent'] for f in fits)
                and all(s['controls'] and s['passed'] == [6, 6] for s in summary))
    paths = ['native/world/history.hpp', 'tests/world_tracks.cpp', 'scripts/study_noise.py',
             'scripts/study_pair.py', 'genesis_lite/shared_linear.py', 'genesis_lite/uncertainty.py',
             'scripts/test_phase2.sh']
    report = dict(protocol='b28be03', numpy=np.__version__, source='synthetic Gravity60',
                  usage='offline only', output_units=['m/s²', 'm'], fits=fits, rows=rows,
                  summary=summary, eligible=eligible,
                  unknowns=[
                      dict(quantity='g', unit='m/s²', evidence='ticks 0,30 only',
                           status='multiple solutions', needs='third distinct tick or initial velocity'),
                      dict(quantity='mass', unit='kg', evidence='free fall positions',
                           status='unobservable', needs='independent mass-sensitive measurement'),
                      dict(quantity='height at tick 60', unit='m', evidence='training trajectories',
                           status='candidate function only', needs='validation under changed forces')],
                  sources={p: digest(Path(p)) for p in paths},
                  artifacts={p.name: digest(p) for p in folder.iterdir()})
    atomic_bytes(folder/'report.json', json.dumps(report, allow_nan=False, indent=2).encode())
    print(summary, eligible)


if __name__ == '__main__':
    folder = Path(sys.argv[1])
    if sorted(p.name for p in folder.iterdir()) != ['tracks']:
        raise FileExistsError(folder)
    run(folder)
