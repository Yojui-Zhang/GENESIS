"""Independent finite symbolic analysis only; never imports/executes candidate."""
from itertools import permutations,product
from collections import Counter,defaultdict
from fractions import Fraction
H=tuple(product(permutations(range(3)),(0,1)))
P=tuple(product(range(3),repeat=2))
def evalh(h,p):
    m,d=H[h];res=(m[p[0]],m[p[1]])
    return res[::-1] if d else res
def bins(S,q):
    ans=defaultdict(set)
    for h in S: ans[evalh(h,q)].add(h)
    return tuple(frozenset(x) for x in ans.values())
def unordered(p):return tuple(sorted(p))
# Full finite closure from any consistent complete actual demonstration, no
# contradictory observations used to fabricate a useful query.
full=frozenset(range(12))
seen={full};todo=[full]
while todo:
    S=todo.pop()
    for p in P:
        for B in bins(S,p):
            if B not in seen:seen.add(B);todo.append(B)
def fmt(x):return str(x)
stats=Counter();groups=defaultdict(Counter);examples={}
for S in sorted(seen,key=lambda x:(len(x),tuple(sorted(x)))):
    if len(S) in (1,12):continue
    for target in P:
        if len(bins(S,target))<2:continue
        choices=[q for q in P if unordered(q)!=unordered(target)]
        # A demonstrated expression always has a unique output within S.
        # Hence a query reducing S cannot be a repetition or reverse-equivalent
        # of a true prior demo. Count all nonrepeat possibilities via origin
        # one-demo/consistent history below, not assume every deterministic
        # query was actually taught.
        wins=[q for q in choices if all(len(b)==1 for b in bins(S,q))]
        worst={q:max(map(len,bins(S,q))) for q in choices}
        prob=Fraction(len(wins),len(choices))
        key=(len(S),target[0]==target[1],len(choices),len(wins))
        groups[key]['count']+=1
        stats['partial_target_states']+=1
        stats['with_some_singleton_query']+=bool(wins)
        stats['with_nonuniform_query_outcomes']+=len(set(worst.values()))>1
        stats['with_mixed_success']+=0<len(wins)<len(choices)
        if wins: stats['B2_sum']+=prob
        examples.setdefault(key,(tuple(sorted(S)),target,tuple(wins),worst))
# Exact population of one partial prior demo and genuine target ambiguity,
# considering every possible actual true teacher, not generated cohort.
one=defaultdict(Counter);alln=0;totalp=Fraction()
for truth,prior,t in product(range(12),P,P):
    S=frozenset(h for h in range(12) if evalh(h,prior)==evalh(truth,prior))
    if len(bins(S,t))<2:continue
    choices=[q for q in P if unordered(q)!=unordered(t)]
    nonrepeat=[q for q in choices if unordered(q)!=unordered(prior)]
    wins=[q for q in choices if all(len(b)==1 for b in bins(S,q))]
    wn=[q for q in nonrepeat if q in wins]
    k=('SELF' if prior[0]==prior[1] else 'DISTINCT','SELF' if t[0]==t[1] else 'DISTINCT',len(S),len(choices),len(wins),len(nonrepeat),len(wn))
    one[k]['count']+=1
    alln+=1;totalp+=Fraction(len(wins),len(choices))
print('closure_size_distribution',sorted(Counter(map(len,seen)).items()))
print('partial_target_aggregate',dict(stats))
for k,v in sorted(groups.items()):print('closure',k,dict(v),'example',examples[k])
for k,v in sorted(one.items()):print('one_demo',k,dict(v))
print('one_demo_weighted_exact_B2',alln,str(totalp/alln))
