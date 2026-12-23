"""M04 offline scorer. Only observations and requested receipts cross the pipe."""
from collections import Counter
from contextlib import contextmanager
from math import sqrt
from pathlib import Path
from random import Random
from statistics import mean, stdev
import subprocess
import sys

from scripts.study_attribute_memory import world

ARMS = ('none', 'fixed', 'active', 'replay', 'latest')


def scenario(seed, kind):
    train, probes, truth = world(seed, 'pair')
    # Reconstruct M03's hidden law before noise; fail on generator drift.
    rng = Random(seed)
    rng.sample(range(128), 128)
    rng.sample(range(256), 128)
    a, b = rng.sample(range(7), 7)[:2]
    polarity = rng.randrange(2)

    def law(x):
        return 2 * (polarity ^ ((x >> a) & 1) ^ ((x >> b) & 1)) - 1

    if [law(x) for _, x in probes] != truth:
        raise ValueError('generator mismatch')
    rng = Random(10000 + seed)
    changed = rng.randrange(4)
    anchors = rng.sample([x for _, x, _ in train], 96)

    def outcome(s, x):
        if s != changed or kind == 'stable':
            return law(x)
        return -law(x) if kind == 'rule' else law(x ^ (1 << a))

    pool = [[] for _ in range(4)]
    for i, x in enumerate(anchors[:48]):
        s = i // 12
        y = outcome(s, x) * (-1 if rng.random() < .2 else 1)
        pool[s].append((x, int(y > 0)))
    labels = [outcome(i % 4, x) for i, (_, x) in enumerate(probes)]
    return [(x, bit) for _, x, bit in train], [x for _, x in probes], pool, labels, changed


@contextmanager
def reader(binary):
    with subprocess.Popen([str(binary)], text=True, stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE) as proc:
        try:
            yield proc
        finally:
            proc.stdin.close()
            if proc.wait(timeout=3):
                raise ValueError('reader failed')


def run(proc, arm, train, xs, pool, trace=()):
    def send(line):
        print(line, file=proc.stdin, flush=True)

    send(arm + ' ' + ' '.join(f'{x} {bit}' for x, bit in train))
    visits = Counter()
    receipts = []
    if arm in ('replay', 'latest'):
        if len(trace) != 12:
            raise ValueError('incomplete replay')
        receipts = list(trace)
        send(' '.join(f'{s} {x} {v}' for s, x, v in trace))
    elif arm != 'none':
        for _ in range(12):
            s = int(proc.stdout.readline())
            if s not in range(4):
                raise ValueError('bad request')
            x, bit = pool[s][visits[s]]
            visits[s] += 1
            receipts.append((s, x, bit))
            send(f'{x} {bit}')
    send(' '.join(map(str, xs)))
    used, *fields = map(int, proc.stdout.readline().split())
    flags, guesses = fields[:4], fields[4:]
    if (used != len(receipts) or len(guesses) != 32 or not set(flags) <= {0, 1}
            or not set(guesses) <= {-1, 0, 1}):
        raise ValueError('bad response')
    return receipts, flags, guesses


def paired(proc, seed):
    runs = {}
    for kind in ('stable', 'rule', 'sensor'):
        train, xs, pool, labels, changed = scenario(seed, kind)
        results = {}
        for arm in ARMS:
            trace = results['active'][0] if arm in ('replay', 'latest') else ()
            results[arm] = run(proc, arm, train, xs, pool, trace)
        if results['active'] != results['replay']:
            raise ValueError('replay diverged')
        runs[kind] = results, labels, changed
    if runs['rule'] != runs['sensor'] or runs['rule'][0]['none'] != runs['stable'][0]['none']:
        raise ValueError('paired observation mismatch')
    return runs


def main(binary):
    counts = Counter()
    gains, updates = [], []
    with reader(binary) as proc:
        for seed in range(101, 357):
            runs = paired(proc, seed)
            correct = Counter()
            for kind in ('stable', 'rule'):
                results, labels, changed = runs[kind]
                for arm, (trace, flags, guesses) in results.items():
                    counts[arm, kind, 'cost'] += len(trace)
                    counts[arm, kind, 'hit'] += sum(s == changed for s, _, _ in trace)
                    for i, (y, p) in enumerate(zip(labels, guesses, strict=True)):
                        group = 'stable' if kind == 'stable' else ('shift' if i%4 == changed else 'other')
                        counts[arm, group, y*p] += 1
                        counts[arm, group, 'flip'] += flags[i%4]
                        correct[arm] += int(y == p)
            gains.append((correct['active'] - correct['fixed']) / 64)
            updates.append((correct['active'] - correct['latest']) / 64)
            print(seed, *(correct[a] for a in ARMS))
    print('arm correct/wrong/unknown/flipped: stable shift other; cost/stable cost/rule hits/rule')
    for a in ARMS:
        print(a, *('/'.join(str(counts[a, g, v]) for v in (1, -1, 0, 'flip'))
                   for g in ('stable', 'shift', 'other')),
              *(counts[a, k, v]/256 for k, v in [('stable','cost'), ('rule','cost'), ('rule','hit')]))
    for label, values in [('selection', gains), ('update', updates)]:
        print(label, mean(values), 'SE', stdev(values)/sqrt(len(values)))
    false = counts['active','stable','flip']/8192
    missed = 1 - counts['active','shift','flip']/2048
    print('false', false, 'missed', missed)
    print('selection gate', mean(gains) >= .02 and mean(gains) > 2*stdev(gains)/16
          and false <= .05 and missed <= .20, 'update control', mean(updates) > 0)


if __name__ == '__main__':
    main(Path(sys.argv[1]).resolve(strict=True))
