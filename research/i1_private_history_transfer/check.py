"""T01: exact, offline decision identifiability; no world/probe imports or writes."""
import json
import struct
from fractions import Fraction as F

D = struct.Struct('>BBhHHH')
SIGNS = (-1, 1)


def position(mechanism, s, t):
    if mechanism == 'C':
        return s * (t - 11)
    if mechanism == 'E':
        return s * (6 - 3 * abs(t - 9))
    if mechanism == 'L':
        return s * (F(1, 2) - abs(t - F(23, 2)))
    raise ValueError(mechanism)


def frame(mechanism, s, t):
    x = position(mechanism, s, t)
    assert x == int(x) and -2000 <= x <= 2000
    return D.pack(ord('D'), 1, int(x), t, t + 1, t + 1)


def decode(raw):
    d, version, mm, acquired, ready, actual = D.unpack(raw)
    assert (d, version) == (ord('D'), 1) and ready == actual == acquired + 1
    return acquired, mm


def bounded(old_mm, current_mm):
    # One old signed position; no root, wall, score, clock or transport nonce.
    return int(old_mm is not None and current_mm < old_mm)


def decisions(first, current, catalog):
    t, old = decode(first)
    end, now = decode(current)
    assert t in (5, 9) and (end, now) == (11, 0) and t + 1 < end
    # Same-visible-information exact catalog comparator. Independent inverse table
    # and loss inequality; never selects a hypothesis by its true generating ID.
    possible = set()
    for s in SIGNS:
        for mech, expected_old, v in (
                ('C', s * (t - 11), s), ('E', s * (-6 if t == 5 else 6), -3 * s),
                ('L', s * (t - 11), -s)):
            if mech in catalog and expected_old == old:
                possible.add(int(8 * v + 5 < 0))
    assert possible
    return {'fixed': 0, 'reset': bounded(None, now), 'keep': bounded(old, now),
            'support': next(iter(possible)) if len(possible) == 1 else None}


def measure(rows, arm):
    ok = sum(r['actions'][arm] == r['best'] for r in rows)
    unknown = sum(r['actions'][arm] is None for r in rows)
    # Regret conditional on an actual 0/1 answer; abstention is not free success.
    regret = sum(r['loss'][r['actions'][arm]] - min(r['loss']) for r in rows
                 if r['actions'][arm] is not None)
    return {'right': ok, 'wrong': len(rows) - ok - unknown, 'unknown': unknown,
            'answered': len(rows) - unknown, 'regret_on_answers': regret}


def experiment(catalog, t):
    rows = []
    for s in SIGNS:
        for mech in catalog:
            tape = tuple(frame(mech, s, i) for i in (t, 11))
            actions = decisions(*tape, catalog)  # predictions sealed before scoring
            v = 4 * (position(mech, s, 12) - position(mech, s, F(47, 4)))
            assert v == int(v)
            loss = [int(4 * (v + b) ** 2 + b) for b in (0, 1)]
            assert loss[0] != loss[1]
            rows.append(dict(s=s, mech=mech, tape=tape, actions=actions,
                             best=loss.index(min(loss)), loss=loss))

    # Same-input pairs must agree including forced options. All arms stateless
    # between cases; re-iterating reversed cases checks order/phase independence.
    for r in reversed(rows):
        assert decisions(*r['tape'], catalog) == r['actions']
    pair = ('C', 'E') if t == 5 else (('C', 'L') if 'L' in catalog else None)
    if pair:
        twins = [r for r in rows if r['mech'] in pair]
        for s in SIGNS:
            a, b = [r for r in twins if r['s'] == s]
            assert a['tape'] == b['tape'] and a['best'] != b['best']
            assert a['actions'] == b['actions'] and a['actions']['support'] is None
        for arm in ('fixed', 'reset', 'keep'):
            assert measure(twins, arm)['right'] * 2 == len(twins)
    if (catalog, t) == ('CE', 9):
        assert all(r['actions']['support'] == r['actions']['keep'] == r['best'] for r in rows)
        for s in SIGNS:
            subset = [r for r in rows if r['s'] == s]
            assert measure(subset, 'keep')['right'] >= measure(subset, 'reset')['right']
        assert 4 * (measure(rows, 'keep')['right'] - measure(rows, 'reset')['right']) >= len(rows)

    arms = list(rows[0]['actions'])
    return {'catalog': catalog, 'older_tick': t, 'cases': len(rows),
            'two_frames_bytes_per_case': D.size * 2,
            'totals': {a: measure(rows, a) for a in arms},
            'worst_root_right': {a: min(measure([r for r in rows if r['s'] == s], a)['right']
                                        for s in SIGNS) for a in arms},
            'per_root_denominator': len(catalog),
            'cases_by_mirror_mechanism': [
                {'s': r['s'], 'mech': r['mech'], 'D_hex': [b.hex() for b in r['tape']],
                 'choice': r['actions'], 'best': r['best'], 'loss_0_1': r['loss']} for r in rows]}


if __name__ == '__main__':
    print(json.dumps([experiment('CE', 5), experiment('CE', 9), experiment('CEL', 9)],
                     indent=2, sort_keys=True))
