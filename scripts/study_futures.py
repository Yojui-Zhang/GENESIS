"""Paired conditional forecasts. The T60 outcome is visible only to the scorer."""
import io
from pathlib import Path
import resource
import subprocess
import sys
from time import perf_counter

import numpy as np

from genesis_lite.futures import CLOCK, STOPS, forecast, identify
from genesis_lite.io import digest
from genesis_lite.mechanisms import design
from scripts.study_scale import TIMES, initial, write

CASES = (60, 31, 40, 49, 59, -40)


def generate(folder, states, *, mode="--futures", cases=CASES, clock=CLOCK):
    stream = io.StringIO()
    np.savetxt(stream, states, header=str(len(states)), comments='')
    raw = subprocess.run([folder/'tracks', mode], input=stream.getvalue().encode(),
                         stdout=subprocess.PIPE, check=True).stdout
    sensor = {"--sensor": 1, "--reliability": 2}.get(mode, 0)
    native = np.loadtxt(io.BytesIO(raw)).reshape(len(states), 2, len(cases), 8+len(clock)+sensor)
    t = np.r_[TIMES, np.arange(59-sensor, 59)/60, 1.]
    u = np.array(clock)/60
    stop = np.array(cases)[:, None]
    factor = np.where(stop < 0, 2., 1.)
    delta = np.array([-4., 4.])[:, None, None]
    dz = .5*delta*(np.maximum(t-10/60, 0)**2-factor*np.maximum(t-abs(stop)/60, 0)**2)
    dv = delta*(np.maximum(u-10/60, 0)-factor*np.maximum(u-abs(stop)/60, 0))
    z = (states @ design(t).T)[:, None, None]+dz
    v = (states[:, 1:2]+states[:, 2:3]*u)[:, None, None]+dv
    np.testing.assert_allclose(native, np.concatenate((z[..., :7], v, z[..., 7:]), axis=-1),
                               atol=1e-12, rtol=0, equal_nan=False)
    return native


def summary(lo, hi, y):
    count = np.isfinite(lo).sum(1)
    hit = ((lo-1e-9 <= y[:, None]) & (y[:, None] <= hi+1e-9)).any(1)
    active = count > 0
    widths = (np.nanmax(hi[active], axis=1)-np.nanmin(lo[active], axis=1)
              if active.any() else np.empty(0))
    return dict(n=len(y), hits=int(hit.sum()), abstain=int((~active).sum()),
                misses=int((active & ~hit).sum()), candidates=count.mean(),
                mean_width_m=widths.mean() if len(widths) else None)


def check_step(lo, hi, previous):
    if not np.array_equal(np.isfinite(lo), np.isfinite(hi)) or np.any(lo > hi):
        raise ValueError('invalid interval')
    if previous is not None:
        a, b = previous
        if (np.any(np.isfinite(lo) & ~np.isfinite(a)) or np.any(lo < a-1e-9)
                or np.any(hi > b+1e-9)):
            raise ValueError('posterior expanded')
    for limits in (lo, hi):
        grouped = limits.reshape(-1, len(CASES), len(STOPS))
        if previous is None:
            np.testing.assert_array_equal(grouped, np.broadcast_to(grouped[:, :1], grouped.shape))
        np.testing.assert_array_equal(grouped[:, 0], grouped[:, 4])
        if not np.isfinite(grouped[:, 0, -2:]).all():
            raise ValueError('unobserved future resolved')


def trial(folder, seed, split, native):
    shape = (len(native), 1, 1, 7)
    z = native[..., :7]+np.random.default_rng([seed, 2]).uniform(-.01, .01, shape)
    v = native[..., 7:14]+np.random.default_rng([seed, 3]).uniform(-.005, .005, shape)
    z, v = z.reshape(-1, 7), v.reshape(-1, 7)
    y = native[..., -1].ravel()
    labels = np.tile(CASES, len(y)//len(CASES))
    inside = labels > 0
    target = labels[inside]-STOPS[0]
    rows = np.flatnonzero(inside)
    start = perf_counter()
    change = identify(z, v[:, :4])
    elapsed = perf_counter()-start
    arrays = dict(position=z, speed=v, change=change, truth=y)
    previous, stages = None, {}
    for n, tick in enumerate(CLOCK[3:], 4):
        start = perf_counter()
        lo, hi = forecast(z[:, -1], change, v[:, :n])
        duration = perf_counter()-start
        check_step(lo, hi, previous)
        previous = lo, hi
        if not ((lo[rows, target] <= y[inside]+1e-9) & (hi[rows, target] >= y[inside]-1e-9)).all():
            raise ValueError('lost true path or height')
        arrays[f'lo{tick}'], arrays[f'hi{tick}'] = lo, hi
        stages[tick] = dict(seconds=duration, multi=summary(lo[inside], hi[inside], y[inside]),
                            single=summary(lo[inside, -1:], hi[inside, -1:], y[inside]),
                            reject=summary(lo[inside, :0], hi[inside, :0], y[inside]),
                            reversal=summary(lo[~inside], hi[~inside], y[~inside]))
    first = stages[30]
    ratio = stages[58]['multi']['mean_width_m']/first['multi']['mean_width_m']
    passed = (ratio <= .2 and first['multi']['hits']-first['single']['hits'] >= .2*len(rows)
              and all(stages[k]['reversal']['abstain'] == len(y)-len(rows) for k in (50, 58)))
    np.savez_compressed(folder/f'{seed}.npz', **arrays)
    return dict(seed=seed, split=split, stages=stages, identify_s=elapsed,
                width_ratio=ratio, passed=bool(passed))


def run(folder):
    if {p.name for p in folder.iterdir()} != {'tracks'}:
        raise ValueError('fresh tracks directory required')
    splits = [(s+i, split) for s in (4701, 4711, 4721)
              for i, split in enumerate(('confirm', 'extrapolate'))]
    states = np.vstack([initial({split: (key, 128)}) for key, split in splits])
    prior = [initial({split: (key-shift, 256)}) for key, split in splits for shift in (100, 200, 300)]
    prior += [initial(dict(train=(s, 1024), validation=(s+1, 512), extrapolate=(s+2, 512),
                           confirm=(s+3, 512))) for s in (4301, 4311, 4321)]
    all_states = np.vstack([states, *prior])
    if len(np.unique(all_states, axis=0)) != len(all_states):
        raise ValueError('trajectory overlap')
    native = generate(folder, states)
    rows = [trial(folder, key, split, part)
            for (key, split), part in zip(splits, np.split(native, len(splits)))]
    paths = ['scripts/study_futures.py', 'scripts/study_scale.py', 'scripts/study_noise.py',
             'scripts/test_phase4.sh', 'genesis_lite/velocity.py', 'genesis_lite/futures.py',
             'genesis_lite/mechanisms.py', 'tests/world_tracks.cpp', 'native/world/history.hpp']
    report = dict(protocol='52c80ba', rows=rows, passed=all(r['passed'] for r in rows),
                  cases=CASES, stops=STOPS, usage='synthetic offline only', numpy=np.__version__,
                  rss_kib=resource.getrusage(0).ru_maxrss, sources={p: digest(Path(p)) for p in paths},
                  artifacts={p.name: digest(p) for p in folder.iterdir()})
    write(folder/'report.json', report)
    print(report['passed'])


if __name__ == '__main__':
    run(Path(sys.argv[1]))
