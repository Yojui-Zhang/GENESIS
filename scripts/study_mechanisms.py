"""WL3. Hidden intervention family, additional observations and negative controls."""
import io
import json
from pathlib import Path
import subprocess
import sys

import numpy as np

from genesis_lite.io import atomic_bytes, digest
from genesis_lite.mechanisms import NAMES, candidates, design, effects, residual_features
from scripts.study_noise import TIMES, initial

PREFIX = [0, 1, 2, 3, 6]


def generate(folder, seed, states):
    stream = io.StringIO()
    np.savetxt(stream, states, header=str(len(states)), comments='')
    raw = subprocess.run([folder/'tracks', '--mechanisms'], input=stream.getvalue().encode(),
                         stdout=subprocess.PIPE, check=True).stdout
    atomic_bytes(folder/f'{seed}.txt', raw)
    native = np.loadtxt(io.BytesIO(raw)).reshape(len(states), 7, 8)
    t = np.r_[TIMES, 1.]
    early = 2*np.maximum(t-10/60, 0.)**2
    expected = (states @ design(t).T)[:, None, :]+np.vstack((effects(t), -early, early))
    np.testing.assert_allclose(native, expected, atol=1e-12, rtol=0)
    return native


def evaluate(x, y, bound, weights):
    before, prior = candidates(TIMES[PREFIX], x[:, PREFIX], bound)
    keep, forecast = candidates(TIMES, x, bound)
    fixed, residual = residual_features(TIMES, x)
    learned = fixed+residual @ weights
    labels = np.arange(len(y)) % 7
    inside = labels < len(NAMES)
    paired = (labels >= 1) & (labels <= 4)
    idx = np.flatnonzero(paired)
    pair = (labels[idx]-1) % 2+1
    gaps = abs(prior[idx, pair]-prior[idx, pair+2])
    ambiguity_errors = int(np.count_nonzero(~np.isclose(gaps, .75, atol=1e-10, rtol=0)))
    true_rows = np.flatnonzero(inside)
    lost = ~keep[true_rows, labels[inside]]
    unique = keep.sum(1) == 1
    incorrect = int((unique[inside] & lost).sum()+unique[~inside].sum())
    selected = inside & unique
    chosen = np.nansum(forecast[selected], axis=1)
    unique_mae = float(abs(chosen-y[selected]).mean()) if selected.any() else None
    coverage = float(unique[inside].mean())
    rejected = float((~keep[~inside].any(1)).mean())
    added = int((keep & ~before).sum())
    errors = {}
    for name, mask in (('inside', inside), ('none', labels == 0), ('outside', ~inside)):
        errors[name] = [float(abs(pred[mask]-y[mask]).mean()) for pred in (fixed, learned)]
    baseline, model = errors['inside']
    no_action, changed = errors['none']
    result = dict(lost=int(lost.sum()), wrong_unique=incorrect, added=added,
                  ambiguity_errors=ambiguity_errors, before_unique=float((before[inside].sum(1)==1).mean()),
                  unique=coverage, unique_n=int(selected.sum()), unique_mae=unique_mae,
                  outside_empty=rejected, outside_accepted=int(keep[~inside].any(1).sum()),
                  mae_m=errors, residual_pass=model <= .8*baseline and changed <= 1.05*no_action,
                  library_pass=not (lost.any() or incorrect or added or ambiguity_errors)
                  and coverage >= .9 and rejected >= .9)
    return result, dict(before=before, keep=keep, forecast=forecast, fixed=fixed, learned=learned)


def run(folder):
    rows, fits, all_states = [], [], []
    for seed in (401, 411, 421):
        splits = dict(train=(seed, 1024), confirm=(seed+1, 512), extrapolate=(seed+2, 512))
        states = initial(splits)
        all_states.append(states)
        native = generate(folder, seed, states)
        start = 0
        models = {}
        for split, (key, n) in splits.items():
            rng = np.random.default_rng([key, 2])
            tracks = native[start:start+n, :5 if split == 'train' else 7]
            start += n
            for bound in (.001, .01):
                noise = rng.uniform(-bound, bound, (n, 1, 7))
                x = (tracks[:, :, :7]+noise).reshape(-1, 7)
                y = tracks[:, :, -1].reshape(-1)
                if split == 'train':
                    fixed, residual = residual_features(TIMES, x)
                    w, _, rank, _ = np.linalg.lstsq(residual, y-fixed, rcond=None)
                    if rank != 4:
                        raise ValueError('rank loss')
                    models[bound] = w
                    fits.append(dict(seed=seed, bound=bound, weights=w.tolist()))
                    continue
                metrics, arrays = evaluate(x, y, bound, models[bound])
                buf = io.BytesIO()
                np.savez_compressed(buf, **arrays)
                file = f'{seed}-{split}-{int(bound*1000)}mm.npz'
                atomic_bytes(folder/file, buf.getvalue())
                rows.append(dict(seed=seed, split=split, bound=bound, file=file, **metrics))
                print(seed, split, bound, metrics)
    states = np.vstack(all_states)
    if len(np.unique(states, axis=0)) != len(states):
        raise ValueError('shared trajectory')
    sources = ['scripts/study_mechanisms.py', 'scripts/study_noise.py', 'scripts/test_phase2.sh',
               'tests/world_tracks.cpp', 'native/world/history.hpp', 'genesis_lite/mechanisms.py',
               'genesis_lite/uncertainty.py']
    report = dict(protocol='bd82bae', source='synthetic Gravity60', usage='offline only',
                  numpy=np.__version__, order=[*NAMES, 'early-', 'early+'], mae_order=['fixed', 'learned'],
                  fits=fits, rows=rows, library_pass=all(r['library_pass'] for r in rows),
                  residual_pass=all(r['residual_pass'] for r in rows),
                  sources={k: digest(Path(k)) for k in sources},
                  artifacts={p.name: digest(p) for p in folder.iterdir()})
    atomic_bytes(folder/'report.json', json.dumps(report, allow_nan=False, indent=2).encode())


if __name__ == '__main__':
    folder = Path(sys.argv[1])
    if sorted(p.name for p in folder.iterdir()) != ['tracks']:
        raise FileExistsError(folder)
    run(folder)
