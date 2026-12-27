"""Exact N/L local Bellman and one remote step over the same L continuation."""
from collections import Counter
import math
from typing import NamedTuple

H=12
GAMMA=.95
TOL=1e-12
MISS_CAP=1_000_000
# E,S,N,W,SAMPLE,CHECK0,CHECK1
MOTIONS=((1,0),(0,1),(0,-1),(-1,0))
SAMPLE=4


def legal(pos):
    x,y=pos
    return tuple(u for u in range(7) if not (u==1 and y==3 or u==2 and y==0 or u==3 and x==0))


def move(pos,u):
    x,y=pos
    dx,dy=MOTIONS[u]
    return x+dx,y+dy


def location(rocks,pos):
    return rocks.index(pos) if pos in rocks else None


def replace(p,i,value):
    return tuple(value if j==i else x for j,x in enumerate(p))


def accuracy(pos,rock):
    return (1+2**(-math.sqrt((pos[0]-rock[0])**2+(pos[1]-rock[1])**2)/20))*.5


def branches(p,i,q):
    """Real and analytic Bayes update share only the public sensor formula."""
    good=p[i]
    for obs,lg,lb in (("G",q,1-q),("B",1-q,q)):
        mass=good*lg+(1-good)*lb
        if mass>0:
            posterior=good*lg/mass
            if 0<good<1 and 0<q<1:
                posterior=max(math.nextafter(0.,1.),min(math.nextafter(1.,0.),posterior))
            yield obs,mass,replace(p,i,posterior)


class Budget:
    __slots__=("misses","contexts")
    def __init__(self):
        self.misses=0
        self.contexts=0
    def miss(self):
        assert self.misses<MISS_CAP
        self.misses+=1


class LocalDP:
    __slots__=("rocks","can_check","budget","cache")
    def __init__(self,rocks,can_check,budget):
        self.rocks=rocks
        self.can_check=can_check
        self.budget=budget
        self.cache={}
        budget.contexts+=1

    def best(self,h,pos,p):
        if h==0 or pos[0]==4:
            return None,0.,0.
        key=h,pos,p
        if key in self.cache:
            return self.cache[key]
        self.budget.miss()
        def future(npos,np):
            return self.best(h-1,npos,np)[1]
        scores=[]
        at=location(self.rocks,pos)
        for u in legal(pos):
            if u<4:
                new_pos=move(pos,u)
                value=10. if new_pos[0]==4 else GAMMA*future(new_pos,p)
            elif u==SAMPLE:
                value=GAMMA*future(pos,p) if at is None else 10*(2*p[at]-1)+GAMMA*future(pos,replace(p,at,0.))
            elif self.can_check and at==u-5:
                value=GAMMA*sum(m*future(pos,np) for _,m,np in branches(p,at,1.))
            else:
                continue
            scores.append((u,value))
        maximum=max(v for _,v in scores)
        u,chosen=next(item for item in scores if item[1]>=maximum-TOL)
        # Bellman continuation is the exact maximum; the tie-chosen score is
        # distinct (within TOL), retained for P without lowering the recurrence.
        result=(u,maximum,chosen)
        self.cache[key]=result
        return result


class Proposal(NamedTuple):
    source: tuple
    h: int
    beliefs: tuple
    action: int
    value: float
    local_action: int
    local_value: float
    prior_next_local_action: int | None
    prior_next_local_value: float | None


def propose(arm,rocks,pos,p,h,budget):
    assert arm in ("N","L","V") and 1<=h<=H and all(0<=v<=1 for v in p)
    local=LocalDP(rocks,True,budget)
    nocheck=None
    try:
        lu,lv,lchosen=local.best(h,pos,p)
        u,v=lu,lchosen
        old_u=old_v=None
        if arm=="N":
            nocheck=LocalDP(rocks,False,budget)
            u,_,v=nocheck.best(h,pos,p)
        elif arm=="V":
            remote=[]
            for i,rock in enumerate(rocks):
                if rock==pos:
                    continue
                q=accuracy(pos,rock)
                total=0.
                for _,mass,np in branches(p,i,q):
                    context=LocalDP(rocks,True,budget)
                    try:
                        total+=mass*context.best(h-1,pos,np)[1]
                    finally:
                        context.cache.clear()
                remote.append((i+5,GAMMA*total))
            if remote:
                maximum=max(v for _,v in remote)
                if maximum>lv+TOL:
                    u,v=next(item for item in remote if item[1]>=maximum-TOL and item[1]>lv+TOL)
                    old_u,old_v,_=local.best(h-1,pos,p)
        return Proposal(pos,h,p,u,v,lu,lv,old_u,old_v)
    finally:
        local.cache.clear()
        if nocheck is not None:
            nocheck.cache.clear()


def receive(rocks,p,pos,u,fresh):
    """Use only actual chosen action and own (position, observation, reward, terminal)."""
    npos,obs,reward,terminal=fresh
    assert type(terminal) is bool and type(reward) is int
    assert u in legal(pos)
    if u<4:
        assert npos==move(pos,u) and terminal==(npos[0]==4)
        assert obs=="-" and reward==(10 if terminal else 0)
        return p
    assert npos==pos and not terminal
    if u==SAMPLE:
        i=location(rocks,pos)
        assert obs=="-"
        if i is None:
            assert reward==0
            return p
        assert reward in (-10,10)
        assert not ((p[i]==0 and reward==10) or (p[i]==1 and reward==-10))
        return replace(p,i,0.)
    assert obs in ("G","B") and reward==0
    i=u-5
    q=accuracy(pos,rocks[i])
    posterior=next((np for code,_,np in branches(p,i,q) if code==obs),None)
    assert posterior is not None
    return posterior


class Actor:
    __slots__=("arm","rocks","position","beliefs","h","budget","pending","counts")
    def __init__(self,arm,rocks,position,budget):
        assert len(rocks)==2 and len(set(rocks))==2 and position not in rocks
        self.arm,self.rocks,self.position=arm,rocks,position
        self.h=H
        self.beliefs=(.5,.5)
        self.budget=budget
        self.pending=None
        self.counts=Counter()

    def select(self,pos):
        assert self.pending is None and pos==self.position and self.h>0
        p=propose(self.arm,self.rocks,pos,self.beliefs,self.h,self.budget)
        self.pending=p
        self.counts["proposals"]+=1
        return p

    def consume(self,p,fresh):
        assert self.pending is p
        self.beliefs=receive(self.rocks,self.beliefs,self.position,p.action,fresh)
        self.position=fresh[0]
        self.h-=1
        self.pending=None
        self.counts["receipts"]+=1
        return self.beliefs
