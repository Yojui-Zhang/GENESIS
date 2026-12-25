"""VAC01 cooperative actor: only own delivered W14, action menu and public task."""
from fractions import Fraction as F
from itertools import combinations
import struct

WIRE=struct.Struct(">BHHhhhhB")
MOUNT,GOAL,CLEAR,COMMAND,RECEIPT,MISSING,END=range(1,8)
MODES="CER NDS".replace(" ","")
MENU=tuple(range(-2048,2049,512))
P0=(F(2),F(1,2))
Q=F(1,4096)
ETA=17*Q/32
MISSING_ID=65535


def packet(kind,tick,goal=0,u=0,state=None):
    return WIRE.pack(kind,tick,tick,goal,u,*(state or (0,0)),int(state is not None))


def clip(x,lo,hi):
    return max(lo,min(hi,x))


def stats(rows):
    g=[0]*5
    for x,y,z,_,flag in rows:
        if flag==2:
            for i,v in enumerate((x*x,x*y,y*y,x*z,y*z)):
                g[i]+=v
    return tuple(g)


def rank(g):
    a,b,c,s,t=g
    assert a>=0 and c>=0 and a*c>=b*b
    return 2 if a*c>b*b else 1 if a or c else 0


def fit(g):
    a,b,c,s,t=g
    r=rank(g)
    if not r:
        assert s==t==0
        return P0
    def score(p):
        k,d=p
        return (a*k*k+2*b*k*d+c*d*d-2*s*k-2*t*d,
                (k-P0[0])**2+(d-P0[1])**2)
    def in_box(p):
        return 1<=p[0]<=3 and 0<=p[1]<=1
    candidates=[]
    if r==2:
        det=a*c-b*b
        p=(F(c*s-b*t,det),F(a*t-b*s,det))
        if in_box(p):
            candidates.append(p)
    else:
        v,w,rhs=(a,b,s) if a else (b,c,t)
        assert a*t==b*s if a else b==s==0
        # Clip rank-one optimum line to box, then project nominal to segment.
        points=set()
        for k in (F(1),F(3)):
            if w:
                p=(k,(rhs-v*k)/w)
                if in_box(p): points.add(p)
        for d in (F(0),F(1)):
            if v:
                p=((rhs-w*d)/v,d)
                if in_box(p): points.add(p)
        if points:
            p=min(points); q=max(points)
            diff=(q[0]-p[0],q[1]-p[1])
            denom=diff[0]**2+diff[1]**2
            alpha=clip(((P0[0]-p[0])*diff[0]+(P0[1]-p[1])*diff[1])/denom,0,1) if denom else 0
            return p[0]+alpha*diff[0],p[1]+alpha*diff[1]
    for k in (F(1),F(3)):
        rhs=t-b*k
        d=clip(rhs/c,0,1) if c else F(1) if rhs>0 else F(0) if rhs<0 else P0[1]
        candidates.append((k,d))
    for d in (F(0),F(1)):
        rhs=s-b*d
        k=clip(rhs/a,1,3) if a else F(3) if rhs>0 else F(1) if rhs<0 else P0[0]
        candidates.append((k,d))
    return min(candidates,key=score)


def inequalities(rows):
    out=[(-1,0,-1),(1,0,3),(0,-1,0),(0,1,1)]
    for x,y,z,_,flag in rows:
        if flag==2:
            out.extend(((x,y,z+6),(-x,-y,6-z)))
        else:
            assert flag==3 and z
            s=1 if z>0 else -1
            out.append((-s*x,-s*y,6-abs(z)))
    return out


def vertices(rows):
    planes=inequalities(rows)
    assert len(planes)<=36
    for (a,b,c),(d,e,f) in combinations(planes,2):
        den=a*e-b*d
        if not den: continue
        k=c*e-b*f; v=a*f-c*d
        if den<0: den,k,v=-den,-k,-v
        if all(x*k+y*v<=z*den for x,y,z in planes):
            yield k,v,den


def intervals(rows,state,actions):
    theta,omega=state
    low=[None]*len(actions); high=[None]*len(actions)
    for k,d,den in vertices(rows):
        for i,u in enumerate(actions):
            num=k*(u-theta)-d*omega
            p=(num,den)
            if low[i] is None or num*low[i][1]<low[i][0]*den: low[i]=p
            if high[i] is None or num*high[i][1]>high[i][0]*den: high[i]=p
    assert all(x is not None for x in low),"empty set-ID support"
    drift=(theta+F(omega,32))*Q
    return [(drift+clip(F(*a)*Q,-F(1,2),F(1,2))/128-ETA,
             drift+clip(F(*b)*Q,-F(1,2),F(1,2))/128+ETA) for a,b in zip(low,high)]


def point(p,state,u):
    theta,omega=state
    tau=clip((p[0]*(u-theta)-p[1]*omega)*Q,-F(1,2),F(1,2))
    return (theta+F(omega,32))*Q+tau/128


def outward(lo,hi):
    return lo//Q,-((-hi)//Q)


def lower_loss(lo,hi,g):
    return max(lo-g,g-hi,F(0))


class Actor:
    # No world, evaluator ID, raw state or other arms; no persistent full tape.
    __slots__=("mode","tick","goal","state","pending","last_u","n","g","rows","drops",
               "ended","max_bytes","max_intersections","cert")
    def __init__(self,mode):
        assert mode in MODES
        self.mode=mode
        self.tick=-1;self.goal=0;self.state=None;self.pending=None;self.last_u=0
        self.n=0;self.g=(0,)*5;self.rows=[]
        self.drops=0;self.ended=False;self.max_bytes=0;self.max_intersections=0;self.cert=False
        self.check_memory()

    def check_memory(self):
        # Explicit payload encoding (common 32B incl bounded metadata/counters)
        # and only used ring entries; dormant model fields are included too.
        assert -1<=self.tick<=24 and 0<=self.n<=24 and len(self.rows)<=16
        assert len(self.g)==5 and all(-(1<<159)<=i<(1<<159) for i in self.g)
        assert self.drops<=24 and self.max_intersections<=630
        struct.pack(">bhhhhhBBBBHH",MODES.index(self.mode),self.tick,self.goal,
                    *(self.state or (0,0)),self.last_u,int(self.state is not None),
                    int(self.pending is not None),self.n,len(self.rows),self.drops,self.max_intersections)
        if self.pending is not None: struct.pack(">h",self.pending)
        for row in self.rows: struct.pack(">hhhBB",*row)
        logical=32+100+8*len(self.rows)
        assert logical<=1024
        self.max_bytes=max(self.max_bytes,logical)

    def counts(self):
        if self.mode in "CE": return self.n,0,rank(self.g)
        if self.mode=="R":
            return sum(row[4]==2 for row in self.rows),len(self.rows),rank(stats(self.rows))
        if self.mode=="S": return 0,len(self.rows),rank(stats(self.rows))
        return 0,0,0

    def decide(self,fixed=None):
        assert self.pending is None and self.tick>=0 and not self.ended
        self.cert=False
        if self.state is None:
            assert fixed is None
            return (0,0,0,0)
        g=self.goal*Q
        theta,omega=self.state
        actions=MENU if fixed is None else (fixed,)
        if self.mode=="D":
            drift=(theta+F(omega,32))*Q
            s=(g>drift)-(g<drift)
            u=clip(self.last_u+512*s,-2048,2048) if fixed is None else fixed
            return (u,3,*outward(drift,drift))
        if self.mode=="S":
            m=len(inequalities(self.rows))
            self.max_intersections=max(self.max_intersections,m*(m-1)//2)
            bounds=intervals(self.rows,self.state,actions)
            costs=[max(abs(lo-g),abs(hi-g)) for lo,hi in bounds]
            i=min(range(len(actions)),key=lambda j:(costs[j],abs(actions[j]-theta),actions[j]))
            self.cert=(fixed is None and all(costs[i]<lower_loss(*bound,g)
                                             for j,bound in enumerate(bounds) if j!=i))
            self.check_memory()
            return actions[i],2,*outward(*bounds[i])
        p=fit(self.g if self.mode in "CE" else stats(self.rows)) if self.mode!="N" else P0
        vals=[point(p,self.state,u) for u in actions]
        i=min(range(len(actions)),key=lambda j:(abs(vals[j]-g),abs(actions[j]-theta),actions[j]))
        return actions[i],1,*outward(vals[i],vals[i])

    def consume(self,raw):
        kind,tick,cost,g,u,t,w,fresh=WIRE.unpack(raw)
        assert cost==tick and fresh in (0,1) and (fresh or (t,w)==(0,0))
        state=(t,w) if fresh else None
        assert not self.ended
        update=None
        if kind==MOUNT:
            assert self.tick==-1 and tick==g==u==0 and state==(0,0)
            self.tick=0;self.state=state
        elif kind in (GOAL,CLEAR,END):
            assert self.pending is None and tick==self.tick and state==self.state and u==0
            if kind==GOAL: self.goal=g
            else:
                assert g==self.goal
                if kind==CLEAR:
                    assert self.mode=="E" and tick==8
                    self.g=(0,)*5;self.n=0
                else:
                    assert tick==24
                    self.ended=True
        elif kind==COMMAND:
            assert self.pending is None and tick==self.tick+1 and g==self.goal and state==self.state
            assert u in MENU and (state is not None or u==0)
            self.pending=u
        else:
            assert kind in (RECEIPT,MISSING) and tick==self.tick+1 and self.pending==u and g==self.goal
            assert (kind==RECEIPT)==bool(fresh)
            pre_id=self.tick if self.state is not None else MISSING_ID
            post_id=tick if fresh else MISSING_ID
            eligibility=0 if not fresh else 1 if self.state is None else 2
            flags=0
            if eligibility==2:
                x,y,z=u-self.state[0],-self.state[1],4*(w-self.state[1])
                assert abs(x)<=12289 and abs(y)<=12289 and abs(z)<=2052
                eligibility=2 if abs(z)+4<2048 else 3
                row=(x,y,z,tick,eligibility)
                if self.mode in "CE" and eligibility==2:
                    self.n+=1
                    scaled=16**self.n
                    self.g=tuple(15*old+scaled*new for old,new in zip(self.g,(x*x,x*y,y*y,x*z,y*z)))
                    flags|=2
                if self.mode in "RS":
                    self.rows.append(row)
                    if len(self.rows)>16: self.rows.pop(0)
                    flags|=1
                    if self.mode=="R" and eligibility==2: flags|=2
                    if self.mode=="S":
                        flags|=4
                        while True:
                            m=len(inequalities(self.rows))
                            self.max_intersections=max(self.max_intersections,m*(m-1)//2)
                            if next(vertices(self.rows),None) is not None: break
                            assert len(self.rows)>1,"latest set-ID strip contradicts box"
                            self.rows.pop(0);self.drops+=1
            self.tick=tick;self.state=state;self.last_u=u;self.pending=None
            fit_count,window_count,_=self.counts()
            update=(tick,pre_id,post_id,eligibility,flags,fit_count,window_count)
        self.check_memory()
        return update

    def weight_summary(self):
        n=self.counts()[0]
        if self.mode in "CE":
            mass=sum((F(15,16)**j for j in range(n)),F(0))
            square=sum((F(15,16)**(2*j) for j in range(n)),F(0))
            return mass,mass*mass/square if square else F(0)
        return F(n),F(n)
