"""PF-M01 frozen chosen-accept forecasts; no new acquisition, labels or policies."""
import collections
import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
from fractions import Fraction as F
import resource
import signal
import stat
import statistics
import sys
import time

PRE = '880e50cedfd33c8f457c65c5c98ef4a529c9f50f'
SHA = '34781fdfba3da6fc5297022d639a072f0151d626d279ee63d0f2023843d749f0'
MD5 = 'f21e0e085332670f34557dd68fd387e5'
PARSER_SHA = 'f58141aa405958ac72172fcd428ce923d6820b83271047fd45ad3c6de334ef64'
IDS = range(1, 37)
NAMES = ('current', 'counts8', 'fifo8', 'full_bin', 'full_exact_c')
MASK57 = (1 << 57) - 1
CAP = 131072


class GateFailure(Exception):
    pass


def need(ok, reason):
    if not ok:
        raise GateFailure(reason)  # fixed strings only


def bin_of(c):
    return min(3, int(c // 64))


def sign_of(s):
    return (s > 0) - (s < 0)


def baseline_counts(dev_roots):
    """Only development actual accepts after t1 with an observable adjacent score delta."""
    table = [[0, 0] for _ in range(12)]
    counts = collections.Counter()
    for root in dev_roots:
        counts['first_trial_' + root[1][1].lower()] += 1
        for t in range(2, 51):
            cue, choice, point = root[t]
            prior = root[t - 1][2]
            counts['forecasts_eligible'] += 1
            if choice == 'REJECT':
                need(point == prior, 'development reject had invalid delta')
                counts['reject_unknown'] += 1
                continue
            delta = point - prior
            need(choice == 'ACCEPT' and delta in (-1, 1), 'development accept had invalid delta')
            key = 3 * bin_of(cue) + sign_of(prior) + 1
            table[key][int(delta == 1)] += 1
            counts['accept_positive' if delta == 1 else 'accept_negative'] += 1
    need(sum(sum(row) for row in table) <= 882, 'development table cap')
    packed = b''.join(n.to_bytes(2, 'little') for pair in table for n in pair)
    need(len(packed) == 48, 'shared baseline table logical width')
    return tuple(F(p + 1, n + p + 2) for n, p in table), table, packed, counts


# These four actors receive only current cue/bin, shared p0 and their own legal state.
# No root/trial/score truth, global history, evaluator or disease labels are arguments.
def readout(p0, neg, pos):
    return (2 * p0 + pos) / (2 + neg + pos)


def counts_predict(state, b, p0):
    need(len(state) == 8, 'counts payload width')
    return readout(p0, state[2 * b], state[2 * b + 1])


def counts_receive(state, b, y):
    j = 2 * b + y
    need(state[j] < 49, 'unexpected summary counter overflow')
    state[j] += 1


def fifo_length(state):
    n = state >> 57
    need(0 <= n <= 19 and state >> 62 == 0 and (state & MASK57) >> (3 * n) == 0,
         'FIFO payload/length invariant')
    return n


def fifo_predict(state, b, p0):
    n = fifo_length(state)
    neg = pos = 0
    for j in range(n):
        rec = (state >> (3 * j)) & 7
        if rec >> 1 == b:
            pos += rec & 1
            neg += 1 - (rec & 1)
    return readout(p0, neg, pos)


def fifo_receive(state, b, y):
    n = fifo_length(state)
    bits = ((state << 3) | (2 * b + y)) & MASK57
    updated = bits | (min(n + 1, 19) << 57)
    need(int.from_bytes(updated.to_bytes(8, 'little'), 'little') == updated, 'FIFO bit width')
    need(fifo_length(updated) == min(n + 1, 19), 'FIFO length update')
    return updated


def full_bin_predict(history, b, p0):
    neg = sum(v == (b, 0) for v in history)
    pos = sum(v == (b, 1) for v in history)
    return readout(p0, neg, pos)


def full_exact_predict(history, c, p0):
    neg = pos = F(0)
    for old, y in history:
        w = max(F(0), 1 - abs(F(c) - F(old)) / 64)
        if y:
            pos += w
        else:
            neg += w
    return readout(p0, neg, pos)


def load_projected(source, receipt):
    # No network, no call to source-gate main/fetch or repeated overlap/admission run.
    info = source.stat()
    need(stat.S_ISREG(info.st_mode) and info.st_size == 226406 and info.st_mode & 0o777 == 0o600,
         'unknown private source size or permissions')
    raw = source.read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    md5 = hashlib.md5(raw).hexdigest()
    receipt.update(source_sha256=sha, source_md5=md5, source_bytes=len(raw))
    need(sha == SHA and md5 == MD5, 'source digest changed')
    parser = Path(__file__).resolve().parents[2] / 'research/i1_paid_feedback_admission/admit.py'
    receipt['parser_sha256'] = hashlib.sha256(parser.read_bytes()).hexdigest()
    need(receipt['parser_sha256'] == PARSER_SHA, 'source parser changed')
    spec = importlib.util.spec_from_file_location('pf_admit_parser_only', parser)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    # Source gate earlier verified these hidden-label columns. For modeling, decode neither.
    mod.INERT = mod.INERT | {'dist', 'nice'}
    schema = {}
    with mod.safe_zip(raw, schema) as z:
        rows = mod.worksheet(z, schema)
    need(len(rows) == 1800 and 'dist' not in rows[0] and 'nice' not in rows[0], 'projected schema not lawful')
    grouped = collections.defaultdict(dict)
    versions = {}
    for r in rows:
        ident = mod.integer(r['id'], 1, 36)
        version = mod.integer(r['version'], 1, 4)
        t = mod.integer(r['trial'], 1, 50)
        c = mod.dec(r['rgb'])
        choice = r['choice'].strip().upper()
        point = mod.integer(r['points'], -1000000, 1000000)
        need(t not in grouped[ident] and 0 <= c <= 255 and choice in ('ACCEPT', 'REJECT'), 'invalid projected row')
        need(versions.setdefault(ident, version) == version, 'version changed within root')
        grouped[ident][t] = (c, choice, point)
    need(set(grouped) == set(IDS) and all(set(root) == set(range(1, 51)) for root in grouped.values()),
         'whole-root coverage changed')
    receipt['projected_roots'] = len(grouped)
    receipt['projected_rows'] = sum(len(x) for x in grouped.values())
    receipt['hidden_columns_decoded'] = False
    return grouped, versions


def split(grouped, versions, receipt):
    dev, held = [], []
    sizes = []
    for version in range(1, 5):
        members = [i for i in IDS if versions[i] == version]
        order = sorted(members, key=lambda ident: (hashlib.sha256(f'PF-M01|{ident}'.encode('ascii')).digest(), ident))
        half = len(order) // 2
        need(len(order) in (8, 10), 'unexpected treatment stratum')
        dev.extend(order[:half])
        held.extend(order[half:])
        sizes.append([len(order), half, len(order) - half])
    need(len(dev) == len(held) == 18 and not set(dev) & set(held) and set(dev + held) == set(grouped),
         'invalid fixed root split')
    # Digest of canonical assignment trace; no root IDs or version-specific rows published.
    b = json.dumps({'development': sorted(dev), 'held': sorted(held)}, sort_keys=True, separators=(',', ':')).encode('ascii')
    receipt['split_sha256'] = hashlib.sha256(b).hexdigest()
    receipt['split_stratum_sizes'] = sorted(sizes)
    return [grouped[i] for i in dev], [grouped[i] for i in held]


def root_eval(root, shared, coverage, ops):
    count_state = bytearray(8)
    fifo_state = 0
    full_bin, full_exact = [], []
    scores = {k: [] for k in NAMES}
    after_overflow = {k: [] for k in NAMES}
    paid = 0  # evaluator-only overflow tracking; not an actor input
    coverage['first_trial_' + root[1][1].lower()] += 1
    for t in range(2, 51):
        # Current score is the preceding observed value, even if t1 outcome was intentionally not used.
        c = root[t][0]
        s = root[t - 1][2]
        b = bin_of(c)
        p0 = shared[3 * b + sign_of(s) + 1]
        p = (p0, counts_predict(count_state, b, p0), fifo_predict(fifo_state, b, p0),
             full_bin_predict(full_bin, b, p0), full_exact_predict(full_exact, c, p0))
        need(all(0 < n < 1 for n in p), 'invalid probability')
        coverage['forecast_rows'] += 1
        need(p[1] == p[3], 'summary differs from full binned arithmetic')
        coverage['full_bin_equal_forecasts'] += 1
        ops['counts_cells_read'] += 2
        ops['fifo_entries_read'] += fifo_length(fifo_state)
        ops['full_bin_entries_read'] += 2 * len(full_bin)  # two explicit sum scans
        ops['full_exact_entries_read'] += len(full_exact)
        # All five forecasts computed BEFORE releasing actual choice/outcome.
        choice, point = root[t][1], root[t][2]
        prior = s
        delta = point - prior
        if choice == 'REJECT':
            need(delta == 0, 'held reject delta not zero')
            coverage['reject_label_unobserved'] += 1
            continue
        need(choice == 'ACCEPT' and delta in (-1, 1), 'held accept delta invalid')
        y = int(delta == 1)
        coverage['accept_positive' if y else 'accept_negative'] += 1
        for i, name in enumerate(NAMES):
            loss = (p[i] - y)**2
            # Exact Fractions for every gated arm. Exact-C p is also rational,
            # but its long-denominator sums are descriptive, converted to float only here.
            score = float(loss) if name == 'full_exact_c' else loss
            scores[name].append(score)
            if paid >= 20:
                after_overflow[name].append(score)
        # All actor updates happen after the actual paid return, never on rejected labels.
        counts_receive(count_state, b, y)
        fifo_state = fifo_receive(fifo_state, b, y)
        full_bin.append((b, y))
        full_exact.append((c, y))
        paid += 1
        need(sum(count_state) == paid and len(full_bin) == paid and fifo_length(fifo_state) == min(paid, 19),
             'evidence payload invariant')
        ops['accept_updates_per_memory_arm'] += 1
    need(all(len(v) == paid for v in scores.values()), 'unpaired score denominator')
    need(all(len(v) == max(0, paid - 20) for v in after_overflow.values()), 'post-overflow score denominator')
    return scores, after_overflow, paid, sys.getsizeof(count_state), sys.getsizeof(fifo_state)


def sum_values(x, name):
    return math.fsum(x) if name == 'full_exact_c' else sum(x, F(0))


def mean_values(x, name):
    return sum_values(x, name) / len(x)


def number(x):
    if isinstance(x, F):
        return {'exact': str(x), 'decimal': float(x)}
    return {'decimal': x}


def group_metrics(group):
    results, root_means = {}, {}
    for name in NAMES:
        scored = [r[name] for r in group if r[name]]
        vals = [mean_values(v, name) for v in scored]
        root_means[name] = vals
        flat = [x for rows in scored for x in rows]
        results[name] = {'scored_roots': len(scored), 'rows': len(flat),
                         'macro_brier': number(mean_values(vals, name)) if vals else None,
                         'micro_brier': number(mean_values(flat, name)) if flat else None,
                         'worst_root_brier': number(max(vals)) if vals else None}
    return results, root_means


def paired_improvement(means, baseline):
    diff = [float(a - b) for a, b in zip(means[baseline], means['counts8'], strict=True)]
    if not diff:
        return {'roots': 0, 'mean': None, 'SE': None, 'mean_minus_2SE': None, 'mean_plus_2SE': None}
    avg = statistics.mean(diff)
    se = statistics.stdev(diff) / math.sqrt(len(diff)) if len(diff) > 1 else None
    return {'roots': len(diff), 'mean': avg, 'SE': se,
            'mean_minus_2SE': avg - 2 * se if se is not None else None,
            'mean_plus_2SE': avg + 2 * se if se is not None else None}


def evaluate(source, result, out):
    result['stage'] = 'projected_source'
    grouped, versions = load_projected(source, result)
    result['stage'] = 'fixed_split'
    dev, held = split(grouped, versions, result)
    result['stage'] = 'development_calibration'
    shared, cells, packed, development = baseline_counts(dev)
    result['development'] = dict(development)
    result['shared_p0_cells_neg_pos'] = cells
    result['shared_p0_table_sha256'] = hashlib.sha256(packed).hexdigest()
    result['shared_p0_logical_count_bytes'] = len(packed)
    result['stage'] = 'held_forecasts'
    coverage = collections.Counter()
    ops = collections.Counter()
    all_group, post_group, paid = [], [], []
    count_object, fifo_object = 0, 0
    private = []
    for index, root in enumerate(held):
        previous = coverage.copy()
        all_scores, post_scores, n, a, f = root_eval(root, shared, coverage, ops)
        all_group.append(all_scores)
        post_group.append(post_scores)
        paid.append(n)
        count_object = max(count_object, a)
        fifo_object = max(fifo_object, f)
        def root_summary(values):
            return {name: {'rows': len(values[name]), 'brier_sum': number(sum_values(values[name], name))}
                    for name in NAMES}
        private.append({'anonymous_split_order': index + 1, 'counts': dict(coverage - previous),
                        'all': root_summary(all_scores), 'post_overflow': root_summary(post_scores)})
    result['held_coverage'] = dict(coverage)
    need(len(all_group) == 18 and coverage['forecast_rows'] == 882 and
         coverage['accept_positive'] + coverage['accept_negative'] + coverage['reject_label_unobserved'] == 882,
         'held coverage failed')
    result['state_cost'] = {'counts_logical_bytes': 8, 'fifo_logical_bytes': 8, 'fifo_capacity': 19,
                            'max_full_history_receipts': max(paid), 'counts_example_object_bytes': count_object,
                            'fifo_final_int_object_bytes': fifo_object, 'operations': dict(ops)}
    result['held_roots_crossing_overflow'] = sum(n >= 20 for n in paid)
    result['held_roots_scored_after_overflow'] = sum(n >= 21 for n in paid)
    result['held_roots_without_scored_accept'] = sum(n == 0 for n in paid)
    result['all_held'], means = group_metrics(all_group)
    result['post_overflow'], post_means = group_metrics(post_group)
    result['paired_descriptive'] = {
        'all_vs_current': paired_improvement(means, 'current'),
        'all_vs_fifo': paired_improvement(means, 'fifo8'),
        'post_overflow_vs_fifo': paired_improvement(post_means, 'fifo8')}
    any_all = bool(means['counts8'])
    any_post = bool(post_means['counts8'])
    gates = {
        'all_roots_scored': len(means['counts8']) == 18,
        'full_bin_exact_all_forecasts': coverage['full_bin_equal_forecasts'] == 882,
        'six_post_overflow_roots': len(post_means['counts8']) >= 6,
        'strict_all_vs_current': any_all and mean_values(means['counts8'], 'counts8') < mean_values(means['current'], 'current'),
        'strict_all_vs_fifo': any_all and mean_values(means['counts8'], 'counts8') < mean_values(means['fifo8'], 'fifo8'),
        'strict_post_vs_fifo': any_post and mean_values(post_means['counts8'], 'counts8') < mean_values(post_means['fifo8'], 'fifo8'),
        'worst_no_worse_than_fifo': any_all and max(means['counts8']) <= max(means['fifo8'])}
    result['gates'] = gates
    # Private, per-root aggregates for independent math audit; no row/ID/choice sequence.
    private_bytes = (json.dumps(private, sort_keys=True, separators=(',', ':')) + '\n').encode('ascii')
    need(len(private_bytes) <= CAP, 'private aggregate receipt cap')
    private_path = out / 'private-root-audit.json'
    with private_path.open('xb') as f:
        f.write(private_bytes)
    need(private_path.stat().st_mode & 0o777 == 0o600, 'private aggregate receipt permissions')
    result['private_root_audit_sha256'] = hashlib.sha256(private_bytes).hexdigest()
    result['private_root_audit_bytes'] = len(private_bytes)
    result['pass'] = all(gates.values())
    result['stage'] = 'complete'


def main(source, out):
    start = time.monotonic()
    result = {'prereg': PRE, 'code_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              'source_admission': 'fbf72fb41bd8f33c8197332004341ecdb2fad16b',
              'expected_held_raw_rows': 900, 'expected_held_forecasts': 882, 'expected_t1_unknown': 18, 'pass': False}
    try:
        evaluate(source, result, out)
    except Exception as exc:
        # GateFailure uses fixed text only; do not echo parser/remote/raw values.
        result['failure'] = str(exc) if isinstance(exc, GateFailure) else type(exc).__name__
    finally:
        u = resource.getrusage(resource.RUSAGE_SELF)
        result['resources'] = {'cpu_affinity': sorted(os.sched_getaffinity(0)), 'cpu_limit_s': resource.getrlimit(resource.RLIMIT_CPU)[0],
                               'elapsed_s': time.monotonic() - start, 'rss_linux_kib': u.ru_maxrss, 'receipt_cap_bytes': CAP}
        b = (json.dumps(result, sort_keys=True, separators=(',', ':')) + '\n').encode('ascii')
        need(len(b) <= CAP, 'receipt size exceeded')
        with (out / 'receipt.json').open('xb') as f:
            f.write(b)
    return int(result['stage'] != 'complete')


if __name__ == '__main__':
    assert len(sys.argv) == 3 and sys.flags.isolated and sys.dont_write_bytecode
    os.umask(0o077)
    out = Path(sys.argv[2])
    out.mkdir(mode=0o700, exist_ok=False)
    os.sched_setaffinity(0, {min(os.sched_getaffinity(0))})
    maxcpu = min(90, *(n for n in resource.getrlimit(resource.RLIMIT_CPU) if n != resource.RLIM_INFINITY), 90)
    resource.setrlimit(resource.RLIMIT_CPU, (maxcpu, maxcpu))
    signal.alarm(90)
    sys.exit(main(Path(sys.argv[1]), out))
