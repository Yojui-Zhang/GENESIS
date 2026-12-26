"""RLC01 bounded private-data actors, no evaluator/other actor imports."""
from typing import NamedTuple

HORIZON=8
GOALS={"A":"survive_then_pair_once","B":"survive_then_pair_once",
       "D":"survive","C":"survive"}
REST=(0,0,0)


class Own(NamedTuple):
    id: str
    tick: int
    reserve: int
    alive: bool
    pose: tuple
    velocity: tuple
    local_stock: int | None
    ray: int | None
    previous: str
    outcome: str
    amount: int


def check(p):
    assert type(p) is Own and p.id in GOALS and type(p.tick) is int and 0<=p.tick<=HORIZON
    assert type(p.reserve) is int and p.reserve>=0 and p.alive==(p.reserve>0)
    assert p.pose[2]==64 and p.velocity==REST
    assert all(type(v) is int for v in p.pose)
    if p.id in ("A","B"):
        assert type(p.local_stock) is int and 0<=p.local_stock<=2
        assert type(p.ray) is int and p.ray>=8
    else:
        assert p.local_stock is p.ray is None
    assert p.previous in ("INIT","H","COLLECT","BIRTH")
    assert p.outcome in ("NONE","COLLECT_GRANTED","NO_STOCK","NOT_ELIGIBLE",
                         "UNMATCHED","CREATED","EXPIRED")
    assert p.amount==({"COLLECT_GRANTED":1,"CREATED":3}.get(p.outcome,0))
    assert p.alive or p.outcome=="EXPIRED"


class Individual:
    def __init__(self,identity):
        assert identity in GOALS
        self.id=identity
        self.goal=GOALS[identity]
        self.history=[]
        self.pending=None
        self.created=False
        self.last_offer_stock=None

    @property
    def current(self):
        return self.history[-1]

    def mount(self,p):
        check(p)
        assert not self.history and self.pending is None and p.id==self.id and p.alive
        assert p.previous=="INIT" and p.outcome=="NONE" and p.amount==0
        assert p.tick==0 if self.id!="C" else 1<=p.tick<HORIZON
        self.history.append(p)

    def private(self):
        return dict(id=self.id,goal=self.goal,history=[p._asdict() for p in self.history],
                    pending=self.pending,created=self.created,last_offer_stock=self.last_offer_stock)

    def propose(self):
        p=self.current
        assert self.pending is None and p.alive and p.tick<HORIZON
        remaining=HORIZON-p.tick
        if self.id in ("A","B"):
            enough=p.reserve>=remaining+3+1
            near=(p.velocity==REST and 0<=p.ray-8<=8)
            changed=self.last_offer_stock is None or p.local_stock!=self.last_offer_stock
            if not self.created and enough and near and changed:
                cmd="BIRTH"
                status="UNKNOWN_IF_MUTUAL_CONSENT"
            elif not self.created and not enough and p.local_stock>0:
                cmd="COLLECT"
                status="UNKNOWN_IF_STOCK_ALLOCATED"
            else:
                cmd="H"
                status="NO_OWN_REQUEST"
            forecast=dict(status=status,own_affordable=enough,remaining=remaining,
                          own_after_upkeep=p.reserve-1,required=remaining+4,
                          near_peer=near,own_pool=p.local_stock,
                          last_offer_stock=self.last_offer_stock,changed_since_offer=changed)
        else:
            cmd="H"
            forecast=dict(status="NO_OWN_REQUEST",remaining=remaining,
                          own_after_upkeep=p.reserve-1)
        self.pending=cmd
        return cmd,forecast

    def consume(self,p):
        old=self.current
        check(p)
        assert self.pending is not None and p.id==self.id and p.tick==old.tick+1
        cmd=self.pending
        assert p.previous==cmd
        changed=(p.amount if p.outcome=="COLLECT_GRANTED" else -p.amount if p.outcome=="CREATED" else 0)
        assert p.reserve==old.reserve-1+changed
        if cmd=="BIRTH":
            assert p.outcome in ("CREATED","UNMATCHED")
            self.last_offer_stock=old.local_stock
            if p.outcome=="CREATED":
                assert not self.created
                self.created=True
        self.history.append(p)
        self.pending=None
