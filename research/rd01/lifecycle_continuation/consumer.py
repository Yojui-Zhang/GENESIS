"""E08 trusted per-owner receipt session. No world, census, scenario or evaluator."""
REST, MOVING = (0, 0, 0), (64, 0, 0)
HIT, CLEAR = ("HIT", 8), ("CLEAR_TO_RANGE", 64)


class Owner:
    def __init__(self, principal, Own, Proposal, validate, legal):
        assert principal in ("B", "D")
        self.principal, self.Own, self.Proposal = principal, Own, Proposal
        self.validate, self.legal = validate, legal
        self.current = self.selected = self.pending = None
        self.closed = False
        self.history = []
        self.calls = self.binds = self.receives = 0

    def check(self, packet):
        assert type(packet) is self.Own and self.validate(packet) is packet
        assert packet.id == self.principal
        if self.principal == "B":
            assert packet.alive and packet.ray in (HIT, CLEAR)
        else:
            assert packet.ray is None and packet.local_stock == (None, None)

    def propose(self, own):
        self.check(own)
        assert not self.closed and own.alive and self.selected is self.pending is None
        assert self.calls == self.binds == self.receives == own.tick < 7
        if self.current is None:
            assert own.tick == 0 and own.previous == "INIT" and not self.history
            self.current = own
        assert own is self.current
        legal = self.legal(own)
        if self.principal == "D":
            cmd, reason = "H", "FIXED_HOLD"
        elif own.velocity != REST:
            cmd, reason = "H", "BRAKE_FROM_ACTUAL_MOTION"
        elif own.pose[0] == 0:
            # Unknown R stock stays unknown. A measured in-range hit is not an
            # identity/cause; a measured clear is bounded, not infinite clearance.
            assert own.local_stock == (0, None)
            if own.ray == CLEAR and own.reserve >= 4:
                cmd, reason = "MOVE+", "MEASURED_CLEAR_AND_FUNDED"
            elif own.ray == HIT:
                cmd, reason = "H", "MEASURED_HIT_ONLY_H_ADMITTED"
            else:
                cmd, reason = "H", "INSUFFICIENT_RUNWAY"
        else:
            assert own.pose[0] == 2 and own.local_stock[0] is None
            stock = own.local_stock[1]
            assert stock is not None  # no substitution of zero for an absent reading
            cmd, reason = ("COLLECT", "FRESH_R_AVAILABLE") if stock > 0 else ("H", "FRESH_EMPTY")
        assert cmd in legal
        self.selected = (own, cmd, reason, legal)
        self.calls += 1
        return cmd

    def bind(self, p):
        assert not self.closed and type(p) is self.Proposal
        assert self.pending is None and self.selected is not None
        s, cmd, _, _ = self.selected
        assert p.source is s is self.current and (p.id, p.tick, p.command) == (s.id, s.tick, cmd)
        assert s.alive and self.calls == self.binds+1 and self.binds == self.receives
        self.pending, self.selected = p, None
        self.binds += 1

    def receive(self, f):
        self.check(f)
        p = self.pending
        assert not self.closed and type(p) is self.Proposal and self.selected is None
        s, cmd = p.source, p.command
        assert s is self.current and s.alive and self.calls == self.binds == self.receives+1
        assert f.id == s.id and f.tick == s.tick+1 and f.previous == cmd
        assert f.reserve == s.reserve-1+f.amount and f.pose[1:] == s.pose[1:]
        if self.principal == "D":
            assert cmd == "H" and f.tick == 1 and not f.alive and f.reserve == 0
            assert f.pose == s.pose and s.velocity == f.velocity == REST
            assert (f.outcome, f.amount) == ("EXPIRED", 0)
        elif cmd == "MOVE+":
            assert s.pose[0] == 0 and s.ray == CLEAR and s.reserve >= 4 and s.velocity == REST
            assert f.pose[0]-s.pose[0] == 2 and f.velocity == MOVING and f.local_stock == (None,None)
            assert (f.outcome, f.amount) == ("MOVED", 0)
        elif cmd == "H":
            assert f.pose == s.pose and f.velocity == REST
            assert (f.outcome, f.amount) == ("HELD" if s.velocity == REST else "BRAKED", 0)
        else:
            assert cmd == "COLLECT" and f.pose == s.pose and s.velocity == f.velocity == REST
            assert s.local_stock[0] is f.local_stock[0] is None and s.local_stock[1] > 0
            assert (f.outcome, f.amount) == ("COLLECT_GRANTED", 1)
            assert f.local_stock[1] == s.local_stock[1]-f.amount
        self.history.append((p, f))
        self.current, self.pending = f, None
        self.receives += 1
        self.closed = not f.alive or f.tick == 7
