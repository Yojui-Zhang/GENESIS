"""WL4 paired observation and task ablations on synthetic Gravity60."""
import json
from pathlib import Path
import sys

import numpy as np
import torch
from torch.nn import functional as F

from genesis_lite.fusion import SensorPair, features, guard
from genesis_lite.io import atomic_bytes, digest, save_checkpoint
from genesis_lite.mechanisms import classify_onsets, onset_candidates
from genesis_lite.velocity import BASE, EXTRA, compatible
from scripts.study_noise import initial
from scripts.study_velocity import generate

MODES = ('independent', 'shared', 'stop', 'shift')
LABELS = [0, 1, 2, 3, 4]+[3, 4]*4+[-1]*4


def observations(native, seed, train=False):
    n = len(native)
    count = 9 if train else 17
    source = native[:, :count]
    p = source[:, :, BASE, 1]+np.random.default_rng([seed, 2]).uniform(-.01, .01, (n, 1, 7))
    v = source[:, :, EXTRA, 0]+np.random.default_rng([seed, 3]).uniform(-.005, .005, (n, 1, 4))
    z = p.reshape(-1, 7)
    speed = v.reshape(-1, 4)
    sensors = dict(full=speed, missing=None)
    if not train:
        sensors['mismatch'] = np.roll(v, 1, axis=0).reshape(-1, 4)
    views = {}
    for name, sensor in sensors.items():
        x, nominal = features(z, sensor)
        coarse = None
        if not train:
            keep = (onset_candidates(np.asarray(BASE)/60, z, .01) if sensor is None
                    else compatible(z, sensor, .01, .005, lag=0))
            coarse = classify_onsets(keep)[1]
        views[name] = x, nominal, coarse
    return views, np.tile(LABELS[:count], n), source[:, :, 30, 0].reshape(-1)


def fit(folder, seed, mode, dataset):
    views, labels, actual = dataset
    x = torch.tensor(np.vstack([a for a, _, _ in views.values()]), dtype=torch.float32)
    y = torch.tensor(np.tile(labels, 2), dtype=torch.long)
    residual = np.stack([actual-b for _, b, _ in views.values()])
    if mode == 'shift':
        residual = np.roll(residual.reshape(2, -1, 9), 1, axis=1)
    target = torch.tensor(residual.flatten(), dtype=torch.float32)
    xm, xs = x.mean(0), x.std(0).clamp_min(1e-6)
    ym, ys = target.mean(), target.std()
    x, target = (x-xm)/xs, (target-ym)/ys
    torch.manual_seed(seed)
    model = SensorPair(mode)
    opt = torch.optim.AdamW(model.parameters(), lr=.003)
    gradients = []
    for _ in range(30):
        for ids in torch.randperm(len(y)).split(256):
            opt.zero_grad(set_to_none=True)
            logits, speed = model(x[ids])
            losses = F.cross_entropy(logits, y[ids]), F.mse_loss(speed, target[ids])
            if not gradients:
                for loss in losses:
                    grads = torch.autograd.grad(loss, model.encoder.parameters(),
                                                retain_graph=True, allow_unused=True)
                    gradients.append(float(sum(g.square().sum() for g in grads if g is not None)**.5))
            total = sum(losses)
            if not torch.isfinite(total):
                raise ValueError('nonfinite loss')
            total.backward()
            opt.step()
    path = folder/f'{seed}-{mode}.pt'
    save_checkpoint(dict(weights=model.state_dict(), stats=(xm, xs, ym, ys), mode=mode), path)
    return dict(path=path.name, gradients=gradients, parameters=sum(p.numel() for p in model.parameters()))


@torch.no_grad()
def evaluate(folder, fit_info, dataset):
    saved = torch.load(folder/fit_info['path'], map_location='cpu', weights_only=True)
    model = SensorPair(saved['mode'])
    model.load_state_dict(saved['weights'])
    model.eval()
    xm, xs, ym, ys = saved['stats']
    views, labels, actual = dataset
    rows = {}
    index = np.arange(len(actual)) % 17
    for name, (x, nominal, coarse) in views.items():
        logits, speed = model((torch.tensor(x, dtype=torch.float32)-xm)/xs)
        if not torch.isfinite(logits).all() or not torch.isfinite(speed).all():
            raise ValueError('nonfinite output')
        pred = logits.argmax(1).numpy()
        error = abs(nominal+(speed*ys+ym).numpy()-actual)
        answer = guard(pred, coarse)
        rows[name] = {}
        for group, mask in [('seen', index < 9), ('new', (index >= 9) & (index < 13)),
                            ('outside', index >= 13)]:
            allowed = mask & (answer >= 0)
            valid = allowed & (labels == answer) & (name != 'mismatch')
            row = dict(n=int(mask.sum()), correct=int(valid.sum()), wrong=int((allowed & ~valid).sum()),
                       rejected=int((mask & (answer < 0)).sum()), empty=int((mask & (coarse == -2)).sum()),
                       analytic_unique=int((mask & (coarse >= 0)).sum()))
            if group != 'outside':
                row.update(accuracy=float((pred[mask] == labels[mask]).mean()),
                           mae=float(error[mask].mean()), baseline=float(abs(nominal-actual)[mask].mean()))
            rows[name][group] = row
    return rows


def decide(scores, gradients):
    shared = scores['shared']
    stable = all(shared[s][k]['accuracy'] >= scores['independent'][s][k]['accuracy']-.01
                 and shared[s][k]['mae'] <= 1.05*scores['independent'][s][k]['mae']
                 for s in ('full', 'missing') for k in ('seen', 'new'))
    controls = [scores[m]['full']['new'] for m in ('independent', 'stop', 'shift')]
    new = shared['full']['new']
    gain = (new['accuracy'] >= max(c['accuracy'] for c in controls)+.02
            or new['mae'] <= .9*min(c['mae'] for c in controls))
    safe = all(not r['wrong'] for group in shared.values() for r in group.values())
    return dict(stable=stable, gain=gain, safe=safe,
                passed=stable and gain and safe and min(gradients) > 1e-8)


def run(folder):
    torch.set_num_threads(2)
    seeds = (801, 811, 821)
    splits = ('train', 'confirm', 'extrapolate')
    states = np.vstack([initial({s: (seed+i, n) for i, (s, n) in enumerate(zip(splits, (256,128,128)))})
                        for seed in seeds])
    if len(np.unique(states, axis=0)) != len(states):
        raise ValueError('overlap')
    native = generate(folder, states)
    fits, results = {}, []
    for seed, tracks in zip(seeds, np.split(native, 3)):
        train = observations(tracks[:256], seed, train=True)
        fits[seed] = {mode: fit(folder, seed, mode, train) for mode in MODES}
    for seed, tracks in zip(seeds, np.split(native, 3)):
        for i, split in enumerate(splits[1:], 1):
            dataset = observations(tracks[128*(i+1):128*(i+2)], seed+i)
            scores = {m: evaluate(folder, info, dataset) for m, info in fits[seed].items()}
            checks = decide(scores, fits[seed]['shared']['gradients'])
            results.append(dict(seed=seed, split=split, scores=scores, checks=checks))
            print(seed, split, checks)
    paths = ['scripts/study_fusion.py', 'scripts/study_velocity.py', 'scripts/study_noise.py',
             'scripts/test_phase2.sh', 'tests/world_tracks.cpp', 'native/world/history.hpp',
             'genesis_lite/mechanisms.py', 'genesis_lite/velocity.py', 'genesis_lite/fusion.py',
             'genesis_lite/uncertainty.py']
    report = dict(protocol='ffdfe0a', source='synthetic Gravity60', usage='offline only',
                  torch=torch.__version__, numpy=np.__version__, fits=fits, results=results,
                  eligible=all(r['checks']['passed'] for r in results),
                  sources={p: digest(Path(p)) for p in paths},
                  artifacts={p.name: digest(p) for p in folder.iterdir()})
    atomic_bytes(folder/'report.json', json.dumps(report, allow_nan=False, indent=2).encode())


if __name__ == '__main__':
    folder = Path(sys.argv[1])
    if sorted(p.name for p in folder.iterdir()) != ['tracks']:
        raise FileExistsError(folder)
    run(folder)
