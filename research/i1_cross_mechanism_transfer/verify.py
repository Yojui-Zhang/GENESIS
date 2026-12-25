"""XMT01 independent exact legal replay & physics oracle; no actor/world import."""
from fractions import Fraction as F
import struct
import math

W=struct.Struct(">BHHBhBhhhhh")
Q=F(1,4096)


def quant(v):
    return round(F.from_float(v)/Q)


def box_clip(p,a,b,c):
    if not p:return []
    out=[]
    prev=p[-1];v=a*prev[0]+b*prev[1]-c
    for nxt in p:
        w=a*nxt[0]+b*nxt[1]-c
        if (v<=0)!=(w<=0):
            r=v/(v-w)
            out.append((prev[0]+r*(nxt[0]-prev[0]),prev[1]+r*(nxt[1]-prev[1])))
        if w<=0:out.append(nxt)
        prev,v=nxt,w
    return list(dict.fromkeys(out))


def prior(vq):
    v=F(vq,4096)
    # Same lawful interval, independently calculated via odds transform.
    low=max(F(1,2),v-Q/2);high=min(F(3,4),v+Q/2)
    assert low<=high
    return 1/(1-low)-1,1/(1-high)-1


def region(wq,m):
    p=[(F(1),F(1)),(F(3),F(1)),(F(3),F(3)),(F(1),F(3))]
    s=F(wq,128)
    p=box_clip(p,1,1,s+16*Q)
    p=box_clip(p,-1,-1,16*Q-s)
    if m is not None:
        p=box_clip(p,-1,0,-m[0])
        p=box_clip(p,1,0,m[1])
    assert p
    return p


def extremum(poly,u,x,upper):
    # Split polygon into low-clipped / affine / high-clipped subregions,
    # a different exact method from actor's pairwise boundary intersections.
    a=u-x
    low=box_clip(poly,0,a,F(-1,2))
    mid=box_clip(box_clip(poly,0,-a,F(1,2)),0,a,F(1,2))
    high=box_clip(poly,0,-a,F(-1,2))
    cosine=1-x*x/2+(x*x*x*x/24 if upper else 0)
    vals=[-F(1,2)+m*cosine/8 for m,k in low]
    vals.extend(a*k+m*cosine/8 for m,k in mid)
    vals.extend(F(1,2)+m*cosine/8 for m,k in high)
    assert vals
    return max(vals) if upper else min(vals)


class Replay:
    # Independent assessor legal-wire tape; not resident actor memory.
    def __init__(self,shared):
        self.shared=shared;self.wire=bytearray()
        self.root=None;self.state=None;self.goal=None
        self.tick=-1;self.domain=1;self.pending=None

    def feed(self,raw):
        self.wire.extend(raw)
        kind,t,c,d,u,l,v,x,w,g,h=W.unpack(raw)
        assert t==c and (l==1 or v==0) and (l==2 or (x,w)==(0,0))
        if kind==1:
            assert t==0 and l==0
            self.tick=t
        elif kind==2:
            assert t==1 and d==2 and l==0
            self.domain=2
        elif kind==3:
            assert t==2 and (x,w)==self.state and (g,h)==(32*x+w,w)
            self.goal=(g,h)
        elif kind==4:
            assert t==self.tick+1 and d==self.domain and self.pending is None
            self.pending=u
            if t==3: assert (x,w)==self.state and self.goal==(g,h)
        elif kind==5:
            assert t==self.tick+1 and self.pending==u and d==self.domain
            if t==1:
                assert l==1
                if self.shared:self.root=prior(v)
            else:
                assert l==2
                self.state=(x,w)
            self.tick=t;self.pending=None
        else:
            assert kind==6 and self.tick==3 and l==2 and (x,w)==self.state
        assert self.shared or self.root is None

    def decide(self):
        assert self.tick==2 and self.state is not None and self.goal is not None
        x,w=self.state
        p=region(w,self.root)
        theta=F(x,4096)
        choices=[]
        for a in range(-1536,1,16):
            uq=x+a;u=F(uq,4096)
            lo=extremum(p,u,theta+Q/2,False)
            hi=extremum(p,u,theta-Q/2,True)
            assert lo<=hi
            choices.append((max(-lo,hi),abs(a),uq,a,lo,hi))
        _,_,u,a,lo,hi=min(choices)
        return a,u,lo,hi


def root_oracle(t,pre,m):
    # Both root state raw pos/vel blocks; first impact closed form,
    # subsequent common free motion up to declared tangency tolerance.
    if t==1:
        m=F.from_float(m);v=m/(m+1)
        return (F(1,32)-1/(64*(m+1)),F(0),F(0),v,F(0),F(0),
                F(2)+F(1,64)+m/(64*(m+1)),F(0),F(0),v,F(0),F(0))
    vals=list(map(F.from_float,pre))
    for i in (0,6):
        vals[i+5]-=F(1,32)
        for j in range(3):
            vals[i+j]+=vals[i+j+3]/32
    return tuple(vals)


def motor_oracle(t,pre,m,k,uq):
    theta,w,base=map(F.from_float,pre)
    if t==1:
        assert theta==w==base==0
        return F(0),F(0),F(0)
    # Independent from solver; actual source's gravity term after drive clamp.
    drive=max(-F(1,2),min(F(1,2),F.from_float(k)*(F(uq,4096)-theta)))
    gravity=F.from_float(m)*F.from_float(math.cos(float(theta)))/8
    wn=w+(drive+gravity)/4
    return theta+wn/32,wn,base
