"""Independent assessor-only exact replay; no import of actor policy or world."""
from fractions import Fraction as F
from itertools import combinations
import struct

W=struct.Struct(">BHHhhhhB")
Q=F(1,4096)
N=(F(2),F(1,2))
A=tuple(range(-2048,2049,512))


def sat(v,low,high):
    return min(high,max(low,v))


def quant(v):
    n=round(F.from_float(v)*4096)
    assert -32768<=n<=32767
    return n


def physical(pre,u,k,d):
    theta,omega=map(F.from_float,pre[:2])
    t=sat(F.from_float(k)*(F(u,4096)-theta)-F.from_float(d)*omega,F(-1,2),F(1,2))
    w=omega+t/4
    return theta+w/32,w


def normal(samples,weighted=False):
    # Direct Fraction sums from legal receipt rows, not EW scaled recurrence.
    n=len(samples)
    terms=[(F(15,16)**(n-i-1) if weighted else F(1),x,y,z)
           for i,(x,y,z,_,_) in enumerate(samples)]
    return tuple(sum((h*value(x,y,z) for h,x,y,z in terms),F(0)) for value in
                 (lambda x,y,z:x*x,lambda x,y,z:x*y,lambda x,y,z:y*y,
                  lambda x,y,z:x*z,lambda x,y,z:y*z))


def rank(g):
    a,b,c,_,_=g
    return 2 if a*c>b*b else int(a+c>0)


def ls(g):
    a,b,c,h,j=g
    # Independent candidate enumeration: projection of unconstrained rank-one
    # onto the original nominal point, all edges and corners, then exact score.
    points={(F(x),F(y)) for x in (1,3) for y in (0,1)}
    if not a+c: return N
    for x in (F(1),F(3)):
        z=j-b*x
        y=sat(z/c,F(0),F(1)) if c else F(z>0) if z else N[1]
        points.add((x,y))
    for y in (F(0),F(1)):
        z=h-b*y
        x=sat(z/a,F(1),F(3)) if a else F(3 if z>0 else 1) if z else N[0]
        points.add((x,y))
    det=a*c-b*b
    if det:
        p=((c*h-b*j)/det,(a*j-b*h)/det)
    else:
        x,y,rhs=(a,b,h) if a else (b,c,j)
        fac=(rhs-x*N[0]-y*N[1])/(x*x+y*y)
        p=(N[0]+fac*x,N[1]+fac*y)
    if 1<=p[0]<=3 and 0<=p[1]<=1: points.add(p)
    def cost(v):
        x,y=v
        return (a*x*x+2*b*x*y+c*y*y-2*h*x-2*j*y,(x-N[0])**2+(y-N[1])**2)
    return min(points,key=cost)


def poly(rows):
    # Distinct from actor's intersection enumeration: sequential exact closed
    # half-plane clipping of the box. Keep degenerate vertices/segments.
    p=[(F(1),F(0)),(F(3),F(0)),(F(3),F(1)),(F(1),F(1))]
    for x,y,z,_,status in rows:
        cs=((x,y,z+6),(-x,-y,6-z)) if status==2 else ((-x,-y,6-z),) if z>0 else ((x,y,6+z),)
        for a,b,c in cs:
            if not p: return []
            out=[]
            prev=p[-1]
            f=a*prev[0]+b*prev[1]-c
            for nxt in p:
                g=a*nxt[0]+b*nxt[1]-c
                if (f<=0)!=(g<=0):
                    alpha=f/(f-g)
                    out.append((prev[0]+alpha*(nxt[0]-prev[0]),prev[1]+alpha*(nxt[1]-prev[1])))
                if g<=0: out.append(nxt)
                prev,f=nxt,g
            p=list(dict.fromkeys(out))
    return p


def rank_snr(rows):
    eligible=[r for r in rows if r[-1]==2]
    robust=any(4*abs(x*v-y*u)>2*(abs(x)+abs(y)+abs(u)+abs(v))+2
               for (x,y,*_),(u,v,*__) in combinations(eligible,2))
    # Equivalent integer test: multiply rank inequality by 4.
    xx=sum(4*x*x for x,y,*_ in eligible); yy=sum(y*y for x,y,*_ in eligible)
    xy=sum(2*x*y for x,y,*_ in eligible); t=144*len(eligible)
    snr=len(eligible)>=2 and xx>t and (xx-t)*(yy-t)>xy*xy
    return int(robust),int(snr),len(eligible)


class Replay:
    def __init__(self,mode):
        self.mode=mode;self.tick=-1;self.goal=0;self.obs=None
        self.last=0;self.rows=[];self.samples=[];self.active=[];self.drops=0
        self.command=None;self.wire=bytearray();self.status=[0]*4
        self.cert=False

    def counts(self):
        eq=[r for r in self.active if r[-1]==2]
        if self.mode in "CE": return len(self.samples),0,rank(normal(self.samples))
        if self.mode=="R": return len(eq),len(self.active),rank(normal(eq))
        if self.mode=="S": return 0,len(self.active),rank(normal(eq))
        return 0,0,0

    def decide(self,fixed):
        self.cert=False
        if self.obs is None:
            assert fixed is None
            return (0,0,0,0),None
        theta,omega=(F(x,4096) for x in self.obs); g=F(self.goal,4096)
        actions=A if fixed is None else (fixed,)
        drift=theta+omega/32
        if self.mode=="D":
            u=sat(self.last+512*((g>drift)-(g<drift)),-2048,2048) if fixed is None else fixed
            chosen=(u,3,drift,drift)
        else:
            region=poly(self.active) if self.mode=="S" else [ls(normal(self.samples,True))] if self.mode in "CE" else [ls(normal([r for r in self.active if r[-1]==2]))] if self.mode=="R" else [N]
            assert region
            def forecast(u):
                torque=[sat(k*(F(u,4096)-theta)-d*omega,F(-1,2),F(1,2)) for k,d in region]
                eta=F(17,32)*Q if self.mode=="S" else F(0)
                return drift+min(torque)/128-eta,drift+max(torque)/128+eta
            bounds={u:forecast(u) for u in actions}
            def upper(p): return max(abs(p[0]-g),abs(p[1]-g))
            u=min(actions,key=lambda u:(upper(bounds[u]),abs(u-self.obs[0]),u))
            lo,hi=bounds[u]
            if self.mode=="S":
                self.cert=fixed is None and all(upper((lo,hi))<max(l-g,g-h,F(0)) for v,(l,h) in bounds.items() if v!=u)
            chosen=(u,2 if self.mode=="S" else 1,lo,hi)
        u,kind,lo,hi=chosen
        return (u,kind,lo//Q,-((-hi)//Q)),(lo,hi)

    def feed(self,raw):
        self.wire.extend(raw)
        k,t,c,g,u,x,y,v=W.unpack(raw)
        assert t==c and v in (0,1)
        obs=(x,y) if v else None
        if k==1:
            assert t==0 and obs==(0,0)
            self.tick=t;self.obs=obs
        elif k==2:
            assert t==self.tick and self.obs==obs
            self.goal=g
        elif k==3:
            assert self.mode=="E" and t==8 and obs==self.obs
            self.samples=[]
        elif k==7:
            assert t==24 and obs==self.obs
        elif k==4:
            assert t==self.tick+1 and obs==self.obs and self.goal==g and self.command is None
            self.command=u
        else:
            assert k in (5,6) and (k==5)==bool(v) and t==self.tick+1 and u==self.command
            pre=self.tick if self.obs is not None else 65535
            post=t if v else 65535
            status=0 if not v else 1 if self.obs is None else 2
            flags=0
            if status==2:
                row=(u-self.obs[0],-self.obs[1],4*(y-self.obs[1]),t,2)
                if abs(row[2])+4>=2048: row=(*row[:-1],3)
                status=row[-1];self.rows.append(row)
                if status==2 and self.mode in "CE":
                    self.samples.append(row);flags|=2
                if self.mode in "RS":
                    self.active=(self.active+[row])[-16:];flags|=1
                    if self.mode=="R" and status==2: flags|=2
                    if self.mode=="S":
                        flags|=4
                        while not poly(self.active):
                            assert len(self.active)>1
                            self.active=self.active[1:];self.drops+=1
            self.status[status]+=1
            self.tick=t;self.obs=obs;self.last=u;self.command=None
            a,b,_=self.counts()
            return t,pre,post,status,flags,a,b
        return None
