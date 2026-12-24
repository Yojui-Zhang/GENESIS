"""Exact C2 counterexample; both laws are public distributions, not data."""
from fractions import Fraction as F
from itertools import combinations, product

S = (-1, 1)
PRICE = F(1, 16)


def law(t):
    data = {}
    for h,e,c,v in product(S, repeat=4):
        pair = (e == h, c == h)
        size, v_ok = {(True,True):(9,t), (True,False):(3,9-t),
                      (False,True):(3,9-t), (False,False):(1,t-6)}[pair]
        data[h,e,c,v] = (v_ok if h == v else size - v_ok)/32
    return data


def evaluate(d, early):
    # Exact backward optimization. m gives *joint* masses, not normalized
    # posteriors. Multiplying conditional price by scope mass keeps units.
    def m(e,c,v):
        return {h:sum(w for (hh,ee,cc,vv),w in d.items() if hh==h and cc==c
                      and (e is None or ee==e) and (v is None or vv==v)) for h in S}
    policy = {}
    for e,c in product(S if early else (None,), S):
        raw = m(e,c,None)
        read = sum(max(m(e,c,v).values()) for v in S) - PRICE*sum(raw.values())
        policy[e,c] = read > max(raw.values())
    roots = {h:[F(0), F(0)] for h in S}
    for (h,e,c,v),w in d.items():
        seen_e = e if early else None
        buy = policy[seen_e,c]
        score = m(seen_e,c,v if buy else None)
        # Actual shared prefix has a deterministic choice even on ties.
        act = c if score[-1] == score[1] else max(S, key=score.get)
        roots[h][0] += 2*w*(act == h)
        roots[h][1] += 2*w*buy
    assert roots[-1] == roots[1]  # measured, not deduced by counting as iid
    hit, visits = roots[-1]
    net = hit - PRICE*(early + visits)
    return hit, visits, net, policy


def inspect(t):
    d = law(t)
    assert len(d)==16 and min(d.values())>0
    for h in S:
        tail = {k[1:]: 2*w for k,w in d.items() if k[0]==h}
        assert sum(tail.values())==1
        for dim in range(3):
            assert sum(w for k,w in tail.items() if k[dim]==h)==F(3,4)
        for i,j in combinations(range(3),2):
            for a,b in product(S,repeat=2):
                target = (3 if a==h else 1)*(3 if b==h else 1)
                assert sum(w for k,w in tail.items() if (k[i],k[j])==(a,b))==F(target,16)
    visible = {k:sum(d[h,*k] for h in S) for k in product(S,repeat=3)}
    # A paid masked dispute has matched target masses at identical E,C.
    for e in S:
        neg,pos = (sum(d[h,e,-e,v] for v in S) for h in S)
        assert neg==pos>0
    dispute = sum(w for (h,e,c,v),w in d.items() if e!=c)
    correct = sum(w for (h,e,c,v),w in d.items() if e!=c and v==h)/dispute
    no = evaluate(d, False)
    yes = evaluate(d, True)
    assert not any(no[3].values()) and no[:3] == (F(3,4),0,F(3,4))
    assert all(buy==(e!=c) for (e,c),buy in yes[3].items())
    print(f't={t}: V correct | dispute={correct}; masked disputed hit=1/2')
    print('  no E (hit/V count/net utility):', *no[:3])
    print('  buy E, optimal follow-up (hit/V count/net):', *yes[:3],
          'delta', yes[2]-no[2], 'worst-H hit', yes[0])
    return visible, yes[2]>no[2]


if __name__ == '__main__':
    a,qa = inspect(F(49,8))
    b,qb = inspect(F(55,8))
    assert a==b and qa and not qb
    print('Shared complete no-label tape probabilities (E,C,V):')
    for key in sorted(a):
        print(*key, a[key])
    print('Optimal ex ante purchase: A=buy, B=skip.')
