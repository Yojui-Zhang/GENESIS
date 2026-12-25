"""BP01: one fixed finite-provenance fixture, no production changes."""
import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import resource
import signal
import sys
import time

# Bounds for generated files; launcher has separate small stdout/time receipts.
CAP = 131072
PRE = 'ec71c1c5b000a16be75cd2bb791e63853986b635'
SOURCE_SHA = 'bc774d4cb98228a9494fd5c9af91b265cd6458f283014ae280c5a9b2755f8604'
K = 2
L = math.log(.9 / (1 - .9))
FIXTURE = {
    'P+': (('A', True), ('B', False), ('C', False), ('D', True), ('A', True)),
    'Q+': (('E', True), ('B', False), ('C', False), ('D', True), ('A', True)),
    'P-': (('A', True), ('B', False), ('C', False), ('D', True), ('A', False)),
    'Q-': (('E', True), ('B', False), ('C', False), ('D', True), ('A', False)),
    'control': (('A', True), ('A', True), (None, False), ('A', False)),
}
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()


def reference_rows(module, np, seq):
    """Actually invoke the original generator once for each full sequence.
    Membership shadow is assessor metadata, not exposed to bounded actors."""
    stream = module.evidence_history(np.zeros(1), ((k, np.array([v], dtype=bool)) for k, v in seq))
    seen = {}
    for t, (root, cue) in enumerate(seq):
        action = ('missing' if root is None else 'add' if root not in seen
                  else 'copy' if seen[root] == cue else 'conflict')
        row = {'t': t + 1, 'root': root, 'cue': cue, 'scope': 'lifetime', 'action': action,
               'retired': None, 'sealed': False}
        try:
            p = float(next(stream)[0])
        except ValueError as error:
            if action != 'conflict' or str(error) != 'conflicting copy':
                raise
            row.update(posterior=None, decision=None, error=str(error))
        else:
            assert action != 'conflict'
            if action == 'add':
                seen[root] = cue
            row.update(posterior=p, decision=int(module.decide(p)), error=None)
        row.update(slots=list(seen.items()), count=len(seen))
        yield row
        if row['error']:
            assert t == len(seq) - 1
            return
    assert next(stream, None) is None


def bounded_rows(module, np, seq, arm):
    """Only the policy's own root slots, odds, seal, and one new receipt."""
    slots = {}   # insertion order, copies never refresh
    odds = 0.
    sealed = False
    for t, (root, cue) in enumerate(seq):
        before_seal = sealed
        retired, error = None, None
        if root is None:
            action = 'missing'
        elif root in slots:
            action = 'copy' if slots[root] == cue else 'conflict'
            if action == 'conflict':
                error = 'conflicting copy'
        elif arm == 'sealed' and (sealed or len(slots) == K):
            action = 'unresolved_novelty' if sealed else 'overflow_unresolved'
            sealed = True
        else:
            action = 'add' if arm == 'sealed' else 'assumed_new' if arm == 'naive' else 'window_add'
            if len(slots) == K:
                old = next(iter(slots))
                vote = slots.pop(old)
                term = L if vote else -L
                retired = {'root': old, 'cue': vote, 'term_log_odds': term, 'term_removed': arm == 'rolling'}
                if arm == 'rolling':
                    odds -= term
            slots[root] = cue
            odds += L if cue else -L
        p = float(module.belief(odds))
        if arm == 'rolling':
            scope = 'window'
            assert abs(odds - sum(L if bit else -L for bit in slots.values())) < 1e-12
        elif arm == 'naive':
            scope = 'claimed_lifetime_unproven'
        else:
            scope = 'exact_prefix_not_lifetime' if sealed else 'lifetime'
        posterior = None if error or sealed else p
        decision = None if error else -1 if sealed else int(module.decide(p))
        yield {'t': t + 1, 'root': root, 'cue': cue, 'scope': scope, 'action': action, 'error': error,
               'slots': list(slots.items()), 'count': len(slots), 'sealed_before': before_seal, 'sealed': sealed,
               'retired': retired, 'sum_log_odds': odds, 'internal_value': p, 'posterior': posterior,
               'decision': decision}
        if error:
            assert t == len(seq) - 1
            return


def verify(rows):
    """Predictions/calculations from preregistration, not another fitted policy."""
    def near(p, q):
        assert p is not None and abs(p - q) <= 1e-12, (p, q)

    for name, seq in FIXTURE.items():
        ref, naive, sealed, rolling = (rows[name][a] for a in ('reference', 'naive', 'sealed', 'rolling'))
        assert all(len(a) == len(seq) for a in (ref, naive, sealed, rolling))
        for arm in (naive, sealed, rolling):
            assert all(x['count'] <= K for x in arm)
            assert all(x['sealed'] is False for x in arm) if arm is not sealed else True
        if name == 'control':
            for arm in (ref, naive, sealed, rolling):
                assert [x['action'] for x in arm[1:]] == ['copy', 'missing', 'conflict']
                for x in arm[:3]:
                    near(x['posterior'], .9)
                assert arm[-1]['error'] == 'conflicting copy' and arm[-1]['posterior'] is None
            continue
        for arm in (ref, naive, sealed, rolling):
            near(arm[0]['posterior'], .9)
            near(arm[1]['posterior'], .5)
        for arm in (ref, naive):
            near(arm[2]['posterior'], .1)
            near(arm[3]['posterior'], .5)
        near(rolling[2]['posterior'], 1 / 82)
        near(rolling[3]['posterior'], .5)
        for arm in (naive, rolling):
            assert arm[3]['slots'] == [('C', False), ('D', True)]
            assert arm[4]['retired']['root'] == 'C'
            assert arm[4]['retired']['term_removed'] == (arm is rolling)
        assert sealed[2]['action'] == 'overflow_unresolved' and sealed[3]['action'] == 'unresolved_novelty'
        for x in sealed[2:]:
            assert x['sealed'] and x['count'] == K and x['posterior'] is None
            assert x['scope'] == 'exact_prefix_not_lifetime'
            near(x['internal_value'], .5)
            assert x['decision'] == (None if x['error'] else -1)
        if name == 'P-':
            assert ref[4]['error'] == sealed[4]['error'] == 'conflicting copy'
            assert ref[4]['posterior'] is None
        else:
            expected = {'P+': .5, 'Q+': .9, 'Q-': .1}[name]
            near(ref[4]['posterior'], expected)
            assert ref[4]['decision'] == {'P+': -1, 'Q+': 1, 'Q-': 0}[name]
            assert sealed[4]['action'] == ('copy' if name == 'P+' else 'unresolved_novelty')
        assert naive[4]['action'] == 'assumed_new' and rolling[4]['action'] == 'window_add'
        near(naive[4]['posterior'], .9 if name.endswith('+') else .1)
        near(rolling[4]['posterior'], 81 / 82 if name.endswith('+') else .5)
    # Two compressed states equal BEFORE the legal common next receipt.
    for arm in ('naive', 'rolling'):
        p, q = (rows[name][arm][3] for name in ('P+', 'Q+'))
        assert (p['slots'], p['sum_log_odds']) == (q['slots'], q['sum_log_odds'])
    assert sum(map(len, FIXTURE.values())) == 24


def main(out):
    start = time.monotonic()
    result = {'prereg': PRE, 'code_sha256': sha(Path(__file__)), 'K': K, 'rows': {}, 'passed': False}
    try:
        source = Path(__file__).resolve().parents[2] / 'genesis_lite/world/identity_belief.py'
        result['source_sha256'] = sha(source)
        assert result['source_sha256'] == SOURCE_SHA
        assert sys.flags.isolated and sys.dont_write_bytecode and not sys.flags.optimize
        assert sys.version_info[:3] == (3, 12, 2)
        import numpy as np
        assert np.__version__ == '2.1.3'
        result.update(python=sys.version, numpy=np.__version__)
        spec = importlib.util.spec_from_file_location('bp01_original', source)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        for name, seq in FIXTURE.items():
            result['rows'][name] = {}
            for arm in ('reference', 'naive', 'sealed', 'rolling'):
                sink = result['rows'][name][arm] = []
                iterator = reference_rows(module, np, seq) if arm == 'reference' else bounded_rows(module, np, seq, arm)
                for row in iterator:
                    sink.append(row)
        verify(result['rows'])
        result['passed'] = True
    except Exception as exc:
        result['failure'] = repr(exc)[:2048]
        raise
    finally:
        u = resource.getrusage(resource.RUSAGE_SELF)
        result['resources'] = {'affinity': sorted(os.sched_getaffinity(0)), 'cpu_limit_s': resource.getrlimit(resource.RLIMIT_CPU)[0],
                               'elapsed_s': time.monotonic() - start, 'user_s': u.ru_utime, 'sys_s': u.ru_stime,
                               'maxrss_linux_kib': u.ru_maxrss, 'output_cap_bytes': CAP}
        b = (json.dumps(result, sort_keys=True, separators=(',', ':')) + '\n').encode('ascii')
        if len(b) > CAP:
            raise ValueError('result exceeds output cap')
        with (out / 'result.json').open('xb') as f:
            f.write(b)


if __name__ == '__main__':
    assert len(sys.argv) == 2
    out = Path(sys.argv[1])
    out.mkdir(exist_ok=False)
    os.sched_setaffinity(0, {min(os.sched_getaffinity(0))})
    ceiling = min(90, *(x for x in resource.getrlimit(resource.RLIMIT_CPU) if x != resource.RLIM_INFINITY), 90)
    resource.setrlimit(resource.RLIMIT_CPU, (ceiling, ceiling))
    signal.alarm(90)
    main(out)
