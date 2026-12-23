"""Paired M02 diagnostic. Report correct/wrong/miss/tie by arm."""
from collections import Counter
from pathlib import Path
from random import Random
import subprocess
import sys

from scripts.study_bounded_votes import trajectory


def predict(binary, rows):
    payload = str(len(rows)) + '\n' + ''.join(f'{k} {bit}\n' for k, bit, _ in rows)
    return subprocess.check_output([str(binary)], input=payload, text=True, timeout=5)


def paired(binary, seed, keys, flip):
    rows = list(trajectory(seed, keys, flip))
    names = Random(1000 + seed).sample(range(32, 256), keys)
    renamed = [(names[k], bit, y) for k, bit, y in rows]
    raw = predict(binary, renamed)
    if raw != predict(binary, rows):
        raise ValueError('renaming changed a prediction')
    totals = Counter()
    scores = []
    for (k, bit, target), line in zip(rows, raw.splitlines(), strict=True):
        old, last, votes, fast, hit4, hit16 = map(int, line.split())
        full = (totals[k] > 0) - (totals[k] < 0)
        hits = (k in totals, hit4, hit16, hit16, hit16)
        guesses = (full, old, last, votes, fast)
        scores.append(tuple(target * g if h else None for g, h in zip(guesses, hits)))
        totals[k] += 2 * bit - 1
    return scores


def report(label, rows):
    counts = [Counter(c) for c in zip(*rows)]
    print(label, *('/'.join(str(c[v]) for v in (1, -1, None, 0)) for c in counts))
    return [c[1] for c in counts]


def main(binary):
    print('keys flip seed window full old latest votes fast (correct/wrong/miss/tie)')
    for keys in (8, 16, 32):
        for flip in (False, True):
            groups = {'all': [], 'early': [], 'scaled': []}
            for seed in range(51, 56):
                rows = paired(binary, seed, keys, flip)
                for name, subset in zip(groups, (rows, rows[2048:2080], rows[2048:2048+16*keys])):
                    report(f'{keys} {int(flip)} {seed} {name}', subset)
                    groups[name].extend(subset)
            pooled = {name: report(f'{keys} {int(flip)} pooled {name}', subset)
                      for name, subset in groups.items()}
            if keys <= 16:
                window = 'scaled' if flip else 'all'
                full, _, _, votes, fast = pooled[window]
                if not flip:
                    print(keys, 'capacity', full > 0 and votes*100 >= 95*full)
                print(keys, window, 'fast', (fast-votes)*100 >= (5 if flip else -1)*len(groups[window]))


if __name__ == '__main__':
    main(Path(sys.argv[1]).resolve(strict=True))
