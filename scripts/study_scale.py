"""Offline Dense width extrapolation on native Gravity60 interventions."""
import json
from pathlib import Path
import resource
import sys
from time import perf_counter

import numpy as np
import torch

from genesis_lite.capacity import Shape, build
from genesis_lite.io import atomic_bytes, digest, save_checkpoint
from genesis_lite.mechanisms import design, residual_features
from scripts.study_mechanisms import generate
from scripts.study_noise import TIMES, initial

SEEDS = (4101, 4111, 4121)
WIDTHS = (16, 32, 64, 128)
Q = torch.tensor([.1, .5, .9])


def write(path, data):
    atomic_bytes(path, json.dumps(data, allow_nan=False, indent=2).encode())


def encode(x):
    # Project out the nuisance ballistic trajectory using visible samples only.
    basis = np.linalg.qr(design(TIMES), mode='complete')[0][:, 3:]
    fixed, residual = residual_features(TIMES, x)
    tokens = np.empty((len(x), 7, 8), dtype=np.float32)
    tokens[:, :, 0] = 100 * residual @ basis.T
    tokens[:, :, 1:] = np.eye(7)
    return torch.from_numpy(tokens), fixed, residual


def dataset(folder, seed, states, splits):
    tracks = generate(folder, seed, states)
    return prepare(tracks, splits)


def prepare(tracks, splits):
    offset, tests = 0, {}
    for name, (key, count) in splits.items():
        part = tracks[offset:offset+count]
        offset += count
        noise = np.random.default_rng([key, 2]).uniform(-.001, .001, (count, 1, 7))
        for tag, group in [('known', part[:, :5]), ('early', part[:, 5:])]:
            if name == 'train' and tag == 'early':
                continue
            x, fixed, z = encode((group[:, :, :7]+noise).reshape(-1, 7))
            target = group[:, :, 7].reshape(-1)-fixed
            if name == 'train':
                train = x, torch.tensor(target[:, None], dtype=torch.float32)
                weights = np.linalg.lstsq(z, target, rcond=None)[0]
            else:
                tests[name+'_'+tag] = (x, target, abs(target).mean(), abs(target-z@weights).mean())
    return train, tests, weights.tolist()


def measure(pred, target, fixed, linear):
    lo, mid, hi = pred.T
    if not np.isfinite(pred).all():
        raise ValueError('non-finite forecast')
    return dict(n=len(target), mae=abs(mid-target).mean(), fixed=fixed, linear=linear,
                coverage=((lo <= target) & (target <= hi)).mean(),
                crossing=((lo > mid) | (mid > hi)).mean())


def shape(width):
    spec = Shape(0, 2, width, 1)
    return Shape(spec.count(), 2, width, 1)


def initialize(seed, width):
    torch.manual_seed(seed)
    model = build(shape(width))
    count = sum(p.numel() for p in model.parameters())
    if count != shape(width).count():
        raise ValueError('parameter mismatch')
    optimizer = torch.optim.AdamW(model.parameters(), lr=.001)
    return model, optimizer, count


def update(model, optimizer, train, batches):
    model.train()
    x, y = train
    start = perf_counter()
    for batch in batches:
        error = y[batch]-model(x[batch])[:, -1]
        loss = torch.maximum(Q*error, (Q-1)*error).mean()
        if not torch.isfinite(loss):
            raise ValueError('non-finite loss')
        optimizer.zero_grad(set_to_none=True)
        loss.backward()
        optimizer.step()
    return perf_counter()-start


def evaluate(model, tests, predictions=None):
    model.eval()
    metrics = {}
    with torch.no_grad():
        for name, (x, target, fixed, linear) in tests.items():
            start = perf_counter()
            pred = torch.cat([model(b)[:, -1] for b in x.split(256)]).numpy()
            elapsed = perf_counter()-start
            if predictions is not None:
                predictions[name] = pred
            metrics[name] = dict(**measure(pred, target, fixed, linear), seconds=elapsed)
    return metrics


def fit(folder, seed, width, train, tests):
    model, optimizer, count = initialize(seed, width)
    batches = torch.randint(len(train[0]), (256, 64), generator=torch.Generator().manual_seed(seed))
    seconds = update(model, optimizer, train, batches)
    path = folder/f'{seed}-{width}.pt'
    save_checkpoint(model.state_dict(), path)
    model.load_state_dict(torch.load(path, weights_only=True))
    metrics = evaluate(model, tests)
    return dict(seed=seed, width=width, parameters=count, train_s=seconds, metrics=metrics)


def forecast(points):
    if len(points) != 3 or min(points) <= 0 or not np.isfinite(points).all():
        raise ValueError('expected three positive calibration errors')
    sizes = np.log([shape(w).count() for w in WIDTHS])
    line = np.polyfit(sizes[:3], np.log(points), 1)
    return dict(slope=line[0], predicted=np.exp(np.polyval(line, sizes[-1])), flat=points[-1])


def acceptable(m):
    return bool(m['mae'] <= .95*min(m['fixed'], m['linear']) and
                .75 <= m['coverage'] <= .85 and m['crossing'] <= .01)


def verdict(rows, predictions):
    checks, candidate = {}, True
    held = [r for r in rows if r['width'] == WIDTHS[-1]]
    if [r['seed'] for r in held] != list(SEEDS):
        raise ValueError('missing or repeated holdout')
    for name in ('validation_known', 'confirm_known'):
        errors = {}
        for method in ('predicted', 'flat'):
            errors[method] = [abs(predictions[r['seed']][method]/r['metrics'][name]['mae']-1)
                              for r in held]
        checks[name] = dict(**errors, passed=bool(max(errors['predicted']) <= .20 and
                            np.mean(errors['predicted']) < np.mean(errors['flat'])))
    for r in held:
        for name in ('confirm_known', 'extrapolate_known', 'confirm_early'):
            m = r['metrics'][name]
            m['passed'] = acceptable(m)
            candidate &= m['passed']
    return dict(checks=checks, curve=all(v['passed'] for v in checks.values()), candidate=candidate)


def run(folder):
    if {p.name for p in folder.iterdir()} != {'tracks'}:
        raise ValueError('fresh tracks directory required')
    torch.use_deterministic_algorithms(True)
    splits = {s: dict(train=(s, 1024), validation=(s+1, 512), extrapolate=(s+2, 512),
                      confirm=(s+3, 512)) for s in SEEDS}
    states = {s: initial(v) for s, v in splits.items()}
    all_states = np.vstack(list(states.values()))
    if len(np.unique(all_states, axis=0)) != len(all_states):
        raise ValueError('repeated trajectory')
    rows, predictions, data = [], {}, {}
    for s in SEEDS:
        data[s] = dataset(folder, s, states[s], splits[s])
        for width in WIDTHS[:-1]:
            rows.append(fit(folder, s, width, *data[s][:2]))
        predictions[s] = forecast([r['metrics']['validation_known']['mae'] for r in rows if r['seed'] == s])
    write(folder/'predictions.json', predictions)
    for s in SEEDS:
        rows.append(fit(folder, s, WIDTHS[-1], *data[s][:2]))
    result = verdict(rows, predictions)
    paths = ['scripts/study_scale.py', 'scripts/test_phase4.sh', 'scripts/study_mechanisms.py',
             'scripts/study_noise.py', 'genesis_lite/capacity.py', 'genesis_lite/mechanisms.py',
             'genesis_lite/uncertainty.py', 'tests/world_tracks.cpp', 'native/world/history.hpp']
    artifacts = {p.name: digest(p) for p in folder.iterdir()}
    report = dict(protocol='ca5b860', source='Gravity60 synthetic, offline only', torch=torch.__version__,
                  numpy=np.__version__, splits=splits, retries=0, rss_kib=resource.getrusage(0).ru_maxrss,
                  linear={s: data[s][2] for s in SEEDS}, rows=rows, predictions=predictions,
                  sources={p: digest(Path(p)) for p in paths}, artifacts=artifacts, **result)
    write(folder/'report.json', report)
    print(result)


if __name__ == '__main__':
    run(Path(sys.argv[1]))
