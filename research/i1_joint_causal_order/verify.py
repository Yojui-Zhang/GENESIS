"""Independent exact W24 graph support, binary decision-regret and direct physical oracle."""
from fractions import Fraction as F
from itertools import permutations
import math
import struct

W=struct.Struct(">BHHhhhhhhhhhB")
Q=F(1,4096)
PERMS=tuple(permutations(range(3)))
GRAPHS=tuple((y,p) for y in range(3) for p in PERMS)
QUERIES=(0,3,5,6)
ACTIONS=tuple(range(8))
ZERO=(0,0,0)
TARGET=(698,-511,548)


def as_interval(x):
    return F(x),F(x)


def add(a,b):
    return a[0]+b[0],a[1]+b[1]


def neg(a):
    return -a[1],-a[0]


def mul(a,b):
    corners=[x*y for x in a for y in b]
    return min(corners),max(corners)


def trig(u):
    # Independent exact Taylor intervals for actual allowed individual angles.
    assert 0<=u<=F(3,4)
    def series(offset):
        terms=[(-1)**i*u**(2*i+offset)/math.factorial(2*i+offset) for i in range(11)]
        lo=sum(terms[:10],F(0));hi=lo+terms[10]
        return lo,hi
    return series(1),series(0)


def rotate(p,axis,angle,table):
    x,y,z=p
    s,c=table[angle]
    if axis=="X":
        return x,add(mul(c,y),neg(mul(s,z))),add(mul(s,y),mul(c,z))
    return add(mul(c,x),mul(s,z)),y,add(neg(mul(s,x)),mul(c,z))


def unique_q(interval):
    lo,hi=interval
    a=round(lo/Q);b=round(hi/Q)
    assert a==b,"analytic interval crosses q boundary"
    return a


def graph_pose(graph,commands,table):
    y,order=graph
    p=(as_interval(0),as_interval(0),as_interval(F(1,4)))
    # Terminal local marker transported through the serial chain, reverse order.
    for j in reversed(order):
        p=rotate(p,"Y" if j==y else "X",F(commands[j],4096),table)
    return p


def target_pose(table):
    p=(as_interval(0),as_interval(0),as_interval(F(1,4)))
    p=rotate(p,"Y",F(3,4),table)
    return rotate(p,"X",F(3,4),table)


def classify(p,target):
    # Strict, conservative ideal coordinate success/failure vs authoritative goal.
    d=[add(x,neg(y)) for x,y in zip(p,target)]
    limit=2*Q
    if all(-limit<=lo<=hi<=limit for lo,hi in d):return 1
    assert any(lo>limit or hi<-limit for lo,hi in d),"ambiguous analytic target classification"
    return 0


def targets(mask,scale):
    return tuple(scale if mask&(1<<i) else 0 for i in range(3))


def mask_of(values,scale):
    assert len(values)==3 and all(v in (0,scale) for v in values)
    return sum(1<<i for i,v in enumerate(values) if v)


class PublicReference:
    # Cached purely public analytic predictions for ALL graphs and menus;
    # no actual solver/world, evaluator truth, future actual outcome or IO.
    def __init__(self):
        table={u:trig(u) for u in (F(0),F(1,4),F(1,2),F(3,4))}
        target=target_pose(table)
        assert tuple(unique_q(i) for i in target)==TARGET
        self.teacher={}
        self.query={}
        self.success={}
        for i,graph in enumerate(GRAPHS):
            for j in range(3):
                self.teacher[i,j]=tuple(unique_q(x) for x in graph_pose(graph,targets(1<<j,1024),table))
            for m in QUERIES:
                self.query[i,m]=tuple(unique_q(x) for x in graph_pose(graph,targets(m,2048),table))
            for m in ACTIONS:
                self.success[i,m]=classify(graph_pose(graph,targets(m,3072),table),target)
        self.best={i:max(self.success[i,m] for m in ACTIONS) for i in range(18)}

    def score(self,support,mask):
        assert support and mask in ACTIONS
        sr=[self.success[i,mask] for i in support]
        reg=[self.best[i]-self.success[i,mask] for i in support]
        return (max(reg),1-min(sr),1-max(sr),mask.bit_count(),mask)

    def final(self,support):
        scores=[self.score(support,m) for m in ACTIONS]
        chosen=min(scores);mask=chosen[-1]
        certainty=1 if chosen[1]==0 else 2 if chosen[2]==1 else 0
        return mask,chosen[:3],certainty

    def query_score(self,support,mask):
        assert mask in QUERIES and support
        cells={}
        for i in support:
            cells.setdefault(self.query[i,mask],[]).append(i)
        r=[];loss=[]
        for cell in cells.values():
            m,_,_=self.final(cell)
            r.extend(self.best[i]-self.success[i,m] for i in cell)
            loss.extend(1-self.success[i,m] for i in cell)
        return max(r),max(loss),min(loss),mask.bit_count(),mask

    def best_query(self,support):
        return min(self.query_score(support,m) for m in QUERIES)[-1]


class Replay:
    # Full legal W tape held by independent assessor for actual case audit only.
    def __init__(self,ref):
        self.ref=ref;self.wire=bytearray();self.support=tuple(range(18))
        self.marker=None;self.goal=ZERO;self.pending=None;self.tick=-1
        self.query_mask=None

    def feed(self,raw):
        self.wire.extend(raw)
        kind,t,c,ua,ub,uc,x,y,z,gx,gy,gz,fresh=W.unpack(raw)
        command=(ua,ub,uc);marker=(x,y,z);goal=(gx,gy,gz)
        assert c==t and fresh==1
        if kind==1:
            assert self.tick==-1 and t==0 and command==ZERO and marker==(0,0,1024) and goal==ZERO
            self.marker=marker;self.tick=0
        elif kind==2:
            assert self.tick==t==3 and command==ZERO and marker==self.marker and goal==TARGET
            self.goal=goal
        elif kind==3:
            assert t==self.tick+1 and self.pending is None and marker==self.marker and goal==self.goal
            if t<=3:assert command==targets(1<<(t-1),1024)
            if t==4:self.query_mask=mask_of(command,2048)
            if t==5:assert mask_of(command,3072)==self.final()[0]
            self.pending=command
        elif kind==4:
            assert t==self.tick+1 and self.pending==command and goal==self.goal
            if t<=3:
                self.support=tuple(i for i in self.support if self.ref.teacher[i,t-1]==marker)
                assert self.support
            if t==3:
                assert len(self.support)==6
            if t==4:
                self.support=tuple(i for i in self.support if self.ref.query[i,self.query_mask]==marker)
                assert self.support
            self.tick=t;self.marker=marker;self.pending=None
        else:
            assert kind==5 and t==self.tick==5 and self.pending is None
            assert command==ZERO and goal==self.goal and marker==self.marker

    def support_mask(self):
        return sum(1<<i for i in self.support)

    def best_query(self):
        assert self.tick==3 and len(self.support)==6
        return self.ref.best_query(self.support)

    def query_scores(self,mask):
        return self.ref.query_score(self.support,mask)[:3]

    def final(self):
        return self.ref.final(self.support)


def physical_motor(pre,u):
    theta,omega,base=map(F.from_float,pre)
    target=F(u,4096)
    drive=target-theta-omega/32
    assert abs(drive)<4
    w=omega+32*drive
    x=theta+w/32
    assert x==target and -F(3,2)<x<F(3,2)
    return x,w,base


def marker_oracle(graph,motor):
    # Independent actual raw post/pre angle formula, not geometry API.
    y,order=graph
    x,z0,z=0.,0.,.25
    yy=z0
    for j in reversed(order):
        a=motor[3*j];s=math.sin(a);c=math.cos(a)
        if j==y:x,yy,z=c*x+s*z,yy,-s*x+c*z
        else:x,yy,z=x,c*yy-s*z,s*yy+c*z
    return x,yy,z


def ideal_goal():
    s=math.sin(.75);c=math.cos(.75)
    return .25*s,-.25*s*c,.25*c*c


def quant(marker):
    return tuple(round(F.from_float(v)/Q) for v in marker)
