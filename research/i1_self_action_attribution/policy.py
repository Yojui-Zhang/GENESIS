"""SAA01 source-qualified own displacement; no evaluator or other actor imports."""
from typing import NamedTuple

HORIZON=13
MODES=("retain","reset","far")
GOALS={"C":"deliver_then_acquire","P":"bounded_lane"}
HOME=(0,0,64)
LOCAL=(2,2,64)
FAR=(6,0,64)
REST=(0,0,0)
TARGET={"XP2":(2,0,0),"XN2":(-2,0,0),"XP1":(1,0,0),"YP1":(0,1,0)}


class Own(NamedTuple):
    id: str
    tick: int
    reserve: int
    cargo: int
    pose: tuple
    velocity: tuple
    ray: int
    previous: str
    transfer: str
    amount: int


def check(p):
    assert type(p) is Own and p.id in GOALS and type(p.tick) is int and 0<=p.tick<=HORIZON
    assert all(type(v) is int and v>=0 for v in (p.reserve,p.cargo,p.amount)) and p.reserve>0
    assert p.pose[2]==64 and len(p.pose)==len(p.velocity)==3 and p.velocity[2]==0
    assert all(type(v) is int for v in (*p.pose,*p.velocity))
    assert type(p.ray) is int and p.ray>=8
    assert p.previous in ("INIT","H","PICK","DELIVER","LOCAL","FAR",*TARGET)
    assert p.transfer in ("NONE","PICK","DELIVER","LOCAL","FAR","DENIED")
    assert (p.previous=="INIT")== (p.tick==0)
    if p.transfer in ("NONE","DENIED"):
        assert p.amount==0


def displacement(old,p):
    return tuple(b-a for a,b in zip(old.pose,p.pose))


def support(old,p):
    """Only own ±2 command from rest, clearance at both actual endpoints."""
    dx=displacement(old,p)
    if (p.previous in ("XP2","XN2") and old.velocity==REST
            and min(old.ray,p.ray)>8 and dx[1:]==(0,0)
            and abs(dx[0]) in (2,4) and p.velocity==(dx[0]*32,0,0)
            and (dx[0]>0)==(p.previous=="XP2")):
        return dict(value=abs(dx[0]),source_tick=old.tick,return_tick=p.tick,
                    action=p.previous,source_pose=old.pose,return_pose=p.pose,
                    source_velocity=old.velocity,return_velocity=p.velocity,
                    source_ray=old.ray,return_ray=p.ray)
    return None


def plan_projection(route,value,e,rem):
    """Conditional nominal plan; no calibration or hidden fault certainty."""
    if route=="local":
        first=2
        moves=1
        grant=3
        assumed="either_admitted_capacity"
    else:
        assert route=="far" and value in (2,4)
        first=value
        moves=2 if value==2 else 1
        grant=4
        assumed="qualified_capacity_persists"
    return dict(route=route,assumed=assumed,first_displacement_q=first,
                moves=moves,motion_cost=2*moves,upkeep_cost=rem,grant=grant,
                terminal_reserve=e+grant-2*moves-rem,
                fault="UNKNOWN",calibrated=False)


class Actor:
    def __init__(self,p):
        check(p)
        assert p.tick==0
        self.id=p.id
        self.goal=GOALS[p.id]
        self.current=p
        self.qualified=None
        self.latest=None
        self.maximum=None
        self.route=None
        self.acquired=False
        self.mode=None
        self.pending=None
        self.first_forecast=None

    def private(self):
        assert self.pending is None
        return dict(id=self.id,goal=self.goal,current=self.current._asdict(),
                    qualified=self.qualified,latest=self.latest,maximum=self.maximum,
                    route=self.route,acquired=self.acquired,mode=self.mode,
                    first_forecast=self.first_forecast)

    def branch(self,mode):
        assert self.id=="C" and self.current.tick==8 and self.pending is None and mode in MODES
        assert self.mode is None and self.route is None and not self.acquired
        assert self.current.cargo==0
        if mode=="reset":
            self.qualified=self.latest=self.maximum=None
        self.mode=mode

    def propose(self):
        p=self.current
        assert p.tick<HORIZON and self.pending is None
        t=p.tick+1
        f={"status":"NO_TRANSFER"}
        if self.id=="P":
            cmd="XP2" if t in (6,7) else "H"
            if cmd!="H":
                f={"status":"UNKNOWN_CONTACT_EFFECT"}
        elif t<=8:
            cmd={1:"XP2",2:"H",3:"PICK",4:"XN2",5:"H",6:"DELIVER",7:"H",8:"H"}[t]
            f={"status":"UNKNOWN_CAPACITY_OR_FEASIBILITY"} if cmd!="H" else f
        elif t==9:
            assert self.route is None and self.mode in MODES and p.pose==(2,0,64) and p.velocity==REST
            value=self.qualified["value"] if self.qualified else None
            if self.mode=="retain":
                assert value in (2,4)
                self.route="far" if value==4 else "local"
            elif self.mode=="reset":
                assert value is None and self.latest is None and self.maximum is None
                self.route="local"
            else:
                assert value in (2,4)
                self.route="far"
            # Fixed far retains the actual evidence for a conditional
            # forecast, but chooses the route independently of it.
            projection=plan_projection(self.route,value,p.reserve,HORIZON-p.tick)
            cmd="XP2" if self.route=="far" else "YP1"
            f=dict(status="CONDITIONAL",projection=projection,qualified=self.qualified,
                   latest_any=self.latest,max_any=self.maximum,rule=self.mode,
                   current_local_expected=10,current_far_expected=10,
                   stable_equal_prior=True,current_tie_choice="local",
                   nominal_exact_far=11 if value==4 else 9 if value==2 else 10,
                   nominal_exact_choice="far" if value==4 else "local",
                   latest_choice="far" if self.latest==4 else "local",
                   max_history_choice="far" if self.maximum==4 else "local",
                   robust_full_family_far="10" if value==4 else "9" if value==2 else "29/3",
                   robust_full_family_local=10,robust_choice="local",
                   full_family_high_condition="equal_H_F_if_qualified4")
            self.first_forecast=projection
        else:
            assert self.route is not None
            dest=FAR if self.route=="far" else LOCAL
            if self.acquired:
                cmd="H"
            elif p.pose==dest and p.velocity==REST:
                cmd=self.route.upper()
                f={"status":"GRANT_IF_LOCAL_STOCK_PERSISTS"}
            elif p.pose==dest:
                cmd="H"
                f={"status":"BRAKE"}
            elif self.route=="far" and p.pose==(4,0,64) and p.velocity==(64,0,0):
                # Actual first-step own receipt, not a hidden edited-capacity bit.
                cmd="XP1"
                f=dict(status="CONDITIONAL_CONTINUE_FROM_OWN_RECEIPT",
                       remaining_x_q=2,first_projection=self.first_forecast)
            else:
                cmd="H"
        self.pending=(cmd,f)
        return cmd,f

    def consume(self,p):
        old=self.current
        check(p)
        assert self.pending is not None and p.id==self.id and p.tick==old.tick+1
        cmd,f=self.pending
        assert p.previous==cmd
        dx=displacement(old,p)
        fee=2*int(cmd in TARGET and any(dx))
        gained=p.amount if p.transfer in ("DELIVER","LOCAL","FAR") else 0
        assert p.reserve==old.reserve-fee-1+gained
        assert p.cargo==old.cargo+(p.amount if p.transfer=="PICK" else -p.amount if p.transfer=="DELIVER" else 0)
        if self.id=="C":
            if any(dx):
                d=sum(abs(v) for v in dx)
                self.latest=d
                self.maximum=max(d,self.maximum or 0)
            q=support(old,p)
            if q is not None:
                self.qualified=q
            if p.transfer in ("LOCAL","FAR"):
                assert self.route==p.transfer.lower() and not self.acquired
                self.acquired=True
        self.current=p
        self.pending=None
