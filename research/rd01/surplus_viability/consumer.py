"""E09 current-only decision and single-owner committed-receipt lifecycle. No world import."""
from typing import NamedTuple

REST = (0, 0, 0)


class Own(NamedTuple):
    id: str
    tick: int
    reserve: int
    alive: bool
    pose: tuple
    velocity: tuple
    local_stock: tuple
    previous: str
    outcome: str
    amount: int


class Proposal(NamedTuple):
    id: str
    tick: int
    command: str
    source: Own


def validate(p):
    assert type(p) is Own and p.id == "B" and type(p.tick) is int and p.tick >= 0
    assert type(p.alive) is bool and type(p.reserve) is int and p.reserve >= 0 and p.alive == (p.reserve > 0)
    assert all(type(v) is tuple and len(v) == 3 and all(type(n) is int for n in v)
               for v in (p.pose, p.velocity))
    assert p.pose[1:] == (0, 64) and p.pose[0] in (0, 2) and p.velocity[1:] == (0, 0)
    assert p.velocity[0] in ((0, -64) if p.pose[0] == 0 else (0, 64))
    assert type(p.local_stock) is tuple and len(p.local_stock) == 2
    assert all(n is None or type(n) is int and n >= 0 for n in p.local_stock)
    assert sum(n is not None for n in p.local_stock) <= 1
    if not p.alive or p.velocity != REST:
        assert p.local_stock == (None, None)
    else:
        here = 0 if p.pose[0] == 0 else 1
        assert p.local_stock[here] is not None and p.local_stock[1-here] is None
    assert type(p.amount) is int and 0 <= p.amount <= 2
    if p.tick == 0:
        assert p.alive and (p.previous, p.outcome, p.amount) == ("INIT", "NONE", 0)
    elif not p.alive:
        assert p.previous in ("H", "COLLECT", "MOVE+", "MOVE-") and (p.outcome, p.amount) == ("EXPIRED", 0)
    elif p.previous == "COLLECT":
        assert p.outcome in ("COLLECT_GRANTED", "NO_STOCK") and (p.amount > 0) == (p.outcome == "COLLECT_GRANTED")
    else:
        assert p.amount == 0 and ((p.previous == "H" and p.outcome in ("BRAKED", "HELD")) or
               (p.previous in ("MOVE+", "MOVE-") and p.outcome == "MOVED"))
    return p


def allowed(p):
    validate(p)
    if not p.alive:
        return ()
    options = ["H"]
    if p.velocity == REST:
        if any(n is not None for n in p.local_stock):
            options.append("COLLECT")  # zero is a measurement, not an unavailable action
        if p.reserve >= 2:
            options.append("MOVE+" if p.pose[0] == 0 else "MOVE-")
    return tuple(options)


def decide(p):
    if p.velocity != REST:
        return "H", "BRAKE"
    if p.reserve > 1 and any(n is not None and n > 0 for n in p.local_stock):
        return "COLLECT", "MEASURED_AVAILABLE"
    if p.pose[0] == 0 and p.local_stock == (0, None) and p.reserve >= 4:
        return "MOVE+", "EXPLORE_UNKNOWN_WITH_RUNWAY"
    return "H", "NO_FUNDED_USEFUL_ACTION"


class Owner:
    """Callbacks see this owner's actual packet/proposal only. No horizon, world or census."""
    def __init__(self, initial):
        self.current = validate(initial)
        assert initial.tick == 0
        self.selected = self.pending = None
        self.calls = self.binds = self.receives = 0
        self.closed = False

    def propose(self, p):
        assert validate(p) is self.current and p.alive and not self.closed
        assert self.selected is self.pending is None and self.calls == self.binds == self.receives == p.tick
        cmd, why = decide(p)
        assert cmd in allowed(p)
        self.calls += 1
        self.selected = (p, cmd, why)
        return cmd

    def bind(self, accepted):
        src, cmd, _ = self.selected
        assert type(accepted) is Proposal and accepted.source is src is self.current
        assert (accepted.id, accepted.tick, accepted.command) == (src.id, src.tick, cmd)
        assert not self.closed and self.pending is None and self.calls == self.binds+1 == self.receives+1
        self.pending, self.selected = accepted, None
        self.binds += 1

    def receive(self, f):
        p = self.pending
        assert type(p) is Proposal and p.source is self.current and self.selected is None and not self.closed
        assert validate(f).id == p.id and f.previous == p.command and f.tick == p.tick+1
        assert self.calls == self.binds == self.receives+1 and f.reserve == p.source.reserve-1+f.amount
        s, cmd = p.source, p.command
        assert cmd in allowed(s) and f.pose[1:] == s.pose[1:]
        if cmd in ("MOVE+", "MOVE-"):
            sign = 1 if cmd == "MOVE+" else -1
            assert s.velocity == REST and f.pose[0]-s.pose[0] == 2*sign and f.velocity == (64*sign,0,0)
            assert f.local_stock == (None,None) and (f.outcome,f.amount) == ("MOVED",0)
        else:
            assert f.pose == s.pose and f.velocity == REST
            if not f.alive:
                assert s.reserve == 1 and f.reserve == 0 and (f.outcome,f.amount) == ("EXPIRED",0)
                assert f.local_stock == (None,None)
            elif cmd == "H":
                assert (f.outcome,f.amount) == ("HELD" if s.velocity == REST else "BRAKED", 0)
                if s.velocity == REST:
                    assert f.local_stock == s.local_stock
            else:
                assert cmd == "COLLECT" and s.velocity == REST and s.reserve > 1
                i = 0 if s.pose[0] == 0 else 1
                stock = s.local_stock[i]
                assert stock is not None and f.amount == min(2,stock) and f.local_stock[i] == stock-f.amount
                assert f.outcome == ("COLLECT_GRANTED" if stock else "NO_STOCK")
        self.current, self.pending, self.closed = f, None, not f.alive
        self.receives += 1
