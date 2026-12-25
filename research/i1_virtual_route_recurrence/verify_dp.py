"""Independent exact Fraction verifier. No actor policy imports."""
from fractions import Fraction
from functools import lru_cache


@lru_cache(maxsize=None)
def minimum(n,a,b):
    if n==0:
        return Fraction(0)
    return min(action_values(n,a,b))


def action_values(n,a,b):
    assert 1<=n<=12 and 1<=a<=13 and 1<=b<=13 and a+b+n-1<=13
    p=Fraction(a,a+b)
    direct=36+minimum(n-1,a,b)
    probe=p*(28+minimum(n-1,a+1,b))+(1-p)*(38+minimum(n-1,a,b+1))
    return direct,probe


def verify(record,n,a,b):
    got_a,got_b,got_n,action,den,d,q=record
    assert (got_n,got_a,got_b)==(n,a,b)
    exact_d,exact_q=action_values(n,a,b)
    check_den=1
    for k in range(n):
        check_den*=a+b+k
    assert den==check_den and Fraction(d,den)==exact_d and Fraction(q,den)==exact_q
    assert action==int(exact_q<exact_d)
