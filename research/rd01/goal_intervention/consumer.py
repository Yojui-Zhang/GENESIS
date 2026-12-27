"""E16 local historical value restore and future-target intervention, not a replay."""
from typing import NamedTuple


class Choice(NamedTuple):
    source: object
    command: str
    menu: tuple
    basis: str
    target: int


QUANTITY = {"H": 0, "MOVE+": 0, "REPORT": 0, "REQUEST1": 1, "REQUEST2": 2}
REST = (0, 0, 0)


def local_rule(p, menu, target):
    """Frozen E15 current-only rule, with local terminal target as the sole parameter."""
    remaining = 4 - p.tick
    amount = min(2, max(0, target + remaining - p.reserve))
    stock_here = any(x is not None and x > 0 for x in p.local_stock)
    cmd, basis = "H", "hold"
    if amount and stock_here and "REQUEST1" in menu:
        cmd, basis = f"REQUEST{amount}", "local_budget"
    elif amount and p.id == "A" and not stock_here and remaining >= 3 and "MOVE+" in menu:
        cmd, basis = "MOVE+", "local_deficit"
    elif not amount and p.id == "B" and "REPORT" in menu:
        cmd, basis = "REPORT", "spare_slot"
    elif p.velocity != REST:
        basis = "brake"
    assert cmd in menu
    return cmd, basis


class Owner:
    def __init__(self, principal, Own, Proposal, Restore, validate, legal):
        assert principal in ("A", "B")
        self.id, self.Own, self.Proposal, self.Restore = principal, Own, Proposal, Restore
        self.validate, self.legal = validate, legal
        self.initial = self.current = self.selected = self.pending = None
        self.history = ()
        self.reports = ()  # actual verified prefix has no delivered report; no new hook
        self.calls = self.binds = self.receives = 0
        self.closed = False
        self.restored = None
        self.target = 3
        self.target_change = None

    def check(self, p):
        assert type(p) is self.Own and self.validate(p) is p and p.id == self.id

    def restore(self, record):
        """Construct a NEW graph from only this owner's restored values, without fake callbacks."""
        assert type(record) is self.Restore
        assert self.initial is self.current is self.selected is self.pending is self.restored is None
        assert self.target == 3 and self.target_change is None
        assert not self.closed and not self.history and not self.reports
        assert self.calls == self.binds == self.receives == 0
        initial, menu, proposal, fresh = record
        self.check(initial)
        self.check(fresh)
        assert initial.tick == 0 and initial.previous == "INIT" and initial.alive
        assert fresh is not initial and fresh.tick == 1 and fresh.alive
        assert type(menu) is tuple and menu == self.legal(initial)
        assert type(proposal) is self.Proposal and proposal.source is initial
        assert (proposal.id, proposal.tick, proposal.requested) == (self.id, initial.tick, QUANTITY[proposal.command])
        assert proposal.command in menu and fresh.previous == proposal.command and fresh.requested == proposal.requested
        assert fresh.reserve == initial.reserve - 1 + fresh.granted
        if proposal.command == "REPORT":
            assert type(proposal.report_value) is int and proposal.report_value == initial.local_stock[1]
        else:
            assert proposal.report_value is None
        # Only derive the unlogged deterministic Choice.basis from frozen old code.
        # The history's command is the actual accepted command, not a new selection.
        derived_command, derived_basis = local_rule(initial, menu, self.target)
        assert derived_command == proposal.command
        historical = Choice(initial, proposal.command, menu, derived_basis, self.target)
        self.initial, self.current, self.restored = initial, fresh, record
        self.history = ((historical, proposal, fresh),)
        # Restore historical counters, not invocation of any new mount/select/bind/receive.
        self.calls = self.binds = self.receives = 1

    def set_future_target(self, new):
        """One external local goal assignment; never replace an earlier recorded target."""
        assert self.id == "B" and self.restored is not None and self.target == 3 and new == 5
        assert type(new) is int and self.target_change is None
        assert self.current is self.restored.fresh and self.current.tick == 1
        assert self.selected is self.pending is None and not self.closed
        assert self.calls == self.binds == self.receives == len(self.history) == 1
        assert self.history[0][0].target == self.target == 3
        self.target_change = (self.current.tick, self.target, new)
        self.target = new

    def select(self, p):
        self.check(p)
        assert not self.closed and self.restored is not None and p is self.current
        assert self.selected is self.pending is None and self.calls == self.binds == self.receives == p.tick
        assert p.tick >= 1
        menu = self.legal(p)
        cmd, basis = local_rule(p, menu, self.target)
        self.selected = Choice(p, cmd, menu, basis, self.target)
        self.calls += 1
        return cmd

    def bind(self, proposal):
        assert type(proposal) is self.Proposal and not self.closed and self.pending is None
        choice = self.selected
        s, cmd = choice.source, choice.command
        assert proposal.source is s is self.current
        assert (proposal.id, proposal.tick, proposal.command, proposal.requested) == (self.id, s.tick, cmd, QUANTITY[cmd])
        assert cmd in ("H", "REQUEST1", "REQUEST2") and proposal.report_value is None
        assert choice.target == self.target
        assert self.calls == self.binds + 1 and self.binds == self.receives
        self.selected, self.pending = None, (choice, proposal)
        self.binds += 1

    def receive(self, fresh):
        self.check(fresh)
        assert not self.closed and self.selected is None and self.calls == self.binds == self.receives + 1
        choice, proposal = self.pending
        s, cmd = proposal.source, proposal.command
        assert s is self.current is choice.source and fresh is not s and fresh.tick == s.tick + 1
        assert fresh.previous == cmd and fresh.requested == proposal.requested
        assert fresh.reserve == s.reserve - 1 + fresh.granted
        if proposal.requested:
            assert 0 <= fresh.granted <= proposal.requested
            state = "FULL" if fresh.granted == proposal.requested else "PARTIAL" if fresh.granted else "NO_STOCK"
            assert fresh.outcome == state and fresh.pose == s.pose and fresh.velocity == s.velocity == REST
        else:
            assert cmd == "H" and fresh.granted == 0
            assert fresh.outcome == ("HELD" if s.velocity == REST else "BRAKED")
            assert fresh.pose == s.pose and fresh.velocity == REST
        self.history += ((choice, proposal, fresh),)
        self.current, self.pending = fresh, None
        self.receives += 1
        self.closed = fresh.tick == 4
