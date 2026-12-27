"""E36 public geometry and exact finite float64 Bellman recurrences; no native environment."""
from collections import Counter
from hashlib import sha256
from typing import NamedTuple
import numpy as np

H=64
N=37
START=36
GOAL=47
TOL=1e-12
MOVES=((-1,0),(0,1),(1,0),(0,-1))


def outcome(s,u):
    assert 0<=s<N and 0<=u<4
    row,col=divmod(s,12)
    dr,dc=MOVES[u]
    dest=12*min(3,max(0,row+dr))+min(11,max(0,col+dc))
    if 37<=dest<=46:
        return START,-100,False
    return dest,-1,dest==GOAL


def law(s,u):
    d=outcome(s,u)
    slip=Counter(outcome(s,v) for v in ((u-1)%4,u,(u+1)%4))
    assert d in slip and sum(slip.values())==3
    return d,tuple(sorted(slip.items()))


LAWS=tuple(tuple(law(s,u) for u in range(4)) for s in range(N))


def odds(a,b):
    return (2.**b)/(3.**(a+b))


def weights(a,b):
    r=odds(a,b)
    return 1./(1.+r), r/(1.+r)


def best(actions):
    """Global max goal, within numerical goal tolerance maximize return, then first action."""
    assert actions.shape[-2:]==(4,2)
    g=actions[...,0]
    v=actions[...,1]
    admissible=g>=np.max(g,axis=-1,keepdims=True)-TOL
    u=np.argmax(np.where(admissible,v,-np.inf),axis=-1)
    pair=np.take_along_axis(actions,u[...,None,None],axis=-2)[...,0,:]
    return u.astype(np.uint8),pair


def worst(d,s):
    """Rectangular minimum lex goal then return; D ties deterministically."""
    use_s=(s[...,0]<d[...,0]-TOL)|((np.abs(s[...,0]-d[...,0])<=TOL)&(s[...,1]<d[...,1]))
    return np.where(use_s[...,None],s,d)


def future(prev,o):
    dest,reward,terminal=o
    g,v=(1.,0.) if terminal else prev[dest]
    return np.array((g,v+reward),dtype=np.float64)


def known_and_robust():
    # Values and chosen action tables; action values for QMDP known-D/S.
    D=np.zeros((H+1,N,2))
    S=np.zeros_like(D)
    R=np.zeros_like(D)
    DA=np.zeros((H+1,N,4,2))
    SA=np.zeros_like(DA)
    DP=np.zeros((H+1,N),dtype=np.uint8)
    SP=np.zeros_like(DP)
    RP=np.zeros_like(DP)
    for h in range(1,H+1):
        ra=np.empty((N,4,2))
        for s,actions in enumerate(LAWS):
            for u,(d,slip) in enumerate(actions):
                DA[h,s,u]=future(D[h-1],d)
                SA[h,s,u]=sum((k/3)*future(S[h-1],o) for o,k in slip)
                rd=future(R[h-1],d)
                rs=sum((k/3)*future(R[h-1] if o==d else S[h-1],o) for o,k in slip)
                ra[s,u]=worst(rd,rs)
        DP[h],D[h]=best(DA[h])
        SP[h],S[h]=best(SA[h])
        RP[h],R[h]=best(ra)
    return D,S,R,DA,SA,DP,SP,RP


def bayes(S):
    # For each h, n=H-h+1 count indices; square includes unreachable a+b>H-h.
    # Store all value/policy slices for reproducibility, no recursive tree expansion.
    V=[np.zeros((H+1,H+1,N,2),dtype=np.float64)]
    P=[np.zeros((H+1,H+1,N),dtype=np.uint8)]
    for h in range(1,H+1):
        n=H-h+1
        prev=V[-1]
        # Internal appended goal only for vector gathering; stored states remain exactly 37.
        goal=np.zeros((n+1,n+1,1,2),dtype=np.float64)
        goal[...,0]=1.
        padded=np.concatenate((prev,goal),axis=2)
        a=np.arange(n,dtype=np.float64)[:,None]
        b=np.arange(n,dtype=np.float64)[None,:]
        wd,ws=weights(a,b)
        choices=np.empty((n,n,N,4,2),dtype=np.float64)
        for u in range(4):
            rows=[acts[u] for acts in LAWS]
            for m in (1,2,3):
                ids=[s for s,(d,slip) in enumerate(rows) if dict(slip)[d]==m]
                if not ids:
                    continue
                dest=[N if rows[s][0][2] else rows[s][0][0] for s in ids]
                reward=np.array([rows[s][0][1] for s in ids],dtype=np.float64)
                da,db=int(m==1),int(m==2)
                matched=padded[da:da+n,db:db+n,dest,:].copy()
                matched[...,1]+=reward
                off=np.zeros((len(ids),2),dtype=np.float64)
                for j,s in enumerate(ids):
                    d,slip=rows[s]
                    off[j]=sum((k/3)*future(S[h-1],o) for o,k in slip if o!=d)
                choices[:,:,ids,u,:]=(wd+ws*(m/3))[...,None,None]*matched+ws[...,None,None]*off
        pol,val=best(choices)
        V.append(val)
        P.append(pol)
    return tuple(V),tuple(P)


def digest(arrays):
    hasher=sha256()
    n=0
    for a in arrays:
        assert a.flags.c_contiguous and a.dtype in (np.dtype("float64"),np.dtype("uint8"))
        hasher.update(memoryview(a).cast("B"))
        n+=a.nbytes
    return hasher.hexdigest(),n


class Plan:
    __slots__=("D","S","R","DA","SA","DP","SP","RP","V","P")
    def __init__(self):
        self.D,self.S,self.R,self.DA,self.SA,self.DP,self.SP,self.RP=known_and_robust()
        self.V,self.P=bayes(self.S)
        for a in (self.D,self.S,self.R,self.DA,self.SA,self.DP,self.SP,self.RP,*self.V,*self.P):
            assert np.all(np.isfinite(a))
            a.flags.writeable=False

    def record(self):
        vd,vb=digest((self.D,self.S,self.R,self.DA,self.SA,*self.V))
        pd,pb=digest((self.DP,self.SP,self.RP,*self.P))
        lower_R=3.**-13
        lower_C=.5+.5*lower_R
        # Conservative H-sized numerical accumulation of the declared goal-tie tolerance.
        assert self.R[H,START,0]>=lower_R-2*H*TOL
        assert self.V[H][0,0,START,0]>=lower_C-2*H*TOL
        return dict(horizon=H,states=N,count_shape_rule="[H-h+1,H-h+1,37,(2 values)]",lex_tolerance=TOL,
                    value_sha=vd,value_bytes=vb,policy_sha=pd,policy_bytes=pb,total_bytes=vb+pb,
                    R_start=tuple(map(float,self.R[H,START])),C_start=tuple(map(float,self.V[H][0,0,START])),
                    exact_arithmetic_lower_bounds=(lower_R,lower_C),bound_tolerance=2*H*TOL,arithmetic="float64")

    def select(self,arm,h,s,a,b,only_s):
        assert arm in ("R","Q","C") and 1<=h<=H and 0<=s<N and 0<=a and 0<=b and a+b<=H-h
        if only_s:
            u,pair=self.SP[h,s],self.S[h,s]
        elif arm=="R":
            u,pair=self.RP[h,s],self.R[h,s]
        elif arm=="C":
            u,pair=self.P[h][a,b,s],self.V[h][a,b,s]
        else:
            wd,ws=weights(a,b)
            u,pair=best(wd*self.DA[h,s]+ws*self.SA[h,s])
        g,v=map(float,pair)
        assert 0<=int(u)<4 and -1e-12<=g<=1+1e-12 and -100*h-1e-9<=v<=0
        return int(u),g,v


class Proposal(NamedTuple):
    source: int
    action: int
    goal: float
    value: float


class Actor:
    __slots__=("arm","plan","current","h","a","b","only_s","pending","counts","first_off_d")
    def __init__(self,arm,plan,initial):
        assert arm in ("R","Q","C") and initial==START
        self.arm,self.plan,self.current=arm,plan,initial
        self.h=H
        self.a=self.b=0
        self.only_s=False
        self.pending=None
        self.counts=Counter()
        self.first_off_d=None

    def propose(self,s):
        assert self.pending is None and type(s) is int and s==self.current and self.h>0
        p=Proposal(s,*self.plan.select(self.arm,self.h,s,self.a,self.b,self.only_s))
        self.pending=p
        self.counts["proposals"]+=1
        return p

    def consume(self,p,fresh):
        assert p is self.pending and type(fresh) is tuple and len(fresh)==3
        assert type(fresh[0]) is int and type(fresh[1]) is int and type(fresh[2]) is bool
        d,slip=LAWS[p.source][p.action]
        outcomes=dict(slip)
        assert fresh in outcomes
        if fresh==d:
            self.counts["dry_matches"]+=1
            m=outcomes[d]
            self.counts[f"match_m{m}"]+=1
            if not self.only_s:
                self.a+=int(m==1)
                self.b+=int(m==2)
        else:
            self.counts["off_d"]+=1
            if not self.only_s:
                self.first_off_d=H-self.h+1
                self.only_s=True
        self.h-=1
        self.current=fresh[0]
        self.pending=None
        self.counts["receipts"]+=1
        # Explicit slip mass remains positive even if rounded dry weight reaches 1.
        assert self.only_s or weights(self.a,self.b)[1]>0
