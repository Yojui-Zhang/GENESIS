"""Replay frozen WL4 models and audit post-acquisition pairing on new trajectories."""
from dataclasses import replace
import io
import json
import os
from pathlib import Path
import sys

import numpy as np
import torch

from genesis_lite.evidence import fingerprint
from genesis_lite.fusion import SensorPair, features, guard
from genesis_lite.io import atomic_bytes, digest
from genesis_lite.mechanisms import classify_onsets, onset_candidates
from genesis_lite.sensor_binding import Reading, Receipt, verified_batch
from genesis_lite.velocity import BASE, EXTRA, compatible
from scripts.study_fusion import LABELS, evaluate, observations
from scripts.study_noise import initial
from scripts.study_velocity import generate

REFERENCE = 'daf9c778c4cf92175c0a69ab6f9caf9162b985ec02e291343e56112868c4f765'
SEEDS = (801, 811, 821)


def frozen(root):
    if digest(root/'report.json') != REFERENCE:
        raise ValueError('wrong Phase 2.7 report')
    report = json.loads((root/'report.json').read_text())
    for name in ['tracks.txt', *(f'{s}-shared.pt' for s in SEEDS)]:
        if digest(root/name) != report['artifacts'][name]:
            raise ValueError(f'changed artifact {name}')
    old = np.loadtxt(root/'tracks.txt').reshape(3, 512, 17, 31, 2)
    errors = dict(missing=0, mismatch=0)
    models = {}
    for seed, tracks in zip(SEEDS, old):
        info = report['fits'][str(seed)]['shared']
        for i, split in enumerate(('confirm', 'extrapolate'), 1):
            batch = observations(tracks[128*(i+1):128*(i+2)], seed+i)
            scores = evaluate(root, info, batch)
            for name in errors:
                errors[name] += sum(g['wrong'] for g in scores[name].values())
        saved = torch.load(root/info['path'], map_location='cpu', weights_only=True)
        model = SensorPair('shared')
        model.load_state_dict(saved['weights'])
        models[seed] = model.eval(), saved['stats'][:2]
    if errors != dict(missing=823, mismatch=13):
        raise ValueError('baseline drift')
    return models, errors


@torch.no_grad()
def infer(bundle, p, v):
    model, (mean, std) = bundle
    x, _ = features(p, v)
    logits, _ = model((torch.tensor(x, dtype=torch.float32)-mean)/std)
    if not torch.isfinite(logits).all():
        raise ValueError('nonfinite logits')
    keep = (onset_candidates(np.asarray(BASE)/60, p, .01) if v is None
            else compatible(p, v, .01, .005, lag=0))
    return guard(logits.argmax(1).numpy(), classify_onsets(keep)[1]), keep


def trial(folder, model, native, key, split, source):
    n = len(native)
    p = (native[:, :, BASE, 1]+np.random.default_rng([key, 2]).uniform(-.01, .01, (n, 1, 7))).reshape(-1, 7)
    v = (native[:, :, EXTRA, 0]+np.random.default_rng([key, 3]).uniform(-.005, .005, (n, 1, 4))).reshape(-1, 4)
    positions, velocities, receipts = [], [], []
    for i, (z, speed) in enumerate(zip(p, v)):
        identity = source, f'{split}-{key}-{i//17}', fingerprint([source, key, i])
        pos = Reading(*identity, 'position', BASE, 'm', .01, tuple(z.tolist()))
        vel = Reading(*identity, 'velocity', EXTRA, 'm/s', .005, tuple(speed.tolist()))
        positions.append(pos)
        velocities.append(vel)
        receipts.append(Receipt.capture(pos, vel))
    manifest = [[r.position, r.velocity] for r in receipts]
    atomic_bytes(folder/f'{key}.json', json.dumps(manifest).encode())
    ids = np.arange(len(p)).reshape(n, 17)
    other = np.roll(ids, 1, axis=0).ravel()
    changed = np.roll(ids, 1, axis=1).ravel()
    swapped = [replace(r, values=velocities[j].values) for r, j in zip(velocities, other)]
    cases = dict(full=velocities, missing=[None]*len(p),
                 entity=[velocities[i] for i in other], event=[velocities[i] for i in changed],
                 unknown=[replace(r, source='') for r in velocities], substituted=swapped,
                 clock=[replace(r, ticks=tuple(t+1 for t in EXTRA)) for r in velocities],
                 upstream=swapped)
    old, _ = infer(model, p, v)
    missing, original_mask = infer(model, p, None)
    shifted, _ = infer(model, p, v[other])
    cross, _ = infer(model, p, v[changed])
    truth = np.tile(LABELS, n)
    arrays, counts = {}, {}
    for name, readings in cases.items():
        prior = dict(missing=missing, entity=shifted, event=cross,
                     substituted=shifted, upstream=shifted).get(name, old)
        registry = receipts
        if name == 'upstream':
            registry = [Receipt.capture(a, b) for a, b in zip(positions, readings)]
        flags, idx, z, speed = verified_batch(registry, positions, readings)
        answer = np.full(len(p), -1)
        if len(idx):
            answer[idx] = infer(model, z, speed)[0]
        if name == 'missing':
            mask = onset_candidates(np.asarray(BASE)/60, p[flags == 'unknown'], .01)
            np.testing.assert_array_equal(mask, original_mask)
            arrays['position_candidates'] = mask
        # With missing velocity even an in-library guess remains diagnostic.
        valid = (truth >= 0) & (name in ('full', 'missing'))
        before = (prior >= 0) & (prior == truth) & valid
        good = (answer >= 0) & (answer == truth) & valid
        wrong = (answer >= 0) & ~good
        if name == 'full':
            passed = (good.sum() >= .99*valid.sum() and not (before & ~good).any()
                      and not wrong.any() and len(idx) == len(p))
        else:
            passed = bool((flags == ('unknown' if name == 'missing' else 'reject')).all())
        counts[name] = dict(n=len(p), previous_answers=int((prior >= 0).sum()),
                            previous_wrong=int(((prior >= 0) & ~before).sum()),
                            paired=len(idx), correct=int(good.sum()), wrong=int(wrong.sum()),
                            passed=bool(passed) if name != 'upstream' else None)
        arrays[name] = np.column_stack((prior, answer, flags == 'paired', flags == 'unknown'))
    buf = io.BytesIO()
    np.savez_compressed(buf, **arrays)
    atomic_bytes(folder/f'{key}.npz', buf.getvalue())
    return dict(key=key, split=split, counts=counts)


def run(folder):
    torch.set_num_threads(2)
    root = Path(os.environ.get('GENESIS_FUSION_RUN', 'workspace/phase2/pair-8g9gpIiR'))
    models, errors = frozen(root)
    configs = [(seed, seed+100+i, split) for seed in SEEDS
               for i, split in enumerate(('confirm', 'extrapolate'))]
    states = np.vstack([initial({split: (key, 128)}) for _, key, split in configs])
    if len(np.unique(states, axis=0)) != len(states):
        raise ValueError('overlap')
    native = generate(folder, states)
    source = digest(folder/'tracks.txt')
    rows = [trial(folder, models[s], tracks, k, split, source)
            for (s, k, split), tracks in zip(configs, np.split(native, len(configs)))]
    paths = ['scripts/study_binding.py', 'scripts/study_fusion.py', 'scripts/study_velocity.py',
             'scripts/study_noise.py', 'scripts/test_phase2.sh', 'tests/world_tracks.cpp',
             'native/world/history.hpp', 'genesis_lite/sensor_binding.py', 'genesis_lite/evidence.py',
             'genesis_lite/fusion.py', 'genesis_lite/mechanisms.py', 'genesis_lite/velocity.py',
             'genesis_lite/uncertainty.py']
    report = dict(protocol='a2bcda1', reference=REFERENCE, replay=errors,
                  usage='offline only', source='synthetic Gravity60', rows=rows,
                  torch=torch.__version__, numpy=np.__version__,
                  post_capture_pass=all(c['passed'] for r in rows for k,c in r['counts'].items()
                                        if k != 'upstream'),
                  sources={p: digest(Path(p)) for p in paths},
                  artifacts={p.name: digest(p) for p in folder.iterdir()})
    atomic_bytes(folder/'report.json', json.dumps(report, allow_nan=False, indent=2).encode())
    print(errors, report['post_capture_pass'])
    for name in rows[0]['counts']:
        print(name, {k: sum(r['counts'][name][k] for r in rows)
                     for k in ('n', 'previous_answers', 'previous_wrong', 'paired', 'correct', 'wrong')})


if __name__ == '__main__':
    folder = Path(sys.argv[1])
    if sorted(p.name for p in folder.iterdir()) != ['tracks']:
        raise FileExistsError(folder)
    run(folder)
