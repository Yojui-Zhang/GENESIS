"""Private body-aware finite-horizon recovery. No world, peer plan or solver input."""
from fractions import Fraction as F

H,R,M=0,-2,2
COMMANDS=(H,R,M)  # equal-value tie order
SUPPORT=(-2,0,2)   # public finite next-peer displacement support, not a learned prior

def velocity(v,command):
    assert v in COMMANDS and command in COMMANDS
    return v+max(-2,min(2,command-v))

def terminal(g,v):
    return 20<=g<=22 and v==0

def state_value(n,g,v,allowed):
    if n==0:
        success=terminal(g,v)
        return F(int(success)),success,success
    choices=options(n,g,v,allowed)
    if not choices:
        return F(0),False,False
    return max(x["value"] for x in choices.values()),any(x["possible"] for x in choices.values()),any(x["guaranteed"] for x in choices.values())

def options(n,g,v,allowed):
    assert 1<=n<=3 and g>=16 and v in COMMANDS
    choices={}
    for command in allowed:
        vn=velocity(v,command)
        gaps=tuple(g+d-2*vn for d in SUPPORT)
        if min(gaps)<16:
            continue
        branches=[state_value(n-1,gi,vn,allowed) for gi in gaps]
        choices[command]={"next_velocity":vn,"next_gaps":gaps,
                          "value":sum((x[0] for x in branches),F(0))/len(branches),
                          "possible":any(x[1] for x in branches),
                          "guaranteed":all(x[2] for x in branches)}
    return choices

def serial(choices):
    return {str(k):{**v,"value":str(v["value"])} for k,v in choices.items()}

def validate(p):
    assert type(p) is tuple and len(p)==5
    t,x,v,r,command=p
    assert all(type(i) is int for i in p[:4]) and 0<=t<=5 and 8<=r<=64 and abs(x)<=64 and abs(v)<=128

class Individual:
    def __init__(self,diagnostic):
        self.allowed=(H,M) if diagnostic else COMMANDS
        self.diagnostic=diagnostic
        self.last=None
        self.previous="INIT"
        self.forecast_gap=None
        self.repair=False
    def receive(self,p):
        validate(p)
        t,x,v,r,previous=p
        assert t==(0 if self.last is None else self.last[0]+1) and previous==self.previous
        event=None
        if self.last is not None:
            dx=x-self.last[1]
            vprev=self.last[2]//64
            vn=velocity(vprev,self.previous)
            assert dx==2*vn and v==64*vn
            db=dx+r-self.last[3]
            assert db in SUPPORT
            error=None if self.forecast_gap is None else r+8-self.forecast_gap
            if error is not None and error!=0:
                self.repair=True
            event={"actual_dx_A":dx,"actual_dx_B_inferred":db,"actual_velocity":vn,
                   "prior_point_gap":self.forecast_gap,"point_error":error,
                   "expanded_support":self.repair}
        self.last=p
        return event
    def propose(self,p):
        event=self.receive(p)
        t,x,v,r,_=p
        g=r+8
        assert t<5 and v%64==0
        v//=64
        if t==0:
            command=H
            self.forecast_gap=None
            decision={"phase":"warmup"}
        elif t==1:
            assert event is not None
            estimate=event["actual_dx_B_inferred"]
            forecasts={a:g+estimate-2*velocity(v,a) for a in self.allowed
                       if g+estimate-2*velocity(v,a)>=16}
            assert forecasts
            command=min(forecasts,key=lambda a:max(20-forecasts[a],forecasts[a]-22,0))
            self.forecast_gap=forecasts[command]
            decision={"phase":"point_model","peer_estimate":estimate,
                      "hypothetical_gaps":forecasts,"point_gap":self.forecast_gap}
        else:
            assert self.repair
            choices=options(5-t,g,v,self.allowed)
            if choices:
                command=max(choices,key=lambda a:choices[a]["value"])
                status="MODELED_POSSIBLE" if choices[command]["possible"] else "NO_MODELED_GOAL"
            else:
                assert self.diagnostic # isolated forced control only, never safe actor policy
                command=H
                status="NO_SAFE_PLAN_FORCED_DIAGNOSTIC"
            decision={"phase":"bounded_recovery","remaining":5-t,"status":status,
                      "support":SUPPORT,"choices":serial(choices),
                      "one_tick":serial(options(1,g,v,self.allowed)) if t==2 else None}
            self.forecast_gap=None # never infer exact future from support
        self.previous=command
        return command,event,decision
    def finish(self,p):
        event=self.receive(p)
        assert p[0]==5
        return terminal(p[3]+8,p[2]//64),event

class WaypointPeer:
    def __init__(self,goals):
        self.goals=tuple(goals)
        self.index=0
        self.last=None
        self.previous="INIT"
    def receive(self,p):
        validate(p)
        assert p[0]==(0 if self.last is None else self.last[0]+1) and p[-1]==self.previous
        self.last=p
    def propose(self,p):
        self.receive(p)
        while self.index<len(self.goals)-1 and p[1]==self.goals[self.index]:
            self.index+=1
        goal=self.goals[self.index]
        self.previous=(goal>p[1])-(goal<p[1])
        return self.previous
    def finish(self,p):
        self.receive(p)
        return p[1]==self.goals[-1]
