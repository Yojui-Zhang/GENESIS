"""PE2: exact partial identification, randomized assignment with censored outcomes."""
from collections import Counter
from fractions import Fraction as F

COST = F(1,2)


def law(missing_success):
    return {(1,1):F(1,4), (0,1):F(1,4),
            (1,0):missing_success, (0,0):F(1,2)-missing_success}


def observed(data, followup):
    out = Counter()
    for (y,r),mass in data.items():
        for act in (0,1):
            for coin in (0,1):
                audited = act and followup and not r and coin
                # Outcome on no-act is factual zero, not a Y(1) label.
                result = (y if r else None) if act else 0
                out[act, act*COST, result, int(audited), y if audited else None] += mass/4
    assert sum(out.values())==1
    return out


def masses(log):
    s=f=m=audit_yes=audit_total=F(0)
    for (act,fee,result,audit,label),mass in log.items():
        if not act:
            continue
        # Known randomized action probability = 1/2, full root denominator.
        w=mass*2
        if result is None:
            m+=w
        elif result==1:
            s+=w
        else:
            f+=w
        if audit:
            audit_yes+=w*label
            audit_total+=w
    assert s+f+m==1
    return s,f,m,audit_yes,audit_total


def bounds(s,f,m):
    assert s+f+m==1
    lo,hi=s-COST,s+m-COST
    # Construct the two admissible endpoint completions of the unobserved outcome.
    for ymiss,expected in ((F(0),lo),(m,hi)):
        completed = {(1,1):s,(0,1):f,(1,0):ymiss,(0,0):m-ymiss}
        assert sum(completed.values())==1 and min(completed.values())>=0
        assert sum(w for (y,r),w in completed.items() if y)-COST==expected
    return lo,hi


def main():
    previous=previous_audited=None
    for tag,x in (('A',F(3,8)),('B',F(1,8))):
        d=law(x)
        assert len(d)==4 and sum(d.values())==1 and min(d.values())>0
        q=sum(w for (y,r),w in d.items() if y)
        log=observed(d,False)
        checked=observed(d,True)
        s,f,m,_,_=masses(log)
        aa,bb,mm,k,n=masses(checked)
        assert (s,f,m)==(aa,bb,mm)==(F(1,4),F(1,4),F(1,2))
        assert n==m/2
        naive=s/(s+f)
        incorrectly_weighted=s/F(1,2)
        exact=s+2*k
        assert naive==incorrectly_weighted==F(1,2) and exact==q
        print(tag,'true p(Y=1 | do-act)',q,'true delta versus no-act',q-COST)
        print('  full-root acted: 1/2; no-act: 1/2;',
              'known success/fail/missing conditional act',s,f,m)
        print('  complete case & incorrect marginal weighting',naive,incorrectly_weighted,
              'calibration observed Y-p',naive-F(1,2),'truth',q-F(1,2))
        print('  missing-subgroup audited mass / recovered success / restored delta',
              n,exact,exact-COST)
        if previous is not None:
            assert previous==log and previous_audited!=checked
        previous,previous_audited=log,checked
    print('Shared full log:')
    for row,w in previous.items():
        print(row,w)
    for s,f,m in ((F(1,4),F(1,4),F(1,2)),(F(5,8),F(1,8),F(1,4)),(F(1,8),F(5,8),F(1,4))):
        lo,hi=bounds(s,f,m)
        verdict='positive' if lo>0 else 'negative' if hi<0 else 'unidentified'
        print('s/f/m',s,f,m,'sharp delta bounds',lo,hi,verdict)
    assert bounds(F(1,4),F(1,4),F(1,2))==(F(-1,4),F(1,4))
    assert bounds(F(5,8),F(1,8),F(1,4))[0]>0
    assert bounds(F(1,8),F(5,8),F(1,4))[1]<0


if __name__=='__main__':
    main()
