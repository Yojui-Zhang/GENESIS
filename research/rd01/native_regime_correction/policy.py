"""E35 immutable own-packet interval revision and common exact one-step control."""
from collections import Counter
from math import atan2, isfinite, pi
import struct
from typing import NamedTuple

PRIOR = (2., 10.)
A, B = .1025, .15
INVERSE_TOL, PRED_TOL = 2e-4, 2e-6


def clip(x, lower, upper):
    return min(upper, max(lower, x))


def f32(x):
    return struct.unpack(">f", struct.pack(">f", x))[0]


def own_ok(own):
    return (type(own) is tuple and len(own) == 3 and
            all(type(x) is float and isfinite(x) and f32(x) == x for x in own) and
            abs(own[0]) <= 1 and abs(own[1]) <= 1 and abs(own[2]) <= 8 and
            abs(own[0]**2 + own[1]**2 - 1) <= 2e-7)


def neighbours(x):
    """Nearest f32 to a bounded real candidate and both bounded neighbours."""
    q = f32(clip(x, -2., 2.))
    if q == 0:
        near = (0., struct.unpack(">f", b"\x00\x00\x00\x01")[0],
                struct.unpack(">f", b"\x80\x00\x00\x01")[0])
    else:
        bits = struct.unpack(">I", struct.pack(">f", q))[0]
        near = tuple(struct.unpack(">f", struct.pack(">I", n))[0]
                     for n in (bits-1, bits, bits+1))
    return tuple(v for v in near if -2 <= v <= 2)


def in_domain(own):
    c,s,w=own
    extent=abs(w)+.75*abs(s)+.3
    return extent<8-1e-5 and abs(atan2(s,c))+.05*extent<pi-1e-5


def choose(own, support):
    """Exact finite candidate search for the declared common robust surrogate."""
    assert own_ok(own) and PRIOR[0] <= support[0] <= support[1] <= PRIOR[1]
    if not in_domain(own):
        return 0., "F"
    c,s,w=own
    theta=atan2(s,c)
    lower,upper=support
    m=w+.075*((lower+upper)/2)*s+.05*theta/A
    delta=.0375*(upper-lower)*abs(s)
    candidates=(-2.,2.,-m/B,-A*B*(m-delta)/(A*B*B+.001),
                -A*B*(m+delta)/(A*B*B+.001))
    actions={u for point in candidates for u in neighbours(point)}
    def score(u):
        return (A*(abs(m+B*u)+delta)**2+.001*u*u, abs(u), u)
    return min(actions,key=score), "M"


def forecast(own, u, support):
    _,s,w=own
    def at(g):
        return clip(w+.075*g*s+B*u,-8.,8.)
    lo,hi=sorted(at(g) for g in support)
    return lo,hi,at(sum(support)/2)


def inverse(own, u, fresh):
    _,s,w=own
    _,_,nw=fresh
    if abs(s)<.05 or abs(nw)>=8-1e-5:
        return None
    est=(nw-w-B*u)/(.075*s)
    if not isfinite(est):
        return None
    lo,hi=max(PRIOR[0],est-INVERSE_TOL),min(PRIOR[1],est+INVERSE_TOL)
    return (lo,hi) if lo<=hi else None


class Proposal(NamedTuple):
    action: float
    mode: str
    lower: float
    upper: float
    midpoint: float
    broad_prior: bool


class Receipt(NamedTuple):
    inverse: tuple | None
    contradicted: bool
    broad_violation: bool
    withdrawn: bool
    requalified: bool


class Actor:
    """Only current own, selected proposal, and latest (or static first) interval."""
    __slots__=("arm","current","pending","support","status","had_support","counts")
    def __init__(self, arm, initial):
        assert arm in ("R","S","C") and own_ok(initial)
        self.arm=arm
        self.current=initial
        self.pending=None
        self.support=PRIOR
        self.status="PRIOR"
        self.had_support=False
        self.counts=Counter()

    def propose(self, own):
        assert self.pending is None and own is self.current
        u,mode=choose(own,self.support)
        lo,hi,mid=forecast(own,u,self.support)
        p=Proposal(u,mode,lo,hi,mid,self.support==PRIOR)
        self.pending=p
        self.counts["proposals"]+=1
        self.counts["guard_fallback"]+=int(mode=="F")
        return p

    def consume(self, p, fresh):
        assert self.pending is p and own_ok(fresh) and fresh is not self.current
        contradicted=not p.lower-PRED_TOL<=fresh[2]<=p.upper+PRED_TOL
        broad_violation=contradicted and p.broad_prior
        self.counts["contradictions"]+=int(contradicted)
        self.counts["broad_violations"]+=int(broad_violation)
        withdrawn=self.arm=="C" and contradicted and self.status=="QUALIFIED"
        if withdrawn:
            self.support=PRIOR
            self.status="UNKNOWN"
        if self.arm=="S" and contradicted and self.had_support:
            self.status="STALE_BASELINE"
        interval=inverse(self.current,p.action,fresh)
        if interval is None:
            self.counts["inverse_unknown"]+=1
            if self.status=="PRIOR" and self.arm!="R":
                self.status="UNKNOWN"
        else:
            self.counts["inverse_qualified"]+=1
        requalified=False
        if interval is not None and (self.arm=="C" or (self.arm=="S" and not self.had_support)):
            requalified=self.arm=="C" and self.had_support and self.status=="UNKNOWN"
            self.support=interval
            self.status="QUALIFIED"
            self.had_support=True
        self.counts["withdrawals"]+=int(withdrawn)
        self.counts["requalifications"]+=int(requalified)
        self.current=fresh
        self.pending=None
        self.counts["receipts"]+=1
        return Receipt(interval,contradicted,broad_violation,withdrawn,requalified)
