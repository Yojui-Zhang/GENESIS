"""Phase 2.2. Local sharing, nuisance shifts and paired counterfactuals."""
import io
import json
from pathlib import Path
import subprocess
import sys

import numpy as np

from genesis_lite.io import atomic_bytes, digest
from genesis_lite.local_effect import fit_effect, predict_effect, step_candidates
from genesis_lite.shared_linear import fit_pair, predict_pair
from scripts.study_noise import batches, initial, MASKS, TIMES


def evaluate(t, x, y, analytic, branches, models, references):
    outputs = {k: predict_effect(t, x, w) for k, w in models.items()}
    outputs.update({k: predict_pair(x, references[k]) for k in ('independent', 'shared')})
    outputs['analytic'] = analytic
    mae = {k: abs(v-y).mean(0) for k, v in outputs.items()}
    passed = mae['local'] <= 1.05*np.minimum(mae['analytic'], mae['separate'])
    local = outputs['local']
    shifted = predict_effect(t, x+5+3*t, models['local'])
    shift_error = abs(shifted-local-[0, 8]).max(0)
    known = np.hstack([step_candidates(local[:, 1], d) for d in (-4, 4)])
    hidden = step_candidates(local[:, 1])
    if hidden.shape != branches.shape or not np.array_equal(hidden, known):
        raise ValueError('missing or inconsistent alternatives')
    branch_error = abs((known-branches)-(local-y)[:, 1:]).max()
    gap_error = abs(np.diff(hidden, axis=1)-1).max()
    return dict(mae={k: v.tolist() for k, v in mae.items()}, passed=passed.tolist(),
                shift_error=shift_error.tolist(), branch_error=branch_error, gap_error=gap_error,
                hidden_pairs=len(hidden))


def run(folder):
    rows, fits, summaries, trajectories = [], [], [], []
    for seed in (301, 311, 321):
        splits = dict(train=(seed, 4096), confirm=(seed+1, 2048), extrapolate=(seed+2, 2048))
        states = initial(splits)
        trajectories.append(states)
        stream = io.StringIO()
        np.savetxt(stream, states, header=str(len(states)), comments='')
        raw = subprocess.run([folder/'tracks', '--branches'], input=stream.getvalue().encode(),
                             stdout=subprocess.PIPE, check=True).stdout
        atomic_bytes(folder/f'{seed}.txt', raw)
        native = np.loadtxt(io.BytesIO(raw))
        data = batches(native[:, :8], splits)
        groups, labels = data['train']
        for key, (features, _, _) in groups.items():
            points, sigma = key
            ids = next(m for m in MASKS if len(m) == points)
            t = TIMES[list(ids)]
            models, gradients = fit_effect(t, features[:, ids], labels)
            refs, _ = fit_pair(features[:, ids], labels)
            config = dict(seed=seed, points=points, sigma_m=sigma)
            fits.append(dict(**config, times_s=t.tolist(), gradients=gradients.tolist(),
                             parameters={k: w.size for k, w in models.items()},
                             weights={k: w.tolist() for k, w in models.items()}))
            start = len(labels)
            for split in ('confirm', 'extrapolate'):
                tests, truth = data[split]
                inputs, analytic, _ = tests[key]
                branches = native[start:start+len(truth), 8:]
                start += len(truth)
                rows.append(dict(**config, split=split, **evaluate(
                    t, inputs[:, ids], truth, analytic, branches, models, refs)))
        for split in ('confirm', 'extrapolate'):
            group = [r for r in rows if r['seed'] == seed and r['split'] == split]
            means = {k: np.mean([r['mae'][k] for r in group], axis=0).tolist()
                     for k in group[0]['mae']}
            controls = all(means['local'][1] <= .9*means[k][1] for k in ('stop', 'mismatch'))
            summaries.append(dict(seed=seed, split=split, means=means, controls=controls,
                                  passed=np.sum([r['passed'] for r in group], axis=0).tolist()))
    all_states = np.vstack(trajectories)
    if len(np.unique(all_states, axis=0)) != len(all_states):
        raise ValueError('overlapping trajectories')
    worst = max(max(*r['shift_error'], r['branch_error'], r['gap_error']) for r in rows)
    retain = (worst <= 1e-9 and all(all(r['passed']) for r in rows) and
              all(min(f['gradients']) > 1e-8 and f['parameters']['local'] <
                  f['parameters']['separate'] for f in fits))
    paths = ['native/world/history.hpp', 'tests/world_tracks.cpp', 'scripts/study_noise.py',
             'scripts/study_local_effect.py', 'genesis_lite/shared_linear.py', 'genesis_lite/local_effect.py',
             'genesis_lite/uncertainty.py', 'scripts/test_phase2.sh']
    report = dict(protocol='acebea0', numpy=np.__version__, source='synthetic Gravity60',
                  usage='offline only', output_units=['m/s²', 'm'], fits=fits, rows=rows,
                  unknown=dict(quantity='post-tick-30 acceleration change', candidates_m_s2=[-4, 4],
                               status='unidentifiable from prefix', needs='intervention record'),
                  summary=summaries, max_error=worst, compression=retain,
                  positive_transfer=retain and all(s['controls'] for s in summaries),
                  sources={p: digest(Path(p)) for p in paths},
                  artifacts={p.name: digest(p) for p in folder.iterdir()})
    atomic_bytes(folder/'report.json', json.dumps(report, allow_nan=False, indent=2).encode())
    print('compression', retain, 'transfer', report['positive_transfer'], 'max error', worst)
    for s in summaries:
        print(s['seed'], s['split'], s['passed'], s['controls'], s['means']['local'])


if __name__ == '__main__':
    folder = Path(sys.argv[1])
    if sorted(p.name for p in folder.iterdir()) != ['tracks']:
        raise FileExistsError(folder)
    run(folder)
