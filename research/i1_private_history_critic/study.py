"""Exact offline C1 fixture. No world access, no training and no random trials."""
from fractions import Fraction as F
from itertools import product

SIGNS = (-1, 1)
P = F(3, 4)
# (hidden score target, previous, current, optional reading, exact joint mass)
def population():
    for h, e, c, v in product(SIGNS, repeat=4):
        q = F(1, 2)
        for reading in (e, c, v):
            q *= P if reading == h else 1 - P
        yield h, e, c, v, q


def oracle(prefix, fallback):
    """Known-law analytic comparator; query is (E or None, C, V or None)."""
    totals = dict.fromkeys(SIGNS, F(0))
    for h, e, c, v, mass in population():
        if all(x is None or x == y for x, y in zip(prefix, (e, c, v))):
            totals[h] += mass
    assert min(totals.values()) > 0  # never a unique certificate
    return fallback if totals[-1] == totals[1] else max(SIGNS, key=totals.get)


def terminal(e, c, v):
    # One bivalent previous sign across the E -> C cut. No row/ID/time/RNG.
    if e is None or e == c or v is None:
        return c
    return v


def choices(name, e, c, v):
    # Fractions give the precommitted schedule an address-free exact coin.
    if name == 'fixed+':
        return [(F(1), False, 1)]
    if name in ('current-reset', 'two', 'abstain-dispute'):
        if name == 'current-reset':
            return [(F(1), False, terminal(None, c, None))]
        decision = terminal(e, c, None) if name == 'two' or e == c else None
        return [(F(1), False, decision)]
    if name == 'precommitted':
        buy = F(3, 8)
        return [(buy, True, terminal(e, c, v)), (1-buy, False, terminal(e, c, None))]
    assert name in ('selective', 'selective-masked')
    buy = e != c
    received = v if buy and name == 'selective' else None
    return [(F(1), buy, terminal(e, c, received))]


def main():
    names = ('fixed+', 'current-reset', 'two', 'selective', 'selective-masked',
             'precommitted', 'abstain-dispute')
    hit, rate = {}, {}
    for name in names:
        rows = {h: [F(0), F(0), F(0), F(0)] for h in SIGNS}
        for h, e, c, v, mass in population():
            for prob, buy, action in choices(name, e, c, v):
                wt = mass * prob
                counts = rows[h]
                counts[0 if action == h else 2 if action is None else 1] += wt
                counts[3] += wt * buy
                if name not in ('fixed+', 'abstain-dispute'):
                    seen_e = None if name == 'current-reset' else e
                    seen_v = v if buy and name != 'selective-masked' else None
                    assert action == oracle((seen_e, c, seen_v), c)
            # Distinct actual purchases vs precommitted equal expectation.
            assert choices('selective', e,c,v)[0][1] == choices('selective-masked', e,c,v)[0][1]
        aggregate = tuple(sum(x) for x in zip(*rows.values()))
        assert sum(aggregate[:3]) == 1
        hit[name], rate[name] = aggregate[0], aggregate[3]
        fmt = lambda a: ' '.join(map(str, a))
        print(f'{name:18} H- [{fmt([2*z for z in rows[-1]])}]'
              f' H+ [{fmt([2*z for z in rows[1]])}]'
              f' pooled [{fmt(aggregate)}] worst-hit {2*min(x[0] for x in rows.values())}')
    assert rate['selective'] == rate['precommitted'] == F(3, 8)
    assert hit['current-reset'] == hit['two'] == P
    # For each C, even a C-only purchaser has no 0/1 accuracy gain from V.
    for sign in SIGNS:
        alt = base = mass = F(0)
        for h,e,c,v,q in population():
            if c != sign: continue
            mass += q
            base += q*(c == h)
            alt += q*(oracle((None, c, v), c) == h)
        assert base/mass == alt/mass == P
    # Equal complete visible histories on each masked dispute, opposite H.
    for e,c in ((-1,1), (1,-1)):
        d = {h:sum(q for hh,ee,cc,v,q in population() if (hh,ee,cc)==(h,e,c))
             for h in SIGNS}
        assert d[-1] == d[1] and d[c]/sum(d.values()) == F(1,2)
        print('masked disputed E,C',e,c,'target joint masses',d[-1],d[1],'hit 1/2')
    for price in (F(1,16), F(1,8)):
        for name in ('selective','selective-masked','precommitted'):
            gain = hit[name] - hit['current-reset']
            print('cost',price,name,'gross',gain,'net if E sunk',gain-rate[name]*price,
                  'net incl E',gain-(1+rate[name])*price)


if __name__ == '__main__':
    main()
