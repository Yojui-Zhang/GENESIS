"""I1-M01 public paired diagnostic. Only observations go to the native reader."""
from collections import Counter
from pathlib import Path
from random import Random
import subprocess
import sys


def trajectory(seed, keys, flip):
    rng = Random(seed)
    truth = [rng.randrange(2) for _ in range(keys)]
    for step in range(4096):
        key = rng.randrange(keys)
        target = truth[key] ^ int(flip and step >= 2048)
        yield key, target ^ int(rng.random() < .2), 2 * target - 1


def evaluate(binary, rows):
    stream = str(len(rows)) + '\n' + ''.join(f'{k} {v}\n' for k, v, _ in rows)
    output = subprocess.check_output([str(binary)], input=stream, text=True, timeout=5)
    sizes, *lines = output.splitlines()
    # Exact majority over the full prefix via sufficient statistics.
    counts = Counter()
    scores = []
    for (key, observation, truth), line in zip(rows, lines, strict=True):
        full = (counts[key] > 0) - (counts[key] < 0)
        fifo, latest, votes = map(int, line.split())
        scores.append(tuple(truth * p for p in (full, fifo, latest, votes)))
        counts[key] += 2 * observation - 1
    return sizes, scores


def report(label, rows):
    totals = [Counter(arm) for arm in zip(*rows)]
    print(label, *(f'{a[1]}/{a[-1]}/{a[0]}' for a in totals))
    return totals[0][1] > 0 and 100 * totals[-1][1] >= 95 * totals[0][1]


def main(binary):
    print('case seed window full fifo latest votes (correct/wrong/unknown)')
    gates = []
    for name, keys, flip in [('stable', 4, False), ('flip', 4, True), ('overflow', 8, False)]:
        all_steps, windows = [], []
        for seed in range(41, 46):
            sizes, rows = evaluate(binary, list(trajectory(seed, keys, flip)))
            report(f'{name} {seed} all', rows)
            report(f'{name} {seed} window', rows[2048:2080])
            all_steps.extend(rows)
            windows.extend(rows[2048:2080])
        gates.append(report(f'{name} pooled all', all_steps))
        report(f'{name} pooled window', windows)
    print('bytes votes latest', sizes)
    print('per-case gates', gates, 'overall', all(gates))


if __name__ == '__main__':
    main(Path(sys.argv[1]).resolve(strict=True))
