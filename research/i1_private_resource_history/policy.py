"""Private own-receipt actor. No evaluator/source imports, labels or random seed."""
from fractions import Fraction as F
from typing import NamedTuple


class Own(NamedTuple):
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
    tick: int
    axis: str
    stock: int
    reserve: int
    alive: bool


def check(p):
    assert type(p) is Own
    assert 0 <= p.tick <= 10 and p.remaining == 10-p.tick
    assert type(p.reserve) is int and 0 <= p.reserve <= 13
    assert type(p.alive) is bool and p.alive == (p.reserve > 0)
    assert p.pose_q in ((0,0,64),(4,0,64),(0,4,64))
    assert p.velocity_q in ((0,0,0),(128,0,0),(0,128,0))
    axis = "X" if p.pose_q[0] == 4 else "Y" if p.pose_q[1] == 4 else None
    assert p.local_axis == axis
    assert p.local_stock is None if axis is None else (type(p.local_stock) is int and 0 <= p.local_stock <= 4)
    assert p.previous in ("INIT","H","MX","MY","C")


def bit(q):
    assert type(q) is QueryReceipt and q.axis == "X" and q.stock in (0,4) and q.alive
    return "X" if q.stock == 4 else "Y"


def fmt(v):
    return str(v)


def full_analytic(history):
    """Same-information analytical comparison; never observes evaluator family member."""
    assert len(history) == 4
    k = sum(bit(q) == "X" for q in history)
    odds = F(3)**(2*k-4)
    p = F(1,4) + F(1,2)*odds/(1+odds)
    return p, "X" if p >= F(1,2) else "Y"


class Prefix:
    def __init__(self, mount):
        check(mount)
        assert mount.tick == 0 and mount.pose_q == (0,0,64) and mount.previous == "INIT"
        assert mount.reserve == 13 and mount.alive and mount.local_stock is None
        self.last = mount
        self.history = ()
        self.after_query = None

    def selected_query(self):
        assert self.last.tick < 4 and self.after_query is None
        return "X"  # forced common acquisition schedule, not autonomous query selection

    def query_receipt(self, q):
        assert self.after_query is None and self.last.tick < 4 and len(self.history) == self.last.tick
        assert q.tick == self.last.tick+1 and q.reserve == self.last.reserve-1 and q.alive
        bit(q)
        self.history += (q,)
        self.after_query = q

    def hold(self):
        assert self.after_query is not None
        return "H"

    def consume(self, p):
        check(p)
        assert self.after_query is not None and p.tick == self.after_query.tick
        assert p.pose_q == self.last.pose_q and p.velocity_q == (0,0,0) and p.previous == "H"
        assert p.reserve == self.after_query.reserve-1 and p.alive and p.local_axis is None
        self.last = p
        self.after_query = None

    def fork(self, mode):
        assert self.last.tick == 4 and self.last.reserve == 5 and len(self.history) == 4
        # Only the accessible history is ablated; paid receipts and current state remain immutable.
        hist = self.history if mode == "retain" else self.history[-1:] if mode == "last" else ()
        assert mode in ("retain","last","reset")
        return Deployment(mode, self.last, hist)


class Deployment:
    def __init__(self, mode, mount, history):
        check(mount)
        assert (mount.tick,mount.reserve,mount.pose_q,mount.velocity_q,mount.previous,mount.local_stock) == (
            4,5,(0,0,64),(0,0,0),"H",None)
        assert len(history) == {"retain":4,"last":1,"reset":0}[mode]
        self.mode, self.last, self.history = mode, mount, tuple(history)
        self.target = None
        self.px = None
        self.pending = None
        self.terminal = False

    def forecast(self):
        assert self.target is None and self.last.tick == 4 and self.pending is None
        k = sum(bit(q) == "X" for q in self.history)
        self.px = F(1+k,2+len(self.history))
        self.target = "X" if self.px >= F(1,2) else "Y"
        return self.px, self.target

    def propose(self):
        assert self.last.alive and not self.terminal and self.pending is None and self.target is not None
        p = self.last
        if p.tick == 4:
            assert p.local_axis is None
            cmd = "M"+self.target
            fc = {"status":"UNKNOWN","survival":fmt(self.px if self.target=="X" else 1-self.px)}
        else:
            assert p.local_axis == self.target and p.local_stock is not None
            # Admitted one-trip, no second remote query or target switching.
            # With known local stock, E>=2 is needed before the next debit+grant;
            # defer until necessary. Actual returned stock, not hidden seed, drives this.
            if p.velocity_q == (0,0,0) and p.reserve == 2 and p.reserve <= p.remaining and p.local_stock > 0:
                cmd = "C"
            else:
                cmd = "H"
            # Physical arrival has supplied actual stock. For the admitted trajectories
            # feasibility is a direct necessary/sufficient bound.
            enough = p.reserve > p.remaining or (
                p.reserve >= (3 if p.velocity_q != (0,0,0) else 2)
                and p.local_stock >= p.remaining+1-p.reserve
            )
            # At moving arrival E3, one mandatory brake consumes one; first grant can then follow.
            fc = {"status":"FEASIBLE_IN_ADMITTED_FAMILY" if enough else "NO_FEASIBLE_SURVIVAL",
                  "survival":"1" if enough else "0"}
        self.pending = cmd
        return cmd, fc

    def consume(self, p):
        check(p)
        assert self.pending is not None and p.tick == self.last.tick+1 and p.previous == self.pending
        assert p.local_axis == self.target
        self.pending = None
        self.last = p
        if not p.alive or p.tick == 10:
            self.terminal = True
