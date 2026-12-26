"""Known-family finite resource viability. No evaluator deadline or world access."""
from brain import ACTIONS, H, possible, advance_pool


def check_packet(p):
    assert type(p) is tuple and len(p)==9
    t,x,v,prev,reserve,alive,stock,pending,delay=p
    assert all(type(z) is int for z in (t,x,v,reserve,stock,delay))
    assert t>=0 and (x,v) in ((0,0),(4,2),(4,0))
    assert reserve>=0 and stock>=0 and delay in (2,3)
    assert type(alive) is bool and alive==(reserve>0)
    assert (prev=="INIT" if t==0 else prev in ACTIONS)
    assert type(pending) is tuple and pending==tuple(sorted(pending))
    assert all(type(a) is int and type(b) is int and a>0 and 1<=b<=delay
               for a,b in pending)


def model_state(p):
    return p[4],p[1],p[2],p[6],p[7]


def potential(state):
    reserve,_,_,stock,pending=state
    return reserve+stock+sum(n for n,_ in pending)


def lifetime_values(state):
    """Additional living ticks, negative travel q64, negative requests.

    Every living successor has strictly less finite accessible potential;
    terminal transitions contribute costs but zero living ticks. No fixed depth.
    """
    assert state[0]>0
    scores={}
    for action in ACTIONS:
        branch=possible(state,action)
        if branch is None:
            continue  # unauthorized or unaffordable action
        successor,local=branch
        score=local[1:]
        assert score[0]==int(successor is not None)
        if successor is not None:
            assert 0<potential(successor)<potential(state)
            child=max(lifetime_values(successor).values())
            score=tuple(a+b for a,b in zip(score,child))
        scores[action]=score
    assert scores
    return scores


def predict_one(p,action):
    t,x,v,_,reserve,alive,stock,pending,delay=p
    assert alive
    if t==0:
        # B living state is not lawful own input. Its future release cannot be
        # forecast from INIT. Only mandatory H's own mechanical result is known.
        assert action==H and (x,v)==(0,0)
        return {"scope":"PREWARMUP_OWN_ONLY","pose":(x,v),"reserve":reserve-1,
                "alive":reserve>1,"stock":None,"pending":None}
    st=model_state(p)
    branch=possible(st,action)
    assert branch is not None
    successor,local=branch
    if successor is not None:
        e,nx,nv,s,pend=successor
        return {"scope":"POSTWARMUP_FULL_OWN","pose":(nx,nv),"reserve":e,
                "alive":True,"stock":s,"pending":tuple(sorted(pend))}
    # Original possible() terminates at death; the chosen terminal action's
    # own packet still carries actual pose and public release state. Forecast
    # those fields from the same public law (fixed own body=2, delay D).
    dx=-local[2]
    s,pend=advance_pool(stock,pending)
    return {"scope":"POSTWARMUP_FULL_OWN","pose":(x+dx,dx//2),"reserve":0,
            "alive":False,"stock":s,"pending":tuple(sorted((*pend,(2,delay))))}


class LifetimeActor:
    """Single private actor; consumes real own packets once, even at death."""
    def __init__(self):
        self.last=None
        self.issued=None
        self.expected=None
        self.consumed=0
        self.retired=False

    def consume(self,p):
        check_packet(p)
        assert not self.retired
        if self.last is None:
            assert p[0]==0 and p[3]=="INIT" and p[5]
            assert self.issued is None and self.expected is None
        else:
            assert self.issued is not None and self.expected is not None
            assert p[0]==self.last[0]+1 and p[3]==self.issued and p[8]==self.last[8]
            expected=self.expected
            assert p[1:3]==expected["pose"] and p[4]==expected["reserve"]
            assert p[5]==expected["alive"]
            if expected["scope"]=="POSTWARMUP_FULL_OWN":
                assert (p[6],p[7])==(expected["stock"],expected["pending"])
            else:
                assert expected["scope"]=="PREWARMUP_OWN_ONLY" and self.last[0]==0
        self.last=p
        self.issued=None
        self.expected=None
        self.consumed+=1
        self.retired=not p[5]

    def choose(self):
        p=self.last
        assert p is not None and not self.retired and p[5]
        assert self.issued is None and self.expected is None
        if p[0]==0:
            action=H
            decision={"status":"PUBLIC_WARMUP","scores":None,"best":H,
                      "lifetime_scope":"UNKNOWN_OTHER_INFLOW_BEFORE_FIRST_FRESH"}
        else:
            state=model_state(p)
            scores=lifetime_values(state)
            action=max(scores,key=scores.get)  # stable H/M/C insertion order
            decision={"status":"KNOWN_FAMILY_FINITE_VIABILITY","scores":scores,
                      "best":action,"potential":potential(state),
                      "lifetime_scope":"ADDITIONAL_ACTUAL_LIVING_TICKS_CONDITIONAL_ON_LAW"}
        self.issued=action
        self.expected=predict_one(p,action)
        decision["predicted_next_own"]=self.expected
        return action,decision
