"""One private data-only owner session; no arm, peers, world, hidden stocks or evaluator."""
REST = (0, 0, 0)
MOVING = (64, 0, 0)


class Owner:
    def __init__(self, principal, Own, Proposal, validate, legal):
        assert principal in ("A", "B", "C")
        self.principal, self.Own, self.Proposal = principal, Own, Proposal
        self.validate, self.legal = validate, legal
        self.initial = self.current = self.selected = self.pending = None
        self.calls = self.binds = self.receives = 0
        self.history = ()
        self.closed = False

    def check(self, own):
        assert type(own) is self.Own and self.validate(own) is own
        assert own.id == self.principal and own.alive and own.ray is None

    def mount(self, own):
        self.check(own)
        assert self.initial is self.current is self.selected is self.pending is None
        assert not self.closed and not self.history and self.calls == self.binds == self.receives == 0
        assert own.tick == (1 if self.principal == "C" else 0)
        assert (own.previous, own.outcome, own.amount) == ("INIT", "NONE", 0)
        self.initial = self.current = own

    def propose(self, own):
        self.check(own)
        assert not self.closed and own is self.current and self.initial is not None
        assert self.selected is self.pending is None
        assert self.calls == self.binds == self.receives == own.tick - self.initial.tick
        menu = self.legal(own)
        if self.principal != "C":
            command = "BIRTH" if own.tick == 0 else "H"  # assigned parent intent
        elif "COLLECT" in menu and any(v is not None and v > 0 for v in own.local_stock):
            command = "COLLECT"
        elif "MOVE+" in menu:
            command = "MOVE+"  # available runway; destination stock not directly observed
        else:
            command = "H"
        assert command in menu
        self.selected = (own, command, menu)
        self.calls += 1
        return command

    def bind(self, p):
        assert not self.closed and type(p) is self.Proposal and self.pending is None
        own, command, menu = self.selected
        assert p.source is own is self.current and (p.id, p.tick, p.command) == (own.id, own.tick, command)
        assert self.calls == self.binds+1 and self.binds == self.receives
        self.pending, self.selected = (p, menu), None
        self.binds += 1

    def receive(self, fresh):
        self.check(fresh)
        assert not self.closed and self.selected is None and self.pending is not None
        p, menu = self.pending
        s, cmd = p.source, p.command
        assert s is self.current and s is not fresh and self.calls == self.binds == self.receives+1
        assert fresh.tick == s.tick+1 and fresh.previous == cmd and fresh.pose[1:] == s.pose[1:]
        delta = 0
        if cmd == "BIRTH":
            assert self.principal != "C" and s.tick == 0 and s.velocity == fresh.velocity == REST
            assert s.pose == fresh.pose and (fresh.outcome, fresh.amount) in (("CREATED",3),("UNMATCHED",0))
            delta = -fresh.amount
        elif cmd == "MOVE+":
            assert self.principal == "C" and fresh.pose[0]-s.pose[0] == 2
            assert s.velocity == REST and fresh.velocity == MOVING and fresh.local_stock == (None, None)
            assert (fresh.outcome, fresh.amount) == ("MOVED", 0)
        elif cmd == "COLLECT":
            assert self.principal == "C" and s.pose == fresh.pose and s.velocity == fresh.velocity == REST
            assert (fresh.outcome, fresh.amount) == ("COLLECT_GRANTED", 1)
            seen, = [i for i,v in enumerate(s.local_stock) if v is not None and v > 0]
            assert fresh.local_stock[seen] == s.local_stock[seen]-1
            assert fresh.local_stock[1-seen] is s.local_stock[1-seen] is None
            delta = fresh.amount
        else:
            assert cmd == "H" and s.pose == fresh.pose and fresh.velocity == REST
            assert (fresh.outcome, fresh.amount) == ("HELD" if s.velocity == REST else "BRAKED", 0)
        assert fresh.reserve == s.reserve - 1 + delta
        self.history += ((p, fresh, menu),)
        self.current, self.pending = fresh, None
        self.receives += 1
        self.closed = fresh.tick == 4
