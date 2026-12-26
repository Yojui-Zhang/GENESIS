"""A private mounted owner: only its own immutable source and its own pending receipt."""
QUANTITY = {"H": 0, "BIRTH": 0, "REQUEST1": 1, "REQUEST2": 2}


class Owner:
    def __init__(self, principal, Own, Proposal, validate, legal):
        assert principal in ("A", "B", "C")
        self.id, self.target = principal, 4 if principal == "C" else 6
        self.Own, self.Proposal, self.validate, self.legal = Own, Proposal, validate, legal
        self.initial = self.current = self.selected = self.pending = None
        self.history = ()
        self.calls = self.binds = self.receives = 0
        self.closed = False

    def check(self, p):
        assert type(p) is self.Own and self.validate(p) is p and p.id == self.id

    def mount(self, p):
        self.check(p)
        assert self.initial is self.current is self.selected is self.pending is None
        assert not self.closed and not self.history and self.calls == self.binds == self.receives == 0
        assert p.alive and p.previous == "INIT" and p.tick == (2 if self.id == "C" else 0)
        self.initial = self.current = p

    def select(self, p):
        self.check(p)
        assert not self.closed and p.alive and self.initial is not None and p is self.current
        assert self.pending is self.selected is None
        assert self.calls == self.binds == self.receives == p.tick - self.initial.tick
        menu = self.legal(p)
        cmd = "H"
        if p.tick == 1:
            if "BIRTH" in menu and p.reserve >= 6:
                cmd = "BIRTH"
        elif "REQUEST1" in menu:
            deficit = min(2, max(0, self.target - (p.reserve - 1)))
            if deficit:
                cmd = f"REQUEST{deficit}"
        assert cmd in menu
        self.selected = (p, cmd, menu)
        self.calls += 1
        return cmd

    def bind(self, proposal):
        assert type(proposal) is self.Proposal and not self.closed and self.pending is None
        src, cmd, menu = self.selected
        assert src is proposal.source is self.current
        assert (proposal.id, proposal.tick, proposal.command, proposal.requested) == (src.id, src.tick, cmd, QUANTITY[cmd])
        assert self.calls == self.binds + 1 and self.binds == self.receives
        self.selected, self.pending = None, (proposal, menu)
        self.binds += 1

    def receive(self, fresh):
        self.check(fresh)
        assert not self.closed and self.selected is None
        assert self.calls == self.binds == self.receives + 1
        proposal, menu = self.pending
        s, cmd = proposal.source, proposal.command
        assert s is self.current and s is not fresh
        assert fresh.tick == s.tick + 1 and (fresh.pose, fresh.velocity) == (s.pose, s.velocity)
        assert fresh.previous == cmd and fresh.requested == proposal.requested
        if proposal.requested:
            assert 0 <= fresh.granted <= proposal.requested and fresh.contribution == 0
            outcome = "NO_STOCK" if not fresh.granted else "FULL" if fresh.granted == proposal.requested else "PARTIAL"
            assert fresh.alive and fresh.outcome == outcome
        elif cmd == "BIRTH":
            assert fresh.alive and fresh.granted == 0
            assert (fresh.outcome, fresh.contribution) in (("UNMATCHED", 0), ("CREATED", 3))
        else:
            assert cmd == "H" and fresh.granted == fresh.contribution == 0
            assert fresh.outcome == ("HELD" if fresh.alive else "EXPIRED")
        assert fresh.reserve == s.reserve - 1 + fresh.granted - fresh.contribution
        # The common stock is measured AFTER all other grants and due releases.
        # Its change is not this owner's grant. Terminal stock is unmeasured.
        if fresh.alive:
            assert type(fresh.local_stock) is int and fresh.stock_version == s.stock_version + 1
        else:
            assert fresh.local_stock is fresh.stock_version is None
        self.history += ((proposal, fresh, menu),)
        self.current, self.pending = fresh, None
        self.receives += 1
        self.closed = not fresh.alive or fresh.tick == 7
