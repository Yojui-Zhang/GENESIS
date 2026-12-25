"""XMT01 cooperative actor: own W19 only, conditional transfer or local ablation."""
from fractions import Fraction as F
from itertools import combinations
import struct

WIRE=struct.Struct(">BHHBhBhhhhh")
MOUNT,DOMAIN,GOAL,COMMAND,RECEIPT,END=range(1,7)
Q=F(1,4096)
A=tuple(range(-1536,1,16))


def packet(kind,tick,domain,command=0,obs=None,goal=None):
    # obs lane 1 has own vx only; lane 2 has own hinge theta and omega only.
    lane,v,t,w=(0,0,0,0) if obs is None else obs
    gt,gw=goal or (0,0)
    return WIRE.pack(kind,tick,tick,domain,command,lane,v,t,w,gt,gw)


def mass_interval(vq):
    v=F(vq,4096)
    lo=max(F(1,2),v-Q/2);hi=min(F(3,4),v+Q/2)
    assert lo<=hi
    return lo/(1-lo),hi/(1-hi)


def support(omega_q,mass=None):
    s=F(omega_q,128)
    lo=max(F(2),s-16*Q);hi=min(F(6),s+16*Q)
    assert lo<=hi
    planes=[(-1,0,F(-1)),(1,0,F(3)),(0,-1,F(-1)),(0,1,F(3)),
            (-1,-1,-lo),(1,1,hi)]
    if mass is not None:
        planes.extend(((-1,0,-mass[0]),(1,0,mass[1])))
    return planes


def vertices(planes,breaks=()):
    # Pair intersections of base supports, plus piecewise clipping boundaries.
    # Breakpoint lines are NOT additional feasibility inequalities.
    for (a,b,c),(d,e,f) in combinations([*planes,*breaks],2):
        det=a*e-b*d
        if not det: continue
        m=(c*e-b*f)/det;k=(a*f-c*d)/det
        if all(x*m+y*k<=z for x,y,z in planes):
            yield m,k


def endpoint(planes,u,theta,upper):
    delta=u-theta
    breaks=() if not delta else ((0,delta,F(-1,2)),(0,delta,F(1,2)))
    # Rational Taylor bound for positive small angles.
    assert 0<theta<F(1,100)
    c=1-theta*theta/2+(theta**4/24 if upper else 0)
    values=(max(-F(1,2),min(F(1,2),delta*k))+m*c/8
            for m,k in vertices(planes,breaks))
    return max(values) if upper else min(values)


def bounds(planes,theta,u):
    assert next(vertices(planes),None) is not None,"empty conditional support"
    lo=endpoint(planes,u,theta+Q/2,False)
    hi=endpoint(planes,u,theta-Q/2,True)
    assert lo<=hi
    return lo,hi


def select(theta_q,omega_q,mass):
    p=support(omega_q,mass)
    theta=theta_q*Q
    best=None
    for a in A:
        u=(theta_q+a)*Q
        lo,hi=bounds(p,theta,u)
        key=(max(abs(lo),abs(hi)),abs(a),u)
        if best is None or key<best[0]:
            best=(key,a,theta_q+a,lo,hi)
    _,a,u,lo,hi=best
    return a,u,lo,hi


def outward(lo,hi):
    scale=1<<20
    return lo*scale//1,-((-hi*scale)//1)


class Actor:
    # No evaluator truth, world, raw history, root pose, ballast, or external reads.
    __slots__=("shared","tick","domain","pending","mass","state","goal",
               "ended","max_bytes")
    def __init__(self,shared):
        self.shared=shared;self.tick=-1;self.domain=1
        self.pending=None;self.mass=None;self.state=None;self.goal=None
        self.ended=False;self.max_bytes=0
        self.memory()

    def memory(self):
        # Bounded logical payload includes every field; 32B common metadata
        # reserve, 4x signed16 exact mass endpoint numerator/denominator when held.
        assert -1<=self.tick<=3 and self.domain in (1,2)
        assert self.shared or self.mass is None
        common=32
        if self.mass is not None:
            vals=(self.mass[0].numerator,self.mass[0].denominator,
                  self.mass[1].numerator,self.mass[1].denominator)
            assert all(0<x<=32767 for x in vals)
            struct.pack(">hhhh",*vals)
        logical=common+8*int(self.mass is not None)
        assert logical<=1024
        self.max_bytes=max(self.max_bytes,logical)

    def consume(self,raw):
        kind,tick,paid,domain,u,lane,v,t,w,gt,gw=WIRE.unpack(raw)
        assert paid==tick and not self.ended
        assert lane in (0,1,2) and (lane==1 or v==0) and (lane==2 or (t,w)==(0,0))
        assert domain in (1,2)
        if kind==MOUNT:
            assert self.tick==-1 and (tick,domain,u,lane,gt,gw)==(0,1,0,0,0,0)
            self.tick=0
        elif kind==DOMAIN:
            assert (self.tick,tick,domain,u,lane,gt,gw)==(1,1,2,0,0,0)
            assert self.pending is None and self.state is None
            self.domain=2
        elif kind==GOAL:
            assert self.tick==tick==2 and domain==self.domain==2 and u==0 and lane==2
            assert self.state==(t,w) and (gt,gw)==(32*t+w,w)
            self.goal=(gt,gw)
        elif kind==COMMAND:
            assert tick==self.tick+1 and domain==self.domain and self.pending is None
            if tick==1:
                assert (u,lane,gt,gw)==(4096,0,0,0)
            elif tick==2:
                assert (u,lane,gt,gw)==(512,0,0,0)
            else:
                assert tick==3 and lane==2 and self.state==(t,w)
                assert u-t in A and (gt,gw)==self.goal
            self.pending=u
        elif kind==RECEIPT:
            assert tick==self.tick+1 and self.pending==u and domain==self.domain
            if tick==1:
                assert lane==1 and 2048<=v<=3072 and (gt,gw)==(0,0)
                if self.shared:
                    self.mass=mass_interval(v)
                # L never computes or retains mass, no earlier root sensor after this.
            else:
                assert lane==2 and ((gt,gw)==(0,0) if tick==2 else (gt,gw)==self.goal)
                self.state=(t,w)
            self.tick=tick;self.pending=None
        else:
            assert kind==END and self.tick==tick==3 and domain==self.domain==2 and lane==2 and u==0
            assert self.state==(t,w) and (gt,gw)==self.goal and self.pending is None
            self.ended=True
        self.memory()

    def choose(self):
        assert self.tick==2 and self.goal is not None and self.state is not None
        assert self.shared==(self.mass is not None)
        return select(*self.state,self.mass)
