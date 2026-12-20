"""Paired intervention timing study. Only the training onset support changes."""
import io
from pathlib import Path
import resource
import subprocess
import sys

import numpy as np
import torch

from genesis_lite.io import atomic_bytes, digest, save_checkpoint
from genesis_lite.mechanisms import design, effects
from scripts.study_scale import (TIMES, acceptable, encode, evaluate, initial, initialize,
                                 update, write)

SEEDS = (4301, 4311, 4321)
TICKS = (10, 20, 12, 18, 13, 17)
GROUPS = {'original': slice(5), **{f't{t}': slice(5+2*i, 7+2*i)
                                 for i, t in enumerate(TICKS) if t not in (12, 18)}}


def generate(folder, states):
    stream = io.StringIO()
    np.savetxt(stream, states, header=str(len(states)), comments='')
    raw = subprocess.run([folder/'tracks', '--timing'], input=stream.getvalue().encode(),
                         stdout=subprocess.PIPE, check=True).stdout
    tracks = np.loadtxt(io.BytesIO(raw)).reshape(len(states), 17, 8)
    t = np.r_[TIMES, 1.]
    offsets = [sign*2*np.maximum(t-k/60, 0.)**2 for k in TICKS for sign in (-1, 1)]
    expected = (states @ design(t).T)[:, None, :]+np.vstack([effects(t), *offsets])
    np.testing.assert_allclose(tracks, expected, atol=1e-12, rtol=0, equal_nan=False)
    return tracks


def select_train(tracks, varied):
    train = tracks[:, :5].copy()
    if varied:
        for start, tick in ((0, 12), (2, 18)):
            col = 5+2*TICKS.index(tick)
            train[start::3, 3:] = tracks[start::3, col:col+2]
    return train


def prepare(tracks, splits, varied):
    tests = {}
    offset = 0
    for name, (key, count) in splits.items():
        part = tracks[offset:offset+count]
        offset += count
        noise = np.random.default_rng([key, 2]).uniform(-.001, .001, (count, 1, 7))
        groups = {'train': select_train(part, varied)} if name == 'train' else {
            label: part[:, cols] for label, cols in GROUPS.items()}
        for tag, group in groups.items():
            x, fixed, z = encode((group[:, :, :7]+noise).reshape(-1, 7))
            target = group[:, :, 7].reshape(-1)-fixed
            if tag == 'train':
                train = x, torch.tensor(target[:, None], dtype=torch.float32)
                weights = np.linalg.lstsq(z, target, rcond=None)[0]
            else:
                tests[name+'_'+tag] = (x, target, abs(target).mean(), abs(target-z@weights).mean())
    return train, tests, weights.tolist()


def fit(folder, seed, tracks, splits, varied):
    name = f"{seed}-{'varied' if varied else 'single'}"
    train, tests, weights = prepare(tracks, splits, varied)
    model, optimizer, count = initialize(seed, 128)
    batches = torch.randint(len(train[0]), (1024, 64), generator=torch.Generator().manual_seed(seed))
    seconds = update(model, optimizer, train, batches)
    path = folder/(name+'.pt')
    save_checkpoint(model.state_dict(), path)
    predictions = {}
    metrics = evaluate(model, tests, predictions)
    stream = io.BytesIO()
    np.savez(stream, **predictions)
    atomic_bytes(folder/(name+'.npz'), stream.getvalue())
    replay, _, _ = initialize(seed, 128)
    replay.load_state_dict(torch.load(path, weights_only=True))
    repeat = evaluate(replay, {k: v for k, v in tests.items() if k.startswith('confirm_')})
    delta = max(abs(metrics[k]['mae']-v['mae']) for k, v in repeat.items())
    if delta > 1e-10:
        raise ValueError('replay drift')
    row = dict(seed=seed, varied=varied, linear=weights, parameters=count, train_s=seconds,
               replay_delta=delta, metrics=metrics)
    write(folder/(name+'.json'), row)
    print(name, flush=True)
    return row


def decide(rows):
    grid = {(r['seed'], r['varied']): r['metrics'] for r in rows}
    if len(grid) != len(rows) or set(grid) != {(s, v) for s in SEEDS for v in (False, True)}:
        raise ValueError('unpaired runs')
    results = []
    for s in SEEDS:
        a, b = grid[s, False], grid[s, True]
        ratios = {k: b[k]['mae']/a[k]['mae'] for k in b}
        retain = all(ratios[p+'_original'] <= 1.05 for p in ('validation', 'confirm', 'extrapolate'))
        gains = {name: all(ratios[f'{p}_t{k}'] <= .9 for p in ('validation', 'confirm') for k in ticks)
                 for name, ticks in [('interpolation', (13, 17)), ('extrapolation', (10, 20))]}
        checks = {k: acceptable(b[k]) for k in ['extrapolate_original', *('confirm_'+g for g in GROUPS)]}
        results.append(dict(seed=s, ratios=ratios, retain=retain, checks=checks, **gains))
    stable = {g: all(r['retain'] and r[g] for r in results) for g in ('interpolation', 'extrapolation')}
    return dict(results=results, stable=stable, candidate=all(stable.values()) and
                all(all(r['checks'].values()) for r in results))


def run(folder):
    if {p.name for p in folder.iterdir()} != {'tracks'}:
        raise ValueError('fresh tracks directory required')
    torch.use_deterministic_algorithms(True)
    splits = {s: dict(train=(s, 1024), validation=(s+1, 512), extrapolate=(s+2, 512),
                      confirm=(s+3, 512)) for s in SEEDS}
    states = {s: initial(split) for s, split in splits.items()}
    all_states = np.vstack(list(states.values()))
    if len(np.unique(all_states, axis=0)) != len(all_states):
        raise ValueError('repeated trajectory')
    rows = []
    for s in SEEDS:
        tracks = generate(folder, states[s])
        np.save(folder/f'{s}.npy', tracks, allow_pickle=False)
        for varied in (False, True):
            rows.append(fit(folder, s, tracks, splits[s], varied))
    decision = decide(rows)
    paths = ['scripts/study_timing.py', 'scripts/study_scale.py', 'scripts/test_phase4.sh',
             'scripts/study_noise.py', 'genesis_lite/capacity.py', 'genesis_lite/mechanisms.py',
             'genesis_lite/uncertainty.py', 'tests/world_tracks.cpp', 'native/world/history.hpp']
    report = dict(protocol='f561c78', source='Gravity60 synthetic, offline only', width=128,
                  torch=torch.__version__, numpy=np.__version__, retries=0, splits=splits,
                  rss_kib=resource.getrusage(0).ru_maxrss, rows=rows, **decision,
                  sources={p: digest(Path(p)) for p in paths},
                  artifacts={p.name: digest(p) for p in folder.iterdir()})
    write(folder/'report.json', report)
    print(report['stable'], report['candidate'])


if __name__ == '__main__':
    run(Path(sys.argv[1]))
