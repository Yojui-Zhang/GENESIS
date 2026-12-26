"""WRM01 private typed actor: no project, evaluator, root label or future imports."""
from fractions import Fraction as F
from typing import NamedTuple

IDENTITY = "A"
GOAL = "survive"


class Own(NamedTuple):
    id: str
    tick: int
    reserve: int
    alive: bool
    pose_q: tuple
    velocity_q: tuple
    previous: str
    local_axis: str | None
    local_stock: int | None
    remaining: int


class QueryReceipt(NamedTuple):
    id: str
    tick: int
    axis: str
    stock: int
    reserve: int
    alive: bool


def check(p):
    assert type(p) is Own and p.id == IDENTITY
    assert type(p.tick) is int and 0 <= p.tick <= 7 and p.remaining == 7-p.tick
    assert type(p.reserve) is int and 0 <= p.reserve <= 7
    assert type(p.alive) is bool and p.alive == (p.reserve > 0)
    assert p.pose_q in ((0,0,64),(4,0,64),(0,4,64))
    assert p.velocity_q in ((0,0,0),(128,0,0),(0,128,0))
    axis = "X" if p.pose_q[0] == 4 else "Y" if p.pose_q[1] == 4 else None
    assert p.local_axis == axis
    assert p.local_stock is None if axis is None else (type(p.local_stock) is int and 0 <= p.local_stock <= 4)
    assert p.previous in ("INIT","H","MX","MY","C")


def check_query(q):
    assert type(q) is QueryReceipt and q.id == IDENTITY and q.tick == 1
    assert q.axis == "X" and type(q.stock) is int and q.stock in (0,4)
    assert q.reserve == 6 and q.alive is True


class Prefix:
    def __init__(self, mount):
        check(mount)
        assert mount.tick == 0 and mount.reserve == 7
        assert mount.previous == "INIT" and mount.pose_q == (0,0,64)
        self.last = mount
        self.recent = None
        self.id = mount.id
        self.goal = GOAL

    def selected_query(self):
        assert self.last.tick == 0 and self.recent is None
        return "X"

    def consume_query(self, q):
        check_query(q)
        assert q.id == self.id and self.recent is None and self.last.tick == 0
        assert q.reserve == self.last.reserve-1
        self.recent = q

    def hold(self):
        assert self.recent is not None and self.last.tick == 0
        return "H"

    def consume(self, p):
        check(p)
        assert self.recent is not None and self.last.tick == 0 and p.id == self.id
        assert p.tick == self.recent.tick and p.reserve == self.recent.reserve-1
        assert p.pose_q == self.last.pose_q and p.velocity_q == (0,0,0)
        assert p.previous == "H" and p.local_axis is None
        self.last = p

    def private(self):
        assert self.last.tick == 1 and self.recent is not None
        return {"id":self.id,"goal":self.goal,"current":self.last._asdict(),
                "recent":self.recent._asdict()}


def analytic(receipt):
    """Exact known-family recency decision under same lawful input."""
    if receipt is None:
        return F(1,2), "X"
    check_query(receipt)
    return (F(2,3),"X") if receipt.stock == 4 else (F(1,3),"Y")


class Actor:
    def __init__(self, identity, goal, current, receipt):
        check(current)
        assert identity == current.id == IDENTITY and goal == GOAL
        assert (current.tick,current.reserve,current.pose_q,current.velocity_q,
                current.previous,current.local_axis,current.local_stock) == (
                    1,5,(0,0,64),(0,0,0),"H",None,None)
        if receipt is not None:
            check_query(receipt)
            assert receipt.id == identity and receipt.tick == current.tick
        self.id = identity
        self.goal = goal
        self.last = current
        self.recent = receipt
        self.target = None
        self.px = None
        self.pending = None
        self.terminal = False

    def forecast(self):
        assert self.target is None and self.last.tick == 1 and self.pending is None
        n = int(self.recent is not None)
        k = int(n == 1 and self.recent.stock == 4)
        self.px = F(1+k,2+n)
        self.target = "X" if self.px >= F(1,2) else "Y"
        return self.px, self.target

    def propose(self):
        assert self.last.alive and not self.terminal and self.pending is None and self.target is not None
        p = self.last
        if p.tick == 1:
            assert p.local_axis is None
            cmd = "M"+self.target
            fc = {"status":"UNKNOWN","survival":str(self.px if self.target=="X" else 1-self.px)}
        else:
            assert p.local_axis == self.target and p.local_stock is not None
            if p.velocity_q == (0,0,0) and p.reserve == 2 and p.reserve <= p.remaining and p.local_stock > 0:
                cmd = "C"
            else:
                cmd = "H"
            enough = p.reserve > p.remaining or (
                p.reserve >= (3 if p.velocity_q != (0,0,0) else 2)
                and p.local_stock >= p.remaining+1-p.reserve
            )
            fc = {"status":"FEASIBLE_IN_ADMITTED_FAMILY" if enough else "NO_FEASIBLE_SURVIVAL",
                  "survival":"1" if enough else "0"}
        self.pending = cmd
        return cmd, fc

    def consume(self, p):
        check(p)
        assert self.pending is not None and p.id == self.id and p.tick == self.last.tick+1
        assert p.previous == self.pending and p.local_axis == self.target
        self.pending = None
        self.last = p
        if not p.alive or p.tick == 7:
            self.terminal = True
