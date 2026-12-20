"""Phase 4 paired updates vs independent initial states, offline Gravity60 only."""
from pathlib import Path
import resource
import sys

import numpy as np
import torch

from genesis_lite.io import digest, save_checkpoint
from scripts.study_scale import (acceptable, evaluate, generate, initial, initialize,
                                 prepare, update, write)

SEEDS = (4201, 4211, 4221)
SIZES = (1024, 4096)
STEPS = (256, 1024)
PRIMARY = ('validation_known', 'confirm_known')
TRANSFER = ('confirm_early', 'extrapolate_known')


def paired_batches(seed, size):
    indices = torch.randint(5*SIZES[-1], (STEPS[-1], 64),
                            generator=torch.Generator().manual_seed(seed))
    return indices % (size*5)


def contrast(low, high):
    ratios = {k: float(high[k]['mae']/low[k]['mae']) for k in PRIMARY+TRANSFER}
    return dict(ratios=ratios, passed=all(ratios[k] <= .90 for k in PRIMARY)
                and all(ratios[k] <= 1.05 for k in TRANSFER))


def decide(rows):
    grid = {(r['seed'], r['size'], r['steps']): r['metrics'] for r in rows}
    if len(grid) != len(rows) or set(grid) != {(s, n, t) for s in SEEDS for n in SIZES for t in STEPS}:
        raise ValueError('incomplete or duplicated grid')
    pairs, candidate = [], []
    for s in SEEDS:
        for axis, levels in [('updates', SIZES), ('data', STEPS)]:
            for level in levels:
                keys = [(s, level, t) for t in STEPS] if axis == 'updates' else [
                    (s, n, level) for n in SIZES]
                pairs.append(dict(seed=s, axis=axis, fixed=level,
                                  **contrast(*(grid[key] for key in keys))))
        end = grid[s, SIZES[-1], STEPS[-1]]
        for name in ('confirm_known', *TRANSFER):
            candidate.append(dict(seed=s, split=name, passed=bool(acceptable(end[name]))))
    return dict(pairs=pairs, checks=candidate, candidate=all(c['passed'] for c in candidate),
                stable={a: all(p['passed'] for p in pairs if p['axis'] == a) for a in ('updates', 'data')})


@torch.no_grad()
def train_error(model, train):
    x, y = train
    pred = torch.cat([model(part)[:, -1, 1] for part in x.split(256)])
    return float(abs(pred-y[:, 0]).mean())


def experiment(folder, seed, tracks, split, size):
    # Reuse the full test suffix even when the training prefix is shortened.
    subset = np.concatenate((tracks[:size], tracks[SIZES[-1]:]))
    train, tests, linear = prepare(subset, dict(split, train=(seed, size)))
    model, optimizer, count = initialize(seed, 128)
    batches = paired_batches(seed, size)
    previous, seconds = 0, 0.
    for end in STEPS:
        seconds += update(model, optimizer, train, batches[previous:end])
        previous = end
        path = folder/f'{seed}-{size}-{end}.pt'
        save_checkpoint(model.state_dict(), path)
        metrics = evaluate(model, tests)
        replay, _, _ = initialize(seed, 128)
        replay.load_state_dict(torch.load(path, weights_only=True))
        repeat = evaluate(replay, {k: tests[k] for k in ('confirm_known', 'confirm_early')})
        delta = max(abs(metrics[k]['mae']-v['mae']) for k, v in repeat.items())
        if delta > 1e-10:
            raise ValueError('replay drift')
        seen = batches[:end].numpy()
        yield dict(seed=seed, size=size, steps=end, parameters=count, linear=linear,
                   train_s=seconds, train_mae=train_error(model, train), replay_delta=delta,
                   states_seen=np.unique(seen//5).size, branches_seen=np.unique(seen).size,
                   metrics=metrics)


def run(folder):
    if {p.name for p in folder.iterdir()} != {'tracks'}:
        raise ValueError('fresh tracks directory required')
    torch.use_deterministic_algorithms(True)
    splits = {s: dict(train=(s, SIZES[-1]), validation=(s+1, 512), extrapolate=(s+2, 512),
                      confirm=(s+3, 512)) for s in SEEDS}
    states = {s: initial(split) for s, split in splits.items()}
    all_states = np.vstack(list(states.values()))
    if len(np.unique(all_states, axis=0)) != len(all_states):
        raise ValueError('repeated trajectory')
    rows = []
    for s in SEEDS:
        tracks = generate(folder, s, states[s])
        for n in SIZES:
            for row in experiment(folder, s, tracks, splits[s], n):
                rows.append(row)
                write(folder/f"{s}-{n}-{row['steps']}.json", row)
                print(s, n, row['steps'], flush=True)
    decision = decide(rows)
    paths = ['scripts/study_budgets.py', 'scripts/study_scale.py', 'scripts/test_phase4.sh',
             'scripts/study_mechanisms.py', 'scripts/study_noise.py', 'genesis_lite/capacity.py',
             'genesis_lite/mechanisms.py', 'genesis_lite/uncertainty.py', 'tests/world_tracks.cpp',
             'native/world/history.hpp']
    report = dict(protocol='7b29aa7', source='Gravity60 synthetic, offline only', width=128,
                  torch=torch.__version__, numpy=np.__version__, retries=0, splits=splits,
                  rss_kib=resource.getrusage(0).ru_maxrss, rows=rows, **decision,
                  sources={p: digest(Path(p)) for p in paths},
                  artifacts={p.name: digest(p) for p in folder.iterdir()})
    write(folder/'report.json', report)
    print(report['stable'], report['candidate'])


if __name__ == '__main__':
    run(Path(sys.argv[1]))
