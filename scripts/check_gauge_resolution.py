"""Cross-check frozen E4b gauges against Phase 3 rounds 3 and 4."""
from collections import Counter, defaultdict
import json
import math
from pathlib import Path
import sys

from genesis_lite.io import digest, atomic_bytes

SWEEP = '92d37b605b6b72859838b0d573c0bafd31783c2df698192da65a8fece2820011'
REFIT = '22bc90ed6c5c3ce1970c9678885d6eb76b50d71702e1586f409e457a1422b946'


def frozen(pattern, expected):
    for path in Path('workspace/phase3').glob(pattern):
        if path.is_file() and not path.is_symlink() and digest(path) == expected:
            return json.loads(path.read_bytes())['rows']
    raise ValueError(f'missing frozen report {expected}')


def check(rows, sweep, refit):
    sources = {s['id']: s for s in sweep}
    trials = defaultdict(dict)
    counts = defaultdict(Counter)
    errors = []
    for r in rows:
        name, d, n, phase = r['id'], r['radius'], r['sides'], r['half_step']
        if (n not in (48, 96, 192) or type(phase) is not bool or d not in (70, 115, 130, 185)
                or r['seed'] != int(name.split('-')[0])):
            raise ValueError('unexpected gauge configuration')
        source = sources[name]
        key = f'{name}-{d}'
        reference = source['codes'][1][d-70] == 'P'
        status = r['status']
        bound = source['reference_m'] - (d/100+.06)*source['pitch_m']/math.cos(math.pi/n)
        if not abs(r['outer_margin']-bound) <= 1e-10:
            raise ValueError('incorrect outer margin')
        if (r['receipt'] != source['receipt'] or r['pitch'] != source['pitch_m'] or
                not abs(r['capacity']-source['reference_m']) <= 1e-10 or
                not 0 <= r['edge_error'] <= 1e-12 or status not in ('PASS','FAIL') or
                (status == 'PASS' and not reference) or (d == 70 and status != 'PASS')):
            errors.append(key)
        if (n, phase) in trials[key]:
            raise ValueError('duplicate trial')
        trials[key][n, phase] = r
        counts[f"{r['seed']}/{d}/{n}/{int(phase)}"][status] += 1
    if len(sources)!=54 or len(rows)!=1296 or len(refit)!=216 or set(trials)!={r['id'] for r in refit}:
        raise ValueError('incomplete evidence')
    preserved = []
    disagreements = []
    saved = 0.
    for case in refit:
        key = case['id']
        group = trials[key]
        base = group[48, False]['status']
        source = sources[key.rsplit('-', 1)[0]]
        if case['circle_pass'] != (source['codes'][1][case['radius']-70] == 'P'):
            raise ValueError('inconsistent circle controls')
        if base != case['fixed']['status']:
            errors.append(key)
        if case['circle_pass'] and base == 'FAIL':
            disagreements.append(key)
            if (group[96, False]['outer_margin'] > 1e-10 and
                    all(group[n, p]['status']=='PASS' for n in (96,192) for p in (False,True))):
                preserved.append(key)
                saved += case['selected']['original'] - case['baseline']
    return dict(counts=counts, errors=errors, disagreements=disagreements, preserved=preserved,
                mean_reduction_per_108=saved/108, eligible=not errors and len(preserved)==len(disagreements)==30)


def run(folder):
    path = folder/'trials.json'
    target = folder/'report.json'
    if target.exists():
        raise FileExistsError(target)
    result = check(json.loads(path.read_bytes()), frozen('sweep-*/results.json', SWEEP),
                   frozen('refit-*/run/scores.json', REFIT))
    result.update(protocol='83553e9', sweep=SWEEP, refit=REFIT, trials=digest(path))
    atomic_bytes(target, json.dumps(result, indent=2, allow_nan=False).encode())
    print('eligible', result['eligible'], 'preserved', len(result['preserved']), 'errors', len(result['errors']))


if __name__ == '__main__':
    run(Path(sys.argv[1]))
