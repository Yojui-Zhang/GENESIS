"""PET01 private policies; no evaluator/world/other actor input."""
from fractions import Fraction as F
from typing import NamedTuple

HORIZON=8
MODES=("retain","reset","always")
ZERO=(0,0)
DEPOT=-4
GOALS={"A":"survive_then_own_X","B":"survival_preserving_service"}


class Own(NamedTuple):
    id: str
    tick: int
    reserve: tuple
    alive: bool
    pose_q: tuple
    velocity_q: tuple
    ray_q: int
    local_depot_y: int | None
    previous: str
    outcome: str
    gave: tuple
    got: tuple


def check(p):
    assert type(p) is Own and p.id in GOALS and type(p.tick) is int and 0<=p.tick<=HORIZON
    assert type(p.alive) is bool and p.alive==(sum(p.reserve)>0)
    assert all(type(v) is int and v>=0 for a in (p.reserve,p.gave,p.got) for v in a)
    assert all(len(a)==2 for a in (p.reserve,p.gave,p.got))
    assert p.pose_q in (((0,0,64),(DEPOT,0,64)) if p.id=="A" else ((22,0,64),))
    assert p.velocity_q in (((0,0,0),(-128,0,0)) if p.id=="A" else ((0,0,0),))
    assert p.ray_q in (14,18)
    assert ((type(p.local_depot_y) is int and 0<=p.local_depot_y<=2) if p.pose_q[0]==DEPOT
            else p.local_depot_y is None)
    assert p.previous in ("INIT","H","M","C2","UNIT","REPAY","BULK","SERVE")
    assert p.outcome in ("NONE","MATCH","NO_MATCH","DEPOT","NO_DEPOT")
    assert (p.previous=="INIT")== (p.tick==0)
    if p.outcome in ("NONE","NO_MATCH","NO_DEPOT"):
        assert p.gave==p.got==ZERO


def local(p):
    """Known physical alternative; no remote inventory lookup."""
    x,y=p.reserve
    rem=HORIZON-p.tick
    if x>=rem and y>=rem and x+y>2*rem:
        return "H"
    if p.pose_q[0]==0:
        # One real displacement, one brake, then pickup before upkeep.
        # Need Y to pay two intervening ticks, X for travel+depot+upkeep.
        if p.velocity_q==(0,0,0) and rem>=3 and y>=2 and y+2>=rem and x>=rem+4 and x+y+2>2*rem+4:
            return "M"
    elif p.velocity_q!= (0,0,0):
        return "H"
    elif p.local_depot_y==2 and y<rem and y+2>=rem and x>=rem+3 and x+y+2>2*rem+3:
        return "C2"
    return "H"


def bulk_projection(trial):
    """Heuristic across magnitudes; exact equal-class support only a comparator."""
    p=F(2,3) if trial==1 else F(1,3)
    exact=F(1,2) if trial==1 else F(0) if trial==0 else F(1,3)
    value=3*p+(1-p)
    return dict(p=str(p),expected_X=str(value),calibrated=False,
                exact_p=str(exact),exact_expected_X=str(3*exact+(1-exact)),
                exact_choice="M",local_X=2,last_receipt_choice="BULK" if value>2 else "M")


class Actor:
    def __init__(self,p):
        check(p)
        assert p.tick==0
        self.id=p.id
        self.goal=GOALS[p.id]
        self.current=p
        self.trial=None
        self.obligation=False
        self.pending=None
        self.mode=None

    def branch(self,mode):
        assert self.id=="A" and self.current.tick==3 and self.pending is None and not self.obligation
        assert self.mode is None and mode in MODES
        self.mode=mode
        if mode=="reset":
            self.trial=None

    def private(self):
        assert self.pending is None
        return dict(id=self.id,goal=self.goal,current=self.current._asdict(),
                    trial=self.trial,obligation=self.obligation,mode=self.mode)

    def propose(self):
        p=self.current
        assert p.alive and p.tick<HORIZON and self.pending is None
        t=p.tick+1
        cap=0
        info={}
        if self.id=="B":
            if t in (1,4):
                cap=min(2,max(0,p.reserve[1]-(HORIZON-p.tick)))
                cmd="SERVE" if cap else "H"
                info=dict(own_capacity=cap,rule="surplus_after_own_upkeep")
            elif t==2 and self.obligation:
                assert min(p.reserve)>=1
                cmd="REPAY"
            else:
                cmd="H"
        elif t==1:
            cmd="UNIT"
            assert self.trial is None
        elif t==2:
            cmd="REPAY" if self.obligation else "H"
            assert not self.obligation or min(p.reserve)>=1
        elif t==3:
            cmd="H"
        elif t==4:
            assert self.mode in MODES and not self.obligation
            assert p.reserve==(11,3) and p.pose_q==(0,0,64) and p.velocity_q==(0,0,0)
            info=bulk_projection(self.trial)
            if self.mode=="retain":
                assert self.trial in (0,1)
                cmd="BULK" if F(info["expected_X"])>2 else local(p)
            elif self.mode=="reset":
                assert self.trial is None
                cmd=local(p)
            else:
                cmd="BULK"
            info["rule"]="candidate" if self.mode=="retain" else "current_only" if self.mode=="reset" else "fixed_bulk"
        else:
            cmd=local(p)
        if cmd in ("UNIT","REPAY","BULK","SERVE"):
            status="UNKNOWN_IF_RECIPROCATED"
        elif cmd=="C2":
            status="DEPOT_IF_STOCK_AND_REST_PERSIST"
        else:
            status="NO_OWN_TRANSFER"
        intent=(cmd,cap)
        forecast=dict(status=status,**info)
        self.pending=intent
        return intent,forecast

    def consume(self,p):
        old=self.current
        check(p)
        assert self.pending is not None and p.id==self.id and p.tick==old.tick+1
        cmd,_=self.pending
        assert p.previous==cmd
        if p.alive:
            fee=int(cmd=="BULK")
            dx=int(p.pose_q!=old.pose_q)
            assert p.reserve==(old.reserve[0]-p.gave[0]+p.got[0]-1-fee-dx,
                               old.reserve[1]-p.gave[1]+p.got[1]-1)
        if p.tick==1:
            self.obligation=p.outcome=="MATCH"
            if self.id=="A":
                self.trial=int(self.obligation)
        elif p.tick==2:
            assert not self.obligation or p.outcome=="MATCH"
            self.obligation=False
        self.current=p
        self.pending=None
