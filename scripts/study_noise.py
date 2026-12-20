"""Phase 1 split-calibrated gravity and bounded-error material diagnostics."""
import itertools
import json
from pathlib import Path
import sys

import numpy as np
import torch
from torch import nn

from genesis_lite.evidence import index_event, validate
from genesis_lite.io import atomic_bytes, digest, save_checkpoint
from genesis_lite.uncertainty import ballistic_map, endpoint_bounds, radius95

SPLITS = {'train': (101, 4096), 'calibration': (102, 1024), 'confirm': (103, 2048),
          'extrapolate': (104, 2048)}
SEEDS = (17, 29, 43)
TIMES = np.arange(7)/12
MASKS = ((0, 1, 2, 3, 4, 5, 6), (0, 2, 4, 6), (0, 3, 6), (0, 6))
SIGMA = (.001, .01)


def initial(splits=SPLITS):
    pieces = []
    for split, (seed, n) in splits.items():
        lo, hi = (-30, -18) if split == 'extrapolate' else (-15, -3)
        pieces.append(np.random.default_rng(seed).uniform([1, -2, lo], [4, 2, hi], (n, 3)))
    state = np.vstack(pieces)
    if len(np.unique(state, axis=0)) != len(state):
        raise ValueError('repeated trajectory')
    return state


def batches(output, splits=SPLITS):
    state = initial(splits)
    if output.shape != (len(state), 8) or not np.isfinite(output).all():
        raise ValueError('invalid native rows')
    t = np.r_[TIMES, 1.]
    if not np.allclose(output, state @ np.stack([np.ones_like(t), t, t*t/2]), atol=1e-12, rtol=0):
        raise ValueError('trajectory order or units')
    start = 0
    data = {}
    for split, (seed, n) in splits.items():
        idx = slice(start, start+n)
        start += n
        rng = np.random.default_rng([seed, 1])
        truth = np.column_stack((state[idx, 2], output[idx, -1]))
        groups = {}
        for sigma in SIGMA:
            measured = output[idx, :7]+rng.normal(0, sigma, (n, 7))
            for indices in MASKS:
                mask = np.isin(np.arange(7), indices)
                operator = ballistic_map(TIMES[mask])
                if operator is None:
                    if len(indices) != 2:
                        raise ValueError('unexpected rank loss')
                    continue
                if len(indices) == 2:
                    raise ValueError('false unique answer')
                features = np.column_stack([measured*mask, np.tile(mask, (n, 1)), np.full(n, sigma)])
                groups[(len(indices), sigma)] = features, measured[:, mask] @ operator.T, sigma*np.linalg.norm(operator, axis=1)
        data[split] = groups, truth
    return data


def fit(dataset, seed, folder):
    groups, truth = dataset
    torch.manual_seed(seed)
    model = nn.Sequential(nn.Linear(15, 64), nn.SiLU(), nn.Linear(64, 64), nn.SiLU(), nn.Linear(64, 2))
    x = torch.tensor(np.vstack([features for features, _, _ in groups.values()]), dtype=torch.float32)
    y = torch.tensor(np.tile(truth, (len(groups), 1)), dtype=torch.float32)
    mean, std = y.mean(0), y.std(0)
    y = (y-mean)/std
    opt = torch.optim.AdamW(model.parameters(), lr=.002)
    for _ in range(40):
        for ids in torch.randperm(len(x)).split(256):
            opt.zero_grad(set_to_none=True)
            loss = (model(x[ids])-y[ids]).square().mean()
            if not torch.isfinite(loss):
                raise ValueError('nonfinite training')
            loss.backward()
            opt.step()
    path = folder/f'mlp-{seed}.pt'
    save_checkpoint(dict(weights=model.state_dict(), mean=mean, std=std, seed=seed), path)
    model.eval()

    @torch.no_grad()
    def predict(batch):
        inputs = torch.tensor(batch[0], dtype=torch.float32)
        return (model(inputs)*std+mean).numpy()
    return predict


def assess(data, predict):
    calibration, labels = data['calibration']
    radii = {k: radius95(predict(v), labels) for k, v in calibration.items()}
    results = {}
    for split in ('confirm', 'extrapolate'):
        groups, truth = data[split]
        rows = []
        for (points, sigma), batch in groups.items():
            error = np.abs(predict(batch)-truth)
            if not np.isfinite(error).all():
                raise ValueError('nonfinite predictions')
            scale = batch[2]
            radius = radii[points, sigma]
            coverage = (error <= radius).mean(0)
            mae = error.mean(0)
            ok = (coverage >= .92) & (coverage <= .98) & (mae <= scale) & (2*radius <= 4.5*scale)
            rows.append(dict(points=points, sigma_m=sigma, n=len(error), mae=mae.tolist(),
                             coverage=coverage.tolist(), width=(2*radius).tolist(),
                             analytic_sd=scale.tolist(), passed=ok.tolist()))
        results[split] = rows
    return results


def compare(result, baseline):
    def mean(rows, key):
        return np.mean([r[key] for r in rows], axis=0)
    checks = {}
    for split, rows in result.items():
        checks[split] = dict(passed_cells=sum(sum(r['passed']) for r in rows),
                             mae_ratio=(mean(rows, 'mae')/mean(baseline[split], 'mae')).tolist(),
                             width_ratio=(mean(rows, 'width')/mean(baseline[split], 'width')).tolist())
    return checks


def endpoints(folder):
    events = [json.loads(row) for row in (folder/'events.jsonl').read_text().splitlines()]
    generator = digest(folder/'evidence')
    records = [index_event(e, generator) for e in events]
    validate(events, records, generator)
    pulls = [np.array(e['observations']) for e in events if e['entity'] == 'bar']
    peaks = np.array([s[:, 1].max() for s in pulls])
    residuals = np.array([s[-1, 2]/s[0, 2]-1 for s in pulls])
    tol = 1e-5
    single = endpoint_bounds([peaks.max()], [residuals[peaks.argmax()]], tol)
    if single[0][1] <= single[0][0] or single[1][1] <= single[1][0]:
        raise ValueError('false unique answer')
    cases = []
    for sign in [(0, 0, 0), *itertools.product([-1, 1], repeat=3)]:
        obs = residuals+np.array(sign)*tol
        bounds = np.array(endpoint_bounds(peaks, obs, tol))
        target = np.array([250e6, 20e9])
        widths = bounds[:, 1]-bounds[:, 0]
        # Allow 1 Pa roundoff at the inclusive endpoints only.
        ok = ((bounds[:, 0] <= target+1) & (bounds[:, 1] >= target-1)
              & (widths <= [2e6, 1e9])).all()
        cases.append(dict(sign=sign, bounds_Pa=bounds.tolist(), passed=bool(ok)))
    try:
        endpoint_bounds([280e6, 317e6], [.005, .001], tol)
    except ValueError:
        return dict(peak_Pa=peaks.tolist(), single_Pa=single, cases=cases, inconsistent='REJECT')
    raise ValueError('accepted inconsistent data')


def main(folder):
    torch.set_num_threads(2)
    data = batches(np.loadtxt(folder/'tracks.txt'))
    base = assess(data, lambda batch: batch[1])
    results = {'least_squares': base}
    for seed in SEEDS:
        results[str(seed)] = assess(data, fit(data['train'], seed, folder))
    checks = {k: compare(v, base) for k, v in results.items()}
    axial = endpoints(folder)
    promote = all(val['passed_cells'] == 12 and max(val['mae_ratio']) <= .9 and max(val['width_ratio']) <= 1
                  for key, splits in checks.items() if key != 'least_squares' for val in splits.values())
    report = dict(splits=SPLITS, seeds=SEEDS, masks=MASKS, sigma_m=SIGMA,
                  output_units=['g_m_s2', 'height_m'], two_point_status='UNIDENTIFIABLE',
                  results=results, checks=checks, axial=axial, promote_mlp=promote,
                  torch=torch.__version__, numpy=np.__version__,
                  artifacts={p.name: digest(p) for p in folder.iterdir() if p.is_file()},
                  sources={name: digest(Path(name)) for name in ['native/world/history.hpp',
                           'native/world/axial.hpp', 'tests/world_tracks.cpp', 'tests/world_evidence.cpp',
                           'genesis_lite/uncertainty.py', 'genesis_lite/evidence.py',
                           'scripts/study_noise.py', 'scripts/test_phase1_noise.sh']})
    atomic_bytes(folder/'report.json', json.dumps(report, allow_nan=False, indent=2).encode())
    print(json.dumps(checks))
    print("material", sum(c['passed'] for c in axial['cases']), "/ 9", "promote MLP", promote)


if __name__ == '__main__':
    if sys.argv[1:] == ['--initial']:
        states = initial()
        print(len(states))
        np.savetxt(sys.stdout, states)
    else:
        out = Path(sys.argv[1])
        if (out/'report.json').exists() or any(out.glob('*.pt')):
            raise FileExistsError(out)
        main(out)
