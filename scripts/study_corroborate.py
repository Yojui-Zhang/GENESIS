"""WL0 paired acquisition checks, with a deliberately shared upstream fault."""
from collections import Counter
from dataclasses import replace
import io
import json
import os
from pathlib import Path
import sys

import numpy as np
import torch

from genesis_lite.evidence import fingerprint
from genesis_lite.io import atomic_bytes, digest
from genesis_lite.sensor_binding import Reading, Receipt, Witness, corroborate, verified_batch
from genesis_lite.velocity import BASE, EXTRA
from scripts.study_binding import REFERENCE, SEEDS, frozen, infer
from scripts.study_fusion import LABELS
from scripts.study_noise import initial
from scripts.study_velocity import generate

ROOTS = {'primary': {'A'}, 'secondary': {'B'}, 'renamed': {'A'}}


def acquire(native, key, split):
    n = len(native)
    z = native[:, :, BASE, 1]+np.random.default_rng([key, 2]).uniform(-.01, .01, (n, 1, 7))
    a, b = [(native[:, :, EXTRA, 0]+np.random.default_rng([key, j]).uniform(
        -.005, .005, (n, 1, 4))).reshape(-1, 4) for j in (3, 4)]
    other = np.roll(np.arange(len(a)).reshape(n, 17), 1, axis=0).ravel()
    positions, primary, secondary = [], [], []
    for i, values in enumerate(z.reshape(-1, 7)):
        identity = f'{split}-{key}-{i//17}', fingerprint([key, i])
        positions.append(Reading('primary', *identity, 'position', BASE, 'm', .01, tuple(values.tolist())))
        primary.append(Reading('primary', *identity, 'velocity', EXTRA, 'm/s', .005, tuple(a[i].tolist())))
        secondary.append(Reading('secondary', *identity, 'velocity', EXTRA, 'm/s', .005, tuple(b[i].tolist())))

    return positions, primary, secondary, other


def trial(folder, model, native, key, split):
    positions, primary, secondary, other = acquire(native, key, split)
    n = len(native)

    def misbind(rows):
        return [replace(r, values=rows[j].values) for r, j in zip(rows, other)]

    # Cache the baseline for each primary pairing. Witness evidence never enters
    # the model. Its only role is to withhold uncorroborated classifications.
    shifted = misbind(primary)
    arrays, counts = {}, {}
    truth = np.tile(LABELS, n)
    for readings, cases in (
        (primary, dict(full=secondary, missing=[None]*len(primary),
                       copy=[replace(r, source='renamed') for r in primary],
                       unknown=[replace(r, source='unregistered') for r in secondary],
                       conflict=[replace(r, values=(r.values[0]+.03, *r.values[1:])) for r in secondary])),
        (shifted, dict(upstream=secondary, common=misbind(secondary))),
    ):
        receipts = [Receipt.capture(p, v) for p, v in zip(positions, readings)]
        flags, _, p, v = verified_batch(receipts, positions, readings)
        if not (flags == 'paired').all():
            raise ValueError('baseline receipt mismatch')
        prior, _ = infer(model, p, v)
        for name, observations in cases.items():
            witnesses = [Witness.capture(w) if w is not None else None for w in observations]
            status = np.asarray([corroborate(r, w, ref, ROOTS)
                                 for r, w, ref in zip(readings, observations, witnesses, strict=True)])
            answer = np.where(status == 'supported', prior, -1)
            valid = (truth >= 0) & (name == 'full')
            good = valid & (answer == truth)
            lost = int((valid & (prior == truth) & ~good).sum())
            wrong = int(((answer >= 0) & ~good).sum())
            passed = wrong == 0 and not lost
            if name == 'full':
                passed = passed and good.sum() >= .99*valid.sum()
            counts[name] = dict(status=dict(Counter(status.tolist())), prior=int((prior >= 0).sum()),
                                correct=int(good.sum()), wrong=wrong, lost=lost,
                                passed=bool(passed) if name != 'common' else None)
            arrays[name] = np.column_stack((prior, answer))
            arrays[name+'_status'] = status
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
    if sum(row['counts']['upstream']['prior'] for row in replay) != errors['mismatch']:
        raise ValueError('upstream replay drift')
    configs = [(s, s+200+i, split) for s in SEEDS for i, split in enumerate(('confirm', 'extrapolate'))]
    states = np.vstack([initial({split: (key, 128)}) for _, key, split in configs])
    if len(np.unique(states, axis=0)) != len(states):
        raise ValueError('overlap')
    native = generate(folder, states)
    fresh = [trial(folder, models[s], tracks, key, split)
             for (s, key, split), tracks in zip(configs, np.split(native, len(configs)))]
    paths = ['scripts/study_corroborate.py', 'scripts/study_binding.py', 'scripts/study_fusion.py',
             'scripts/study_velocity.py', 'scripts/study_noise.py', 'scripts/test_phase2.sh',
             'tests/world_tracks.cpp', 'native/world/history.hpp', 'genesis_lite/sensor_binding.py',
             'genesis_lite/evidence.py', 'genesis_lite/fusion.py', 'genesis_lite/mechanisms.py',
             'genesis_lite/velocity.py', 'genesis_lite/uncertainty.py']
    rows = replay+fresh
    report = dict(protocol='0615be1', reference=REFERENCE, usage='offline only', source='synthetic Gravity60',
                  torch=torch.__version__, numpy=np.__version__, replay=replay, fresh=fresh,
                  roots={k: sorted(v) for k, v in ROOTS.items()},
                  single_fault_pass=all(c['passed'] for row in rows
                                        for k, c in row['counts'].items() if k != 'common'),
                  common_wrong=sum(r['counts']['common']['wrong'] for r in rows),
                  sources={p: digest(Path(p)) for p in paths},
                  artifacts={p.name: digest(p) for p in folder.iterdir()})
    atomic_bytes(folder/'report.json', json.dumps(report, allow_nan=False, indent=2).encode())
    print(report['single_fault_pass'], report['common_wrong'])


if __name__ == '__main__':
    folder = Path(sys.argv[1])
    if sorted(p.name for p in folder.iterdir()) != ['tracks']:
        raise FileExistsError(folder)
    run(folder)
