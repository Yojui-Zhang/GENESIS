"""Frozen offline I1 inquiry. Run only once on the registered panel."""
import codecs
import hashlib
import importlib
import json
import os
import resource
import signal
import sys
import time
import unicodedata as ud
from collections import Counter, defaultdict
from fractions import Fraction
from pathlib import Path

DEV = [f'iso8859_{n}' for n in (*range(1, 12), 13, 14, 15, 16)] + [
    f'cp{n}' for n in (437, 720, 737, 775, 850, 852, 855, 856, 857, 858, 860, 861, 862, 863, 864, 865, 866, 869)]
TEST = [f'cp{n}' for n in range(1250, 1259)]
BLOCKS = [(0x20, 0x7e), (0x80, 0xff), (0x100, 0x17f), (0x370, 0x3ff), (0x400, 0x4ff),
          (0x590, 0x5ff), (0x600, 0x6ff), (0xe00, 0xe7f), (0x2000, 0x206f), (0x20a0, 0x20cf),
          (0x2200, 0x22ff), (0x2500, 0x257f)]
K, S = 12, 48
# Exclusive files; aggregate worst-case < 1 MiB, leaving >7 MiB for launcher/receipts.
CAPS = {'choices.json': 32768, 'forecasts.json': 65536, 'results.json': 524288,
        'resources.json': 8192, 'failure.json': 8192}
sha = lambda b: hashlib.sha256(b).hexdigest()


def material():
    ordered = []
    for a, b in BLOCKS:
        cps = (x for x in range(a, b + 1) if ud.category(chr(x))[0] in 'LMNPS')
        v = sorted(cps, key=lambda x: (sha(f'GENESIS-I1-CODEC-01:{x:06X}'.encode('ascii')), x))[:6]
        assert len(v) == 6
        ordered.append(v)
    h, q, y = [x[0] for x in ordered], [x[1] for x in ordered], [c for x in ordered for c in x[2:]]
    assert (len(h), len(q), len(y), len(set(h + q + y))) == (K, K, S, 72)
    return h, q, y


# Actor functions: rows are ONLY anonymous (teaching, menu replies, target receipts)
# from DEV. No evaluator, test-root id, codec object, root path or target enters here.
def pool(dev, hist):
    return [r for r in dev if r[0] == hist]


def read(rows):
    if not rows:
        return '?' * S
    return ''.join(col[0] if all(x == col[0] for x in col) else '?' for col in zip(*(r[2] for r in rows)))


def one(rows, action, reply):
    return read([r for r in rows if r[1][action] == reply])


def choose(rows):
    gini, cost = [], []
    for k in range(K):
        groups = [[r for r in rows if r[1][k] == bit] for bit in '01']
        gini.append(len(rows)**2 - sum(len(g)**2 for g in groups))
        cost.append(sum(len(g) * read(g).count('?') for g in groups))
    return max(range(K), key=gini.__getitem__), min(range(K), key=cost.__getitem__), gini, cost


def counts(pred, truth):
    assert len(pred) == len(truth) == S
    correct, unknown = sum(a == b for a, b in zip(pred, truth)), pred.count('?')
    return (correct, S - correct - unknown, unknown)


def loss2(v):
    return 2 * v[1] + v[2]


def fixed_loo(dev):
    scores = [0] * K
    for i, (hist, replies, truth) in enumerate(dev):
        r = pool(dev[:i] + dev[i + 1:], hist)
        for k in range(K):
            scores[k] += loss2(counts(one(r, k, replies[k]), truth))
    return min(range(K), key=scores.__getitem__), scores


def num(x):
    x = Fraction(x)
    return x.numerator if x.denominator == 1 else str(x)


def summary(arr):
    total = [sum(v[j] for v in arr) for j in range(3)]
    den = len(arr) * S
    return {'cwu': [num(x) for x in total], 'mean_loss': num(Fraction(loss2(total), 2 * den)),
            'worst_loss': num(Fraction(max(map(loss2, arr)), 2 * S)), 'coverage': num(Fraction(den - total[2], den))}


def evaluate(out, stage, calls):
    def save(name, obj):
        b = (json.dumps(obj, ensure_ascii=True, sort_keys=True, separators=(',', ':')) + '\n').encode('ascii')
        if len(b) > CAPS[name]:
            raise ValueError('receipt exceeds preregistered output bound: ' + name)
        with (out / name).open('xb') as f:
            f.write(b)
        return sha(b)

    def observe(codec, xs):
        bits = []
        for x in xs:
            calls[stage[0]] += 1
            try:
                b = chr(x).encode(codec, errors='strict')
            except UnicodeEncodeError:  # valid paid refusal, not missing data
                bits.append('0')
            else:
                if len(b) != 1:
                    raise ValueError(f'not a single-byte result: {codec} {x:06X}')
                bits.append('1')
        return ''.join(bits)

    started = time.monotonic()
    assert sys.flags.isolated and sys.dont_write_bytecode and not sys.flags.optimize
    assert sys.implementation.name == 'cpython' and sys.version_info[:3] == (3, 12, 2) and ud.unidata_version == '15.0.0'
    canonical = {c: codecs.lookup(c).name for c in DEV + TEST}
    assert len(DEV) == 33 and len(TEST) == 9 and len(set(canonical.values())) == 42
    modules = {c: sha(Path(importlib.import_module('encodings.' + c).__file__).read_bytes()) for c in DEV + TEST}
    h, q, y = material()
    stage[0] = 'development'
    dev = [(observe(c, h), observe(c, q), observe(c, y)) for c in DEV]
    fixed, loo = fixed_loo(dev)
    stage[0] = 'teaching'
    histories = [observe(c, h) for c in TEST]
    choices = []
    for hist in histories:
        rows = pool(dev, hist)
        a, b, g, v = choose(rows)
        choices.append({'hist': hist, 'matches': len(rows), 'before': read(rows), 'active': a,
                        'analytic': b, 'gini_numerator': g, 'analytic_unknown_numerator': v})
    # All actions for all roots are committed before ANY test probe is obtained.
    chash = save('choices.json', {'roots': TEST, 'rows': choices, 'fixed': fixed, 'fixed_loo_loss2': loo,
                 'all_fixed': list(range(K)), 'uniform': '1/12 per fixed arm', 'none': None})
    stage[0] = 'menu'
    forecasts = []
    for c, choice in zip(TEST, choices):
        replies = observe(c, q)  # exactly 12 actual calls: each fixed arm purchased its own
        rows = pool(dev, choice['hist'])
        a, b = choice['active'], choice['analytic']
        forecasts.append({'paid_fixed_replies': replies, 'active': one(rows, a, replies[a]),
                          'analytic': one(rows, b, replies[b]), 'dev_fixed': one(rows, fixed, replies[fixed]),
                          'none': choice['before'], 'fixed': [one(rows, k, replies[k]) for k in range(K)]})
    # No hidden scoring truth has been acquired. Candidate/analytic get only their one selected reply.
    fhash = save('forecasts.json', {'choices_sha256': chash, 'roots': TEST, 'rows': forecasts,
                                    'uniform': 'exact mixture of corresponding frozen fixed rows'})
    stage[0] = 'grading'
    truths = [observe(c, y) for c in TEST]
    assert dict(calls) == {'development': 2376, 'teaching': 108, 'menu': 108, 'grading': 432}
    fkeys = [f'fixed_{k:02}' for k in range(K)]
    data = defaultdict(list)
    root_counts = []
    for p, truth in zip(forecasts, truths):
        row = {k: counts(p[k], truth) for k in ('active', 'analytic', 'dev_fixed', 'none')}
        row.update({s: counts(t, truth) for s, t in zip(fkeys, p['fixed'])})
        row['uniform'] = tuple(Fraction(sum(row[s][i] for s in fkeys), K) for i in range(3))
        for k, v in row.items():
            data[k].append(v)
        root_counts.append({k: list(map(num, v)) for k, v in row.items()})
    # Equal-root scores; one codec configuration is not an independent platform family.
    by_h, by_sig = defaultdict(list), defaultdict(list)
    for i, hist in enumerate(histories):
        by_h[hist].append(i)
        by_sig[(hist, forecasts[i]['paid_fixed_replies'])].append(i)
    groups, crosses, twins = [], [], []
    for hist, ids in by_h.items():
        a = choices[ids[0]]['active']
        assert all(choices[i]['active'] == a for i in ids)
        groups.append({'history': hist, 'roots': [TEST[i] for i in ids], 'active': a,
                       'fixed_sum_loss2': [sum(loss2(data[k][i]) for i in ids) for k in fkeys],
                       'none_sum_loss2': sum(loss2(data['none'][i]) for i in ids)})
    for i, g in enumerate(groups):
        for j, f in enumerate(groups[i + 1:], i + 1):
            a, b, l, r = g['active'], f['active'], g['fixed_sum_loss2'], f['fixed_sum_loss2']
            if a != b and l[a] < min(l[b], g['none_sum_loss2']) and r[b] < min(r[a], f['none_sum_loss2']):
                crosses.append([i, j])
    for (hist, replies), ids in by_sig.items():
        conflicts = [s for s in range(S) if len({truths[i][s] for i in ids}) > 1]
        if conflicts:
            misses = [[TEST[i], s] for i in ids for s in conflicts if forecasts[i]['active'][s] != '?']
            twins.append({'history': hist, 'all_menu': replies, 'roots': [TEST[i] for i in ids],
                          'conflicting_target_indices': conflicts, 'non_abstentions': misses})
    sums = {k: sum(map(loss2, v)) for k, v in data.items()}
    worst = {k: max(map(loss2, v)) for k, v in data.items()}
    gates = {'mean': all(sums['active'] < sums[k] for k in ('dev_fixed', 'uniform', 'none')),
             'worst': worst['active'] <= worst['dev_fixed'], 'two_useful_histories': bool(crosses),
             'twins': bool(twins) and not any(t['non_abstentions'] for t in twins)}
    result = {'prereg': '2af9c34729765e62226a7962fc0c49bfe15d6dc9', 'choices_sha256': chash,
              'forecasts_sha256': fhash, 'code_sha256': sha(Path(__file__).read_bytes()),
              'python': sys.version, 'python_executable_sha256': sha(Path(sys.executable).read_bytes()),
              'ucd': ud.unidata_version, 'ucd_module_sha256': sha(Path(ud.__file__).read_bytes()),
              'canonical_names': canonical, 'encoding_module_sha256': modules, 'materials': {'teach': h, 'menu': q, 'score': y},
              'development': list(zip(DEV, dev)), 'test': TEST, 'truths': truths, 'root_cwu': root_counts,
              'actual_service_calls': dict(calls), 'per_test_root_logical_extra': {k: int(k != 'none') for k in data},
              'summary': {k: summary(v) for k, v in data.items()}, 'history_groups': groups, 'crosses': crosses,
              'twins': twins, 'retrospective_fixed_min_mean': min(fkeys, key=sums.__getitem__),
              'retrospective_fixed_min_worst': min(fkeys, key=worst.__getitem__), 'gates': gates, 'pass': all(gates.values())}
    rhash = save('results.json', result)
    u = resource.getrusage(resource.RUSAGE_SELF)
    save('resources.json', {'result_sha256': rhash, 'cpu_affinity': sorted(os.sched_getaffinity(0)),
         'cpu_limit_s': resource.getrlimit(resource.RLIMIT_CPU)[0], 'wall_since_evaluator_start_s': time.monotonic() - started,
         'process_cpu_user_s': u.ru_utime, 'process_cpu_sys_s': u.ru_stime, 'maxrss_linux_kib': u.ru_maxrss,
         'fixed_output_cap_bytes_including_failure': sum(CAPS.values()),
         'bytes_before_this_resource_receipt': sum(f.stat().st_size for f in out.iterdir())})


if __name__ == '__main__':
    # One new directory, no overwrite. Reproducers may supply a different NEW directory.
    if len(sys.argv) > 2:
        raise SystemExit('usage: probe.py [new-output-directory]')
    out = Path(sys.argv[1]) if len(sys.argv) == 2 else Path(__file__).with_name('observed')
    out.mkdir(exist_ok=False)
    stage, calls = ['metadata'], Counter()
    try:
        os.sched_setaffinity(0, {min(os.sched_getaffinity(0))})
        prior = resource.getrlimit(resource.RLIMIT_CPU)
        ceiling = min(90, *(x for x in prior if x != resource.RLIM_INFINITY), 90)
        resource.setrlimit(resource.RLIMIT_CPU, (ceiling, ceiling))
        signal.alarm(90)
        evaluate(out, stage, calls)
    except Exception as exc:
        fail = (json.dumps({'stage': stage[0], 'calls': dict(calls), 'error': repr(exc)[:2048]}) + '\n').encode('ascii', 'backslashreplace')
        if len(fail) <= CAPS['failure.json']:
            with (out / 'failure.json').open('xb') as f:
                f.write(fail)
        raise
