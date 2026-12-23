"""I1-M03 synthetic diagnostics. Test labels remain in the offline scorer."""
from collections import Counter
from itertools import product
from math import sqrt
from pathlib import Path
from random import Random
from statistics import mean, stdev
import subprocess
import sys

CASES = ('single', 'pair', 'triple', 'independent', 'shuffled', 'inverted')
ARMS = ('id', 'nearest', 'single', 'pair', 'raw')
SIZES = (24, 48, 96)
ROOTS = range(61, 93)


def world(seed, case):
    rng = Random(seed)
    xs = rng.sample(range(128), 128)
    ids = rng.sample(range(256), 128)
    bits = rng.sample(range(7), 7)
    polarity = rng.randrange(2)
    flips = [rng.random() < .2 for _ in xs[:96]]
    order = {'single': 1, 'triple': 3}.get(case, 2)
    mask = sum(1 << i for i in bits[:order])
    # Product of signs, with an independent direction for each world.
    y = [polarity ^ ((order - (x & mask).bit_count()) % 2) for x in xs]
    if case == 'independent':
        y = [rng.randrange(2) for _ in xs]
    elif case == 'shuffled':
        xs = rng.sample(xs[:96], 96) + rng.sample(xs[96:], 32)
    elif case == 'inverted':
        xs[96:] = [x ^ (1 << bits[0]) for x in xs[96:]]
    elif case not in CASES:
        raise ValueError(case)
    training = [(ids[i], xs[i], y[i] ^ flips[i]) for i in range(96)]
    return training, list(zip(ids[96:], xs[96:])), [2*v-1 for v in y[96:]]


def run(binary, keys, rename=False):
    payload = [str(len(keys))]
    for seed, case, n in keys:
        train, queries, _ = world(seed, case)
        payload.append(str(n))
        for identifier, *fields in train[:n] + queries:
            payload.append(' '.join(map(str, [identifier ^ (255 if rename else 0), *fields])))
    raw = subprocess.check_output([str(binary)], input='\n'.join(payload)+'\n',
                                  text=True, timeout=20)
    rows = [tuple(map(int, line.split())) for line in raw.splitlines()]
    if len(rows) != len(keys)*32 or any(len(r) != 5 or not set(r) <= {-1, 0, 1} for r in rows):
        raise ValueError('invalid native response')
    return {k: rows[i*32:i*32+32] for i, k in enumerate(keys)}


def report(label, rows):
    counts = [Counter(col) for col in zip(*rows)]
    print(label, *(f'{c[1]}/{c[-1]}/{c[0]}' for c in counts))


def stats(samples):
    return f'{mean(samples):.4f} SE={stdev(samples)/sqrt(len(samples)):.4f}'


def main(binary):
    keys = list(product(ROOTS, CASES, SIZES))
    predictions = run(binary, keys)
    if predictions != run(binary, keys, rename=True):
        raise ValueError('ID dependence')
    passed = True
    for case, n in product(CASES, SIZES):
        pooled, per_root = [], []
        for seed in ROOTS:
            truth = world(seed, case)[2]
            rows = [tuple(y*p for p in row)
                    for y, row in zip(truth, predictions[seed, case, n], strict=True)]
            report(f'{case} {n} {seed}', rows)
            pooled.extend(rows)
            per_root.append([col.count(1)/32 for col in zip(*rows)])
        report(f'{case} {n} pooled', pooled)
        rates = list(zip(*per_root))
        print(case, n, 'pair', stats(rates[3]))
        if n != 96:
            continue
        if case in ('single', 'pair'):
            passed &= mean(rates[3]) >= .85
            if case == 'pair':
                controls = [*rates[:3], [.5]*len(ROOTS)]
                best = max(controls, key=mean)
                delta = [a-b for a, b in zip(rates[3], best)]
                print('paired gain', stats(delta))
                passed &= mean(delta) >= .1
        elif case == 'inverted':
            print('inverted errors', sum(r[3] == -1 for r in pooled))
        else:
            passed &= sum(r[3] != 0 for r in pooled) <= .1*len(pooled)
    print('within-family baseline', passed)


if __name__ == '__main__':
    print('case n seed', *ARMS, '(correct/wrong/unknown)')
    main(Path(sys.argv[1]).resolve(strict=True))
