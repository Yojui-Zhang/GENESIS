"""Private finite survival planner, optional costly remote information."""
from fractions import Fraction as F
from functools import lru_cache
H,M,C="H","M","C"
ACTIONS=(H,M,C)
AXES=("X","Y")

@lru_cache(None)
def values(n,e,x,v,support):
    """Expected lexicographic goal/time/cost over legal current local hypotheses."""
    assert n>0 and e>0 and x in (0,4) and v in (0,2) and support
    out={}
    for a in ACTIONS:
        if a==M and (x,v)!=(0,0):continue
        if a==C and (x,v)!=(4,0):continue
        nv=2 if a==M else 0
        nx=x+2*nv
        assert nx in (0,4)
        cost=1+int(nx!=x)
        if e<cost:continue
        ne=e-cost
        local=(F(0),F(int(ne>0)),F(-abs(nx-x)),F(-int(a==C)))
        if ne==0:
            out[a]=local
            continue
        # Hypothetical own observation partitions the hypotheses after actual arrival.
        groups={}
        for stock in support:
            grant=int(a==C and stock>0)
            ns=stock-grant
            observation=ns if nx==4 else None
            groups.setdefault((ne+grant,observation),[]).append(ns)
        result=[F(0)]*4
        for (reserve,observation),stocks in groups.items():
            weight=F(len(stocks),len(support))
            future=(F(1),F(0),F(0),F(0)) if n==1 else best(n-1,reserve,nx,nv,tuple(stocks))[1]
            for i,value in enumerate(future):result[i]+=weight*value
        out[a]=tuple(x+y for x,y in zip(local,result))
    assert out
    return out

def best(n,e,x,v,support):
    vals=values(n,e,x,v,support)
    action=max(vals,key=vals.get)
    return action,vals[action]

def fmt(values):
    return [str(i) for i in values]

def check(p):
    assert type(p) is tuple and len(p)==10
    t,x,y,vx,vy,previous,e,alive,site,stock=p
    assert all(type(n) is int for n in (t,x,y,vx,vy,e)) and 0<=t<=6
    assert (x,y) in ((0,0),(4,0),(0,4)) and (vx,vy) in ((0,0),(2,0),(0,2))
    assert type(alive) is bool and alive==(e>0)
    assert previous=="INIT" if t==0 else previous in ("H","MX","MY","C")
    assert site==("X" if x==4 else "Y" if y==4 else None)
    assert stock is None if site is None else (type(stock) is int and 0<=stock<=4)

class Individual:
    def __init__(self,mode):
        assert mode in ("candidate","noquery","forced_paid")
        self.mode=mode
        self.last=None
        self.previous="INIT"
        self.reserve=None
        self.support=(0,4)
        self.target=None
        self.request=None
        self.phase="mount"
    def mount_query(self,p):
        check(p); assert p[0]==0 and p[7] and self.phase=="mount"
        self.last=p
        self.reserve=p[6]
        skip=best(6,self.reserve,0,0,(0,4))[1][0]
        paid=best(6,self.reserve-1,0,0,(4,))[1][0] if self.reserve>1 else F(0)
        self.request="X" if (self.mode=="forced_paid" or (self.mode=="candidate" and paid>skip)) else None
        self.phase="query"
        return self.request,{"skip_survival":str(skip),"paid_survival":str(paid),"selected_query":self.request,
                             "status":"FORCED_DIAGNOSTIC" if self.mode=="forced_paid" else "MODEL_QUERY_DECISION"}
    def query_receipt(self,receipt):
        assert self.phase=="query"
        if self.request is None:
            assert receipt is None
            self.target="X" # symmetric unknown tie
        else:
            assert type(receipt) is tuple and len(receipt)==4 and receipt[0]==self.request
            _,stock,reserve,alive=receipt
            assert reserve==self.reserve-1 and alive and stock in (0,4)
            self.reserve=reserve
            self.target=self.request if stock==4 else ("Y" if self.request=="X" else "X")
            self.support=(4,) # logically inferred from exact-one public family, not second read
        self.phase="motion"
    def consume(self,p):
        check(p)
        assert self.phase=="motion" and p[0]==self.last[0]+1 and p[5]==self.previous
        self.last=p
        self.reserve=p[6]
        if p[8] is not None:
            assert p[8]==self.target
            self.support=(p[9],)
    def propose(self,p=None):
        assert self.phase=="motion"
        if p is not None:self.consume(p)
        t,x,y,vx,vy,_,_,_,_,_=self.last
        assert t<6 and self.reserve>0
        pos=x if self.target=="X" else y
        vel=vx if self.target=="X" else vy
        vals=values(6-t,self.reserve,pos,vel,self.support)
        action=max(vals,key=vals.get)
        if self.mode=="forced_paid":
            action=(M,H,C,H,H,H)[t]
            assert action in vals
        command="M"+self.target if action==M else action
        self.previous=command
        return command,{"target":self.target,"support":self.support,"reserve_used":self.reserve,
                        "scores":{a:fmt(v) for a,v in vals.items()},"selected":action,
                        "forecast":"CERTIFIED_IN_FAMILY" if vals[action][0]==1 else "UNKNOWN" if vals[action][0]>0 else "NO_FEASIBLE_SURVIVAL",
                        "forced":self.mode=="forced_paid"}
    def finish(self,p):
        self.consume(p)
        assert p[0]==6 or not p[7]
        self.phase="retired"
        return p[7] and p[0]==6
