"""E15 private owners. Ordinary budgeted choices never read a peer or an absent report."""
from typing import NamedTuple


class Choice(NamedTuple):
    source: object
    command: str
    menu: tuple
    basis: str


QUANTITY = {"H": 0, "MOVE+": 0, "REPORT": 0, "REQUEST1": 1, "REQUEST2": 2}
REST = (0, 0, 0)


class Owner:
    def __init__(self, principal, Own, Proposal, Report, validate, legal):
        assert principal in ("A", "B")
        self.id, self.Own, self.Proposal, self.Report = principal, Own, Proposal, Report
        self.validate, self.legal = validate, legal
        self.initial = self.current = self.selected = self.pending = None
        self.history = ()  # (Choice from select, exact accepted Proposal, exact ordinary fresh Own)
        self.reports = ()  # exact delivered objects only; missing is not a zero claim
        self.calls = self.binds = self.receives = 0
        self.closed = False

    def check(self, p):
        assert type(p) is self.Own and self.validate(p) is p and p.id == self.id

    def mount(self, p):
        self.check(p)
        assert self.current is self.initial is self.selected is self.pending is None
        assert not self.closed and not self.history and not self.reports
        assert p.alive and p.previous == "INIT" and p.tick == 0
        self.initial = self.current = p

    def receive_report(self, packet):
        # Not an ordinary ACK or a sensor read. Only world may furnish the routed object.
        assert self.id == "A" and type(packet) is self.Report
        assert packet._fields == ("sender", "recipient", "region", "value", "source_tick", "delivery_tick")
        assert (packet.sender, packet.recipient, packet.region) == ("B", self.id, "R")
        assert type(packet.value) is int and packet.value in (0, 2)
        assert type(packet.source_tick) is type(packet.delivery_tick) is int
        assert packet.source_tick == 0 and packet.delivery_tick == self.current.tick == 1
        assert self.calls == self.binds == self.receives == len(self.history) == 1
        assert self.history[-1][2] is self.current
        assert self.selected is self.pending is None and not self.closed and not self.reports
        self.reports += (packet,)

    def select(self, p):
        self.check(p)
        assert not self.closed and self.initial is not None and p is self.current
        assert self.selected is self.pending is None and self.calls == self.binds == self.receives == p.tick
        menu = self.legal(p)
        # Public common terminal target and upkeep. No root, previous decisions,
        # evaluator labels, peer proposal or stored report enter this selector.
        remaining = 4 - p.tick
        amount = min(2, max(0, 3 + remaining - p.reserve))
        stock_here = any(x is not None and x > 0 for x in p.local_stock)
        cmd, basis = "H", "hold"
        if amount and stock_here and "REQUEST1" in menu:
            cmd, basis = f"REQUEST{amount}", "local_budget"
        elif amount and self.id == "A" and not stock_here and remaining >= 3 and "MOVE+" in menu:
            cmd, basis = "MOVE+", "local_deficit"
        elif not amount and self.id == "B" and "REPORT" in menu:
            cmd, basis = "REPORT", "spare_slot"
        elif p.velocity != REST:
            basis = "brake"
        assert cmd in menu
        self.selected = Choice(p, cmd, menu, basis)
        self.calls += 1
        return cmd

    def bind(self, proposal):
        assert type(proposal) is self.Proposal and not self.closed and self.pending is None
        choice = self.selected
        s, cmd = choice.source, choice.command
        assert proposal.source is s is self.current
        assert (proposal.id, proposal.tick, proposal.command, proposal.requested) == (self.id, s.tick, cmd, QUANTITY[cmd])
        if cmd == "REPORT":
            assert type(proposal.report_value) is int and proposal.report_value == s.local_stock[1]
        else:
            assert proposal.report_value is None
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
        elif cmd == "H":
            assert fresh.granted == 0 and fresh.outcome == ("HELD" if s.velocity == REST else "BRAKED")
            assert fresh.pose == s.pose and fresh.velocity == REST
        elif cmd == "MOVE+":
            assert fresh.granted == 0 and fresh.outcome == "MOVED" and fresh.velocity != REST
        else:
            assert cmd == "REPORT" and fresh.granted == 0 and fresh.outcome in ("REPORT_SENT", "REPORT_NO_DELIVERY")
        self.history += ((choice, proposal, fresh),)
        self.current, self.pending = fresh, None
        self.receives += 1
        self.closed = fresh.tick == 4
