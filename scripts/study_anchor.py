"""Offline pre-pairing event audit. No changes to the world or checkpoints."""
from dataclasses import asdict, replace
import io
import json
import os
from pathlib import Path
import sys

import numpy as np
import torch

from genesis_lite.evidence import fingerprint
from genesis_lite.io import atomic_bytes, digest
from genesis_lite.sensor_binding import (EventAnchor, Receipt, Witness, anchor_status,
                                         corroborate, verified_batch)
from scripts.study_binding import REFERENCE, SEEDS, frozen, infer
from scripts.study_corroborate import ROOTS, acquire
from scripts.study_fusion import LABELS
from scripts.study_noise import initial
from scripts.study_velocity import generate


def capture(schedule, p, v, w):
    if len(set(schedule)) != len(schedule):
        raise ValueError('duplicate scheduled event')
    return {k: EventAnchor.capture(k, a, b, c)
            for k, a, b, c in zip(schedule, p, v, w, strict=True)}


def paired(model, p, v, w):
    primary = [Receipt.capture(a, b) for a, b in zip(p, v, strict=True)]
    secondary = [Witness.capture(c) for c in w]
    flags, _, z, speed = verified_batch(primary, p, v)
    if not (flags == 'paired').all():
        raise ValueError('unexpected primary mismatch')
    supported = [corroborate(a, b, c, ROOTS) == 'supported'
                 for a, b, c in zip(v, w, secondary, strict=True)]
    prior, _ = infer(model, z, speed)
    return primary, secondary, np.where(supported, prior, -1)


def trial(folder, model, native, key, split):
    schedule = [(f'{split}-{key}-{i//17}', fingerprint([key, i]))
                for i in range(len(native)*17)]
    p, v, w, other = acquire(native, key, split)
    index = capture(schedule, p, v, w)
    atomic_bytes(folder/f'{key}.json', json.dumps([asdict(a) for a in index.values()]).encode())
    available = np.arange(len(schedule))//17 % 4 != 0
    partial = {k: index[k] for k, ok in zip(schedule, available) if ok}
    restored = {**partial, **{k: index[k] for k in schedule if k not in partial}}

    def swap(rows):
        return [replace(r, values=rows[j].values) for r, j in zip(rows, other)]

    wrong_v, wrong_w = swap(v), swap(w)
    poisoned = capture(schedule, p, wrong_v, wrong_w)
    truth = np.tile(LABELS, len(native))
    arrays, counts = {}, {}
    for velocity, witness, cases in (
        (v, w, dict(full=index, missing={}, partial=partial, restored=restored)),
        (wrong_v, wrong_w, dict(common=index, upstream=poisoned)),
    ):
        primary, secondary, prior = paired(model, p, velocity, witness)
        for name, ledger in cases.items():
            status = np.array([anchor_status(ledger, k, a, b)
                               for k, a, b in zip(schedule, primary, secondary, strict=True)])
            answer = np.where(status == 'matched', prior, -1)
            expected = dict(common='conflict', missing='unknown').get(name, 'matched')
            if name == 'partial':
                expected = np.where(available, 'matched', 'unknown')
            if not (status == expected).all():
                raise ValueError('unexpected audit state')
            valid = (truth >= 0) & (name not in ('common', 'upstream'))
            correct = (answer >= 0) & (answer == truth) & valid
            wrong = int(((answer >= 0) & ~correct).sum())
            lost = int(((prior == truth) & valid & (status == 'matched') & ~correct).sum())
            minimum = dict(full=.99, partial=.74, restored=.99).get(name, 0)
            passed = not wrong and not lost and correct.sum() >= minimum*(truth >= 0).sum()
            counts[name] = dict(prior=int((prior >= 0).sum()), correct=int(correct.sum()),
                                wrong=wrong, unknown=int((status == 'unknown').sum()),
                                conflict=int((status == 'conflict').sum()),
                                passed=bool(passed) if name != 'upstream' else None)
            arrays[name] = np.column_stack((prior, answer))
            arrays[name+'_status'] = status
    np.testing.assert_array_equal(arrays['full'], arrays['restored'])
    buf = io.BytesIO()
    np.savez_compressed(buf, **arrays)
    atomic_bytes(folder/f'{key}.npz', buf.getvalue())
    return dict(key=key, split=split, counts=counts)


def run(folder):
    torch.set_num_threads(2)
    root = Path(os.environ.get('GENESIS_FUSION_RUN', 'workspace/phase2/pair-8g9gpIiR'))
    models, errors = frozen(root)
    old = np.loadtxt(root/'tracks.txt').reshape(3, 512, 17, 31, 2)
    replay = [trial(folder, models[s], tracks[128*(i+1):128*(i+2)], s+i, split)
              for s, tracks in zip(SEEDS, old)
              for i, split in enumerate(('confirm', 'extrapolate'), 1)]
    if sum(row['counts']['common']['prior'] for row in replay) != errors['mismatch']:
        raise ValueError('common fault replay drift')
    configs = [(s, s+300+i, split) for s in SEEDS for i, split in enumerate(('confirm', 'extrapolate'))]
    states = np.vstack([initial({split: (key, 128)}) for _, key, split in configs])
    if len(np.unique(states, axis=0)) != len(states):
        raise ValueError('overlap')
    native = generate(folder, states)
    fresh = [trial(folder, models[s], tracks, key, split)
             for (s, key, split), tracks in zip(configs, np.split(native, len(configs)))]
    paths = ['scripts/study_anchor.py', 'scripts/study_corroborate.py', 'scripts/study_binding.py',
             'scripts/study_fusion.py', 'scripts/study_velocity.py', 'scripts/study_noise.py',
             'scripts/test_phase2.sh', 'tests/world_tracks.cpp', 'native/world/history.hpp',
             'genesis_lite/sensor_binding.py', 'genesis_lite/evidence.py', 'genesis_lite/fusion.py',
             'genesis_lite/mechanisms.py', 'genesis_lite/velocity.py', 'genesis_lite/uncertainty.py']
    report = dict(protocol='41c034a', reference=REFERENCE, usage='offline only', source='synthetic Gravity60',
                  torch=torch.__version__, numpy=np.__version__, replay=replay, fresh=fresh,
                  post_anchor_pass=all(c['passed'] for row in replay+fresh
                                       for k, c in row['counts'].items() if k != 'upstream'),
                  sources={p: digest(Path(p)) for p in paths},
                  artifacts={p.name: digest(p) for p in folder.iterdir()})
    atomic_bytes(folder/'report.json', json.dumps(report, allow_nan=False, indent=2).encode())
    print(report['post_anchor_pass'])


if __name__ == '__main__':
    folder = Path(sys.argv[1])
    if sorted(p.name for p in folder.iterdir()) != ['tracks']:
        raise FileExistsError(folder)
    run(folder)
