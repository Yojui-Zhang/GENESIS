"""Tiny private finite-hypothesis planner. No world/solver/imports or peer plans."""
from fractions import Fraction as F
from itertools import product

AXES=("X","Y")
MISS=65535
ACTIONS=tuple((axis,m) for m in (0,4) for axis in AXES) # ties: HOLD, X
HYPOTHESES=tuple(product((-1,1),repeat=4))
COST=F(1,10)

def hindex(axis):
    return 0 if axis=="X" else 2

def fmt(value):
    return str(value)

class Brain:
    """Externally assigned terminal proximity goal and private hypothetical motion support."""
    def __init__(self,mode):
        assert mode in ("model","fixedX","fixedY","noquery","forcedX")
        self.mode=mode
        self.support=HYPOTHESES
        self.gaps=None
        self.axis=None
        self.action=None
        self.request=None
        self.phase=0
    def mount(self,pose,ranges):
        assert self.phase==0 and pose==(0,0,0,0,0,"INIT")
        assert len(ranges)==2 and all(type(r) is int and r in (14,24) for r in ranges)
        self.gaps=tuple(r+8 for r in ranges)
        self.phase=1
        return "H"
    def reading(self,h,axis):
        j=hindex(axis)
        return self.gaps[j//2]+2*h[j]-8
    def outcome(self,h,action):
        axis,m=action
        j=hindex(axis)
        free=self.gaps[j//2]+2*(h[j]+h[j+1])-m
        overlap=max(0,16-free)
        assert overlap%2==0
        correction=overlap//2
        gap=max(16,free)
        advance=m-correction
        return gap,advance,(18<=gap<=22 and correction==0)
    def estimate(self,support,action):
        if not support:
            return {"p":None,"lower":None,"upper":None,"utility":None,
                    "gap":None,"advance":None}
        outcomes=[self.outcome(h,action) for h in support]
        vals=[int(o[2]) for o in outcomes]
        p=F(sum(vals),len(vals))
        return {"p":fmt(p),"lower":min(vals),"upper":max(vals),
                "utility":fmt(p-(COST if action[1] else 0)),
                "gap":[min(o[0] for o in outcomes),max(o[0] for o in outcomes)],
                "advance":[min(o[1] for o in outcomes),max(o[1] for o in outcomes)]}
    def best(self,support):
        assert support
        return max(ACTIONS,key=lambda a:F(self.estimate(support,a)["utility"]))
    def value(self,support):
        return F(self.estimate(support,self.best(support))["utility"])
    def plan_query(self,pose):
        assert self.phase==1 and pose==(1,0,0,0,0,"H")
        direct=self.value(self.support)
        scores={}
        for axis in AXES:
            groups={}
            for h in self.support:
                groups.setdefault(self.reading(h,axis),[]).append(h)
            scores[axis]=sum(F(len(g),len(self.support))*self.value(tuple(g)) for g in groups.values())-COST
        if self.mode=="model":
            q=max(AXES,key=lambda a:scores[a])
            self.request=q if scores[q]>direct else None
        elif self.mode=="noquery":
            self.request=None
        else:
            self.request="Y" if self.mode=="fixedY" else "X"
        self.phase=2
        return self.request,{"direct":fmt(direct),"query_values":{a:fmt(v) for a,v in scores.items()},
                             "support":self.support,"request":self.request}
    def decide(self,receipt):
        assert self.phase==2
        if self.request is None:
            assert receipt is None
        else:
            assert type(receipt) is tuple and len(receipt)==2 and receipt[0]==self.request
            distance=receipt[1]
            assert type(distance) is int and (0<distance<=64 or distance==MISS)
            self.support=tuple(h for h in self.support if distance!=MISS and self.reading(h,self.request)==distance)
        if not self.support:
            self.action=(self.request or "X",0)
        elif self.mode=="forcedX":
            self.action=("X",4)
        else:
            self.action=self.best(self.support)
        self.axis,m=self.action
        est=self.estimate(self.support,self.action)
        forecast="CERTIFIED" if est["lower"]==1 else "IMPOSSIBLE" if est["upper"]==0 else "UNKNOWN"
        command=self.axis+"+2" if m else "H"
        self.phase=3
        return command,{"chosen":self.action,"forecast":forecast,"estimate":est,
                        "support":self.support,
                        "all_estimates":[[a,self.estimate(self.support,a)] for a in ACTIONS]}
    def finish(self,pose,receipt):
        assert self.phase==3 and type(pose) is tuple and len(pose)==6 and pose[0]==2
        assert all(type(v) is int for v in pose[:5])
        assert type(receipt) is tuple and len(receipt)==2 and receipt[0]==self.axis
        assert type(receipt[1]) is int and (0<receipt[1]<=64 or receipt[1]==MISS)
        _,x,y,vx,vy,previous=pose
        axis,m=self.action
        assert previous==(axis+"+2" if m else "H")
        advance=x if axis=="X" else y
        other=y if axis=="X" else x
        distance=receipt[1]
        if distance==MISS:
            gap=None
            self.support=()
            goal=False
        else:
            gap=distance+8
            self.support=tuple(h for h in self.support if self.outcome(h,self.action)[:2]==(gap,advance))
            goal=bool(18<=gap<=22 and advance==m and other==0)
        self.phase=4
        return {"goal":goal,"gap":gap,"advance":advance,"terminal_support":self.support}

class Peer:
    """Separate private waypoint consumer; no access to other actors or brain."""
    def __init__(self,goals):
        self.goals=tuple(goals)
        self.index=0
        self.last=None
        self.previous="INIT"
    def receive(self,p):
        assert type(p) is tuple and len(p)==4
        t,x,v,prev=p
        assert t==(0 if self.last is None else self.last[0]+1) and prev==self.previous
        self.last=p
    def choose(self,p):
        self.receive(p)
        t,x,_,_=p
        assert t<2
        if self.index==0 and x==self.goals[0]:
            self.index=1
        goal=self.goals[self.index]
        self.previous=(goal>x)-(goal<x)
        return self.previous
    def finish(self,p):
        self.receive(p)
        assert p[0]==2
        return p[1]==self.goals[-1]
