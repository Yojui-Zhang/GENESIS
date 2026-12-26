"""Finite-horizon survival planner on private own state and public regional receipts."""
H,M,C="H","M","C"
ACTIONS=(H,M,C)

def advance_pool(stock,pending):
    after=[]
    for remaining,due in pending:
        assert type(remaining) is int and remaining>0 and type(due) is int and due>=1
        if due==1:
            remaining-=1
            stock+=1
            due=1
        else:
            due-=1
        if remaining:
            after.append((remaining,due))
    return stock,tuple(after)

def possible(state,action):
    reserve,x,v,stock,pending=state
    if action==M and (x,v)!=(0,0):return None
    if action==C and (x,v)!=(4,0):return None
    target=2 if action==M else 0
    vn=v+max(-2,min(2,target-v))
    dx=2*vn
    nx=x+dx
    assert nx in (0,4) and dx in (0,4)
    cost=1+int(dx!=0)
    if reserve<cost:return None
    nr=reserve-cost
    requests=int(action==C)
    if nr==0:
        return None,(0,0,-dx,-requests)
    if action==C and nx==4 and vn==0 and stock>0:
        stock-=1
        nr+=1
    stock,pending=advance_pool(stock,pending)
    return (nr,nx,vn,stock,pending),(0,1,-dx,-requests)

def plans(remaining,state):
    if remaining==0:return (1,0,0,0)
    scores=values(remaining,state)
    assert scores
    return max(scores.values())

def values(remaining,state):
    assert 1<=remaining<=5
    out={}
    for action in ACTIONS:
        branch=possible(state,action)
        if branch is None:continue
        nextstate,local=branch
        if nextstate is None:
            out[action]=local
        else:
            child=plans(remaining-1,nextstate)
            out[action]=tuple(x+y for x,y in zip(local,child))
    return out

def check(p):
    assert type(p) is tuple and len(p)==9
    t,x,v,prev,reserve,alive,stock,pending,delay=p
    assert all(type(z) is int for z in (t,x,v,reserve,stock,delay))
    assert 0<=t<=6 and x in (0,4) and v in (0,2) and reserve>=0 and stock>=0
    assert delay in (2,3) and type(alive) is bool and alive==(reserve>0)
    assert prev=="INIT" if t==0 else prev in ACTIONS
    assert type(pending) is tuple
    assert all(type(a) is int and type(b) is int and a>0 and b>=1 for a,b in pending)

class Individual:
    """No reference to evaluator ledger, B living state, world, root, or hidden labels."""
    def __init__(self,forced):
        self.forced=forced
        self.last=None
        self.previous="INIT"
        self.retired=False
    def consume(self,p):
        check(p)
        assert not self.retired
        assert p[0]==(0 if self.last is None else self.last[0]+1) and p[3]==self.previous
        self.last=p
    def choose(self,p):
        self.consume(p)
        t,x,v,prev,e,alive,stock,pending,_=p
        assert alive and t<6
        if t==0:
            action=H
            decision={"status":"PUBLIC_WARMUP"}
        else:
            scores=values(6-t,(e,x,v,stock,pending))
            best=max(scores,key=scores.get)
            action=(H,M,H,C,C,H)[t] if self.forced else best
            assert action in scores
            decision={"status":"FORCED_DIAGNOSTIC" if self.forced else
                      "SURVIVAL_FEASIBLE" if scores[best][0] else "NO_FEASIBLE_SURVIVAL",
                      "scores":scores,"best":best}
        self.previous=action
        return action,decision
    def finish(self,p):
        self.consume(p)
        assert not p[5] or p[0]==6
        self.retired=True
        return p[5] and p[0]==6
