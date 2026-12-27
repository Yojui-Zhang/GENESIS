"""E21 bounded private E14 owner, with audit custody entirely outside this instance."""
from typing import NamedTuple


class Choice(NamedTuple):
    source: object
    command: str
    menu: tuple
    basis: str
    consulted: object | None  # exact delivered Report only if read for this choice


QUANTITY = {"H": 0, "MOVE+": 0, "REPORT": 0, "REQUEST1": 1, "REQUEST2": 2}
REST = (0, 0, 0)


class Owner:
    # Logical data-slot bound for the exact four-cut contract, not a Python
    # process isolation or heap/RSS guarantee. Types and the two validators are
    # trusted definitions; they must not capture an evaluator or transcript.
    __slots__ = (
        "id", "Own", "Proposal", "Report", "validate", "legal",
        "current", "selected", "pending", "report",
        "calls", "binds", "receives", "closed",
    )

    def __init__(self, principal, Own, Proposal, Report, validate, legal):
        assert principal in ("A", "B")
        self.id, self.Own, self.Proposal, self.Report = principal, Own, Proposal, Report
        self.validate, self.legal = validate, legal
        self.current = self.selected = self.pending = self.report = None
        self.calls = self.binds = self.receives = 0
        self.closed = False

    def check(self, p):
        assert type(p) is self.Own and self.validate(p) is p and p.id == self.id

    def mount(self, p):
        self.check(p)
        assert self.current is self.selected is self.pending is self.report is None
        assert not self.closed and self.calls == self.binds == self.receives == 0
        assert p.alive and p.previous == "INIT" and p.tick == 0
        self.current = p

    def receive_report(self, packet):
        # Independent delivery, not an ordinary ACK or sensor read. Retain
        # exactly the authorized report, including an explicitly measured zero.
        assert self.id == "A" and type(packet) is self.Report
        assert packet._fields == ("sender", "recipient", "region", "value", "source_tick", "delivery_tick")
        assert (packet.sender, packet.recipient, packet.region) == ("B", self.id, "R")
        assert type(packet.value) is int and packet.value in (0, 2)
        assert type(packet.source_tick) is type(packet.delivery_tick) is int
        assert self.current is not None and packet.source_tick == 0 and packet.delivery_tick == self.current.tick == 1
        assert self.calls == self.binds == self.receives == 1
        assert self.current.local_stock[1] is None
        assert self.selected is self.pending is self.report is None and not self.closed
        self.report = packet

    def select(self, p):
        self.check(p)
        assert not self.closed and p is self.current
        assert self.selected is self.pending is None and self.calls == self.binds == self.receives == p.tick
        assert p.tick < 4
        menu = self.legal(p)
        cmd, basis, used = "H", "direct_stock", None
        # E14 decision rule unchanged. Historical claim is consulted only at
        # t1, and does not supply direct R.
        if self.id == "A" and p.tick == 1 and self.report is not None and p.local_stock[1] is None:
            used = self.report
            assert used.delivery_tick == p.tick
            basis = "report_then_local"
            if used.value > 0 and "MOVE+" in menu:
                cmd, basis = "MOVE+", "report_move"
        if self.id == "B" and p.tick == 0 and "REPORT" in menu:
            cmd, basis = "REPORT", "own_R_to_report"
        elif cmd == "H":
            if p.velocity != REST:
                basis = "moving"
            elif "REQUEST1" in menu:
                target = 5 if self.id == "A" else 1 + (4 - p.tick) - 1
                amount = min(2, max(0, target - (p.reserve - 1)))
                if amount:
                    cmd = f"REQUEST{amount}"
        assert cmd in menu
        self.selected = Choice(p, cmd, menu, basis, used)
        self.calls += 1
        return cmd

    def bind(self, proposal):
        assert type(proposal) is self.Proposal and not self.closed and self.pending is None
        choice = self.selected
        assert type(choice) is Choice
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
        assert self.pending is not None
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

        # All custody and physical-result checks precede mutation. Once the
        # t1 proposal is acknowledged at t2, there is no need to retain either
        # its source record or the consulted Report. The independent evaluator
        # keeps any audit evidence. In particular, no old Choice alias remains.
        assert self.report is None or (self.id == "A" and fresh.tick == 2)
        self.current, self.pending, self.report = fresh, None, None
        self.receives += 1
        self.closed = fresh.tick == 4
