"""E33 bounded causal support; no evaluator/hidden state, reward, or native imports."""
import math
import struct
from collections import Counter
from typing import NamedTuple

PRIOR=(.001,.0015)
MIN_POS,MAX_POS,MAX_SPEED=-1.2,.6,.07
GRAVITY=.0025
GOAL=.45
MARGIN=1.e-6
WALL_MARGIN=1.e-5
EST_RADIUS=1.e-7
PRED_TOL=2.e-7


def f32(x):
    return struct.unpack(">f",struct.pack(">f",x))[0]


def own_ok(p):
    return (type(p) is tuple and len(p)==2 and all(type(v) is float and math.isfinite(v) and f32(v)==v for v in p)
            and MIN_POS-PRED_TOL<=p[0]<=MAX_POS+PRED_TOL and abs(p[1])<=MAX_SPEED+PRED_TOL)


def up_unit(x):
    """Minimal nonnegative binary32 >= admitted real amplitude (bounded by 1)."""
    x=max(0.,min(1.,x))
    y=f32(x)
    if y<x:
        bits=struct.unpack(">I",struct.pack(">f",y))[0]
        y=struct.unpack(">f",struct.pack(">I",bits+1))[0]
    assert x<=y<=1.
    if y>0.:
        bits=struct.unpack(">I",struct.pack(">f",y))[0]
        prev=struct.unpack(">f",struct.pack(">I",bits-1))[0]
        assert prev<x
    return y


def effort_rule(own,support):
    assert own_ok(own) and PRIOR[0]<=support[0]<=support[1]<=PRIOR[1]
    p,v=own
    pl=support[0]
    g=GRAVITY*math.cos(3*p)
    d=1. if v>=0. else -1.
    if d>0 and p<GOAL:
        wgoal=max(0.,GOAL-p)
        if wgoal+MARGIN<=MAX_SPEED:
            need=wgoal-v+g+MARGIN
            if need<=pl:
                return up_unit(need/pl),"G"
    if MIN_POS+WALL_MARGIN<p+d*MAX_SPEED<MAX_POS-WALL_MARGIN:
        need=MAX_SPEED-d*v+d*g+MARGIN
        if need<=pl:
            return d*up_unit(need/pl),"C"
    return d,"F"


def clipped_velocity(own,u,power):
    pos,v=own
    return max(-MAX_SPEED,min(MAX_SPEED,v+u*power-GRAVITY*math.cos(3*pos)))


def native_midpoint(own,u,power):
    v=clipped_velocity(own,u,power)
    pos=max(MIN_POS,min(MAX_POS,own[0]+v))
    return 0. if pos==MIN_POS and v<0. else v


def predict(own,u,support):
    """Selected law in real arithmetic; f32 variations checked with explicit tolerance.

    Left-wall reset is discontinuous. Near the threshold keep both possible
    velocity branches and mark uncertainty; do not withdraw on rounding ambiguity.
    """
    p,_=own
    mid=native_midpoint(own,u,(support[0]+support[1])/2)
    lo,hi=sorted(clipped_velocity(own,u,x) for x in support)
    uncertain=(lo<0. and p+lo<=MIN_POS+PRED_TOL and p+hi>=MIN_POS-PRED_TOL)
    if hi<0. and p+hi<MIN_POS-PRED_TOL:
        lo=hi=0.
    elif uncertain:
        lo,hi=min(lo,0.),max(hi,0.)
    assert lo<=mid<=hi
    return mid,lo,hi,uncertain


def inverse(source,u,fresh):
    assert own_ok(source) and own_ok(fresh) and type(u) is float and abs(u)<=1 and f32(u)==u
    p,v=source;q,w=fresh
    if (abs(u)<.5 or not MIN_POS+WALL_MARGIN<p<MAX_POS-WALL_MARGIN
            or not MIN_POS+WALL_MARGIN<q<MAX_POS-WALL_MARGIN or abs(w)>=MAX_SPEED-WALL_MARGIN):
        return None
    estimate=(w-v+GRAVITY*math.cos(3*p))/u
    if not math.isfinite(estimate):
        return None
    low=max(PRIOR[0],estimate-EST_RADIUS)
    high=min(PRIOR[1],estimate+EST_RADIUS)
    return (low,high) if low<=high else None


class Decision(NamedTuple):
    action:float
    mode:str
    midpoint:float
    lower:float
    upper:float
    uncertain:bool


class Actor:
    """One bounded episode-local policy; only owned observations, selected action and return."""
    __slots__=("adaptive","current","support","status","pending","tick","counts")
    def __init__(self,adaptive,own):
        assert type(adaptive) is bool and own_ok(own)
        self.adaptive=adaptive
        self.current=own
        self.support=PRIOR
        self.status="PRIOR"
        self.pending=None
        self.tick=0
        self.counts=Counter(proposals=0,receipts=0,full=0,cap=0,goal=0,coast=0,subunit=0,
                            eligible_effort=0,changed_vs_prior=0,changed_lower_effort_cap_goal=0,
                            inverse_qualified=0,inverse_unknown=0,same_receipt_skipped=0,
                            withdrawals=0,forecast_unknown=0,forecast_violations=0)

    def propose(self,own):
        assert self.current is own and self.pending is None
        u,mode=effort_rule(own,self.support)
        mid,lo,hi,uncertain=predict(own,u,self.support)
        assert type(u) is float and abs(u)<=1 and f32(u)==u
        dec=Decision(u,mode,mid,lo,hi,uncertain or self.tick==0)
        self.pending=dec
        c=self.counts
        c["proposals"]+=1
        c[{"F":"full","C":"cap","G":"goal"}[mode]]+=1
        c["coast"]+=int(u==0.)
        c["subunit"]+=int(0.<abs(u)<1.)
        c["eligible_effort"]+=int(mode in ("C","G") and abs(u)<1.)
        if self.adaptive:
            prior_u,_=effort_rule(own,PRIOR)  # same-current analytic baseline, never a native action
            c["changed_vs_prior"]+=int(u!=prior_u)
            c["changed_lower_effort_cap_goal"]+=int(self.status=="QUALIFIED" and mode in ("C","G") and abs(u)<abs(prior_u))
        return dec

    def consume(self,u,fresh):
        assert self.pending is not None and u==self.pending.action and own_ok(fresh) and fresh is not self.current
        dec=self.pending
        c=self.counts
        c["receipts"]+=1
        c["forecast_unknown"]+=int(dec.uncertain)
        violation=(not dec.uncertain and not dec.lower-PRED_TOL<=fresh[1]<=dec.upper+PRED_TOL)
        c["forecast_violations"]+=int(violation)
        if self.adaptive and violation:
            self.support=PRIOR
            self.status="UNKNOWN"
            c["withdrawals"]+=1
            c["same_receipt_skipped"]+=1
            c["inverse_unknown"]+=1
        else:
            latest=None if self.tick==0 else inverse(self.current,u,fresh)
            if latest is None:
                c["inverse_unknown"]+=1
            else:
                c["inverse_qualified"]+=1
                if self.adaptive:
                    self.support=latest
                    self.status="QUALIFIED"
        self.pending=None
        self.current=fresh
        self.tick+=1
