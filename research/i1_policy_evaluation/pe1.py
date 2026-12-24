"""PE1: exact finite distribution, no world permissions or external inputs."""
from collections import Counter
from fractions import Fraction as F
from itertools import product

COST = F(1, 2)
MODES = ('b', 'audit-noact', 'audit-label', 'random-action')


def population(q):
    for x,y in product((0,1), repeat=2):
        p = F(3,4) if x == 0 else q
        yield x,y,(p if y else 1-p)/2


def logged(mode, q):
    data = Counter()
    for x,y,mass in population(q):
        # Coin independent of the hidden Y, same law for both mechanisms.
        for coin in (0,1):
            act = x == 0 or (mode == 'random-action' and coin)
            audit = x == 1 and coin and mode.startswith('audit-')
            result = y if act else 0  # actual no-op has known zero utility
            label = y if act or (audit and mode=='audit-label') else None
            # Complete visible tuple: x, action, cost, actual outcome, audit, Y1-label.
            data[x,int(act),COST*act,result,int(audit),label] += mass/2
    assert sum(data.values()) == 1
    return data


def true_values(q):
    b = p = F(0)
    effects = Counter()
    for x,y,mass in population(q):
        b_x = (y-COST) if x==0 else F(0)
        p_x = y-COST
        b += mass*b_x
        p += mass*p_x
        effects[x] += 2*mass*(p_x-b_x)
    return b,p,effects


def factual(data):
    utility = sum((outcome-fee)*mass for (x,act,fee,outcome,audit,label),mass in data.items())
    acting = sum(m for (x,act,*_),m in data.items() if act)
    successes = sum(m for (x,act,fee,outcome,*_),m in data.items() if act and outcome)
    fails = acting-successes
    missing = sum(m for (*_,label),m in data.items() if label is None)
    return utility,acting,1-acting,successes,fails,missing


def label_estimate(mode, data):
    # P(label=present|X) coincides with action propensity only in random-action.
    assert mode in ('audit-label','random-action')
    total_y = total_b = n = naive_y = F(0)
    for (x,act,fee,outcome,audit,label),mass in data.items():
        if label is None:
            continue
        prob = F(1) if x==0 else F(1,2)
        total_y += mass*label/prob
        if x==0:
            total_b += mass*(label-COST)/prob
        n += mass
        naive_y += mass*label
    return total_b, total_y-COST, naive_y/n


def main():
    results = {}
    for q in (F(3,4),F(1,4)):
        b,p,effects = true_values(q)
        assert sum(w for x,y,w in population(q))==1
        assert len(list(population(q)))==4 and min(w for x,y,w in population(q))>0
        print('q(X=1):',q,'true b',b,'pi',p,'delta',p-b,
              'conditional effects',effects[0],effects[1], 'worst',min(effects.values()))
        assert b==F(1,8) and p-b == (q-COST)/2
        for mode in MODES:
            data = logged(mode,q)
            results[mode,q] = data
            fact = factual(data)
            print(mode, 'actual utility/act/skip/success/fail/Y1-missing',*fact)
            if mode in ('b','audit-noact'):
                assert fact==(F(1,8),F(1,2),F(1,2),F(3,8),F(1,8),F(1,2))
            if mode in ('audit-label','random-action'):
                bb,pp,naive = label_estimate(mode,data)
                assert (bb,pp)==(b,p)
                print('  inverse-probability b/pi',bb,pp, 'naive complete-case avg Y',naive)
    for mode in MODES:
        equal = results[mode,F(3,4)] == results[mode,F(1,4)]
        assert equal == (mode in ('b','audit-noact'))
        print(mode,'full observable distribution equal',equal)
    print('Shared b complete rows (X,act,cost,actual result,audit,Y1 label):')
    for row,mass in results['b',F(3,4)].items():
        print(row,mass)
    print('Sharp unsupported gain bounds:', (F(0)-COST)/2, (F(1)-COST)/2)
    assert true_values(F(3,4))[1]-true_values(F(3,4))[0] > 0
    assert true_values(F(1,4))[1]-true_values(F(1,4))[0] < 0


if __name__=='__main__':
    main()
