"""E07 per-owner session. No evaluator, world state, label, peer or expected sequence."""
REST = (0, 0, 0)


class Owner:
    def __init__(self, principal, Own, Proposal, validate, legal):
        assert principal in ("A", "B")
        self.principal, self.Own, self.Proposal = principal, Own, Proposal
        self.validate, self.legal = validate, legal
        self.current = self.selected = self.pending = None
        self.last_l = None  # (actual source tick, measured L); never substitutes for current stock
        self.history = []
        self.calls = self.binds = self.receives = 0

    def check(self, own):
        assert type(own) is self.Own and self.validate(own) is own
        assert own.id == self.principal and own.alive and own.ray is None

    def propose(self, own):
        self.check(own)
        assert self.selected is self.pending is None
        assert self.calls == self.binds == self.receives == own.tick < 6
        if self.current is None:
            assert own.tick == 0 and own.previous == "INIT" and not self.history
            self.current = own
            if own.local_stock[0] is not None:
                self.last_l = (0, own.local_stock[0])
        assert own is self.current
        legal = self.legal(own)
        if self.principal == "A":
            assert legal == ("COLLECT",)
            cmd, why = "COLLECT", "FIXED_DIAGNOSTIC"
        elif own.tick < 3:
            # Assigned outward diagnostic, NOT a discovered/optimized plan.
            cmd, why = ("MOVE+", "H", "COLLECT")[own.tick], "ASSIGNED_PREFIX"
            assert legal == (cmd,)
        elif own.tick == 3:
            assert legal == ("MOVE-", "H") and own.velocity == REST
            # No replenishment at current R. Revisit an uncertain L only when the
            # previous real reading made it a prospect and three upkeep are affordable.
            prospect = self.last_l is not None and self.last_l[0] < own.tick and self.last_l[1] > 0
            depleted = (own.local_stock == (None, 0) and own.previous == "COLLECT" and
                        own.outcome == "COLLECT_GRANTED" and own.amount == 1)
            if depleted and prospect and own.reserve > 3:
                cmd, why = "MOVE-", "REVISIT_UNKNOWN_L_AFTER_DEPLETION"
            else:
                cmd, why = "H", "STAY_NO_FUNDED_PROSPECT"
        elif own.tick == 4:
            assert legal == ("H",)
            cmd, why = "H", "BRAKE_FOR_OBSERVATION" if own.velocity != REST else "STAY_AT_REST"
        else:
            assert legal == ("H", "COLLECT") and own.velocity == REST
            measured = [v for v in own.local_stock if v is not None]
            assert len(measured) == 1  # None is absence of a measurement, not zero stock.
            cmd, why = ("COLLECT", "FRESH_AVAILABLE") if measured[0] > 0 else ("H", "FRESH_EMPTY")
        assert cmd in legal
        self.selected = (own, cmd, why, legal)
        self.calls += 1
        return cmd

    def bind(self, p):
        assert type(p) is self.Proposal and self.pending is None and self.selected is not None
        source, cmd, _, _ = self.selected
        assert p.source is source is self.current
        assert (p.id, p.tick, p.command) == (source.id, source.tick, cmd)
        assert self.calls == self.binds+1 and self.binds == self.receives
        self.pending, self.selected = p, None
        self.binds += 1

    def receive(self, f):
        self.check(f)
        p = self.pending
        assert type(p) is self.Proposal and self.selected is None
        s, cmd = p.source, p.command
        assert s is self.current and self.calls == self.binds == self.receives+1
        assert f.id == s.id and f.tick == s.tick+1 and f.previous == cmd
        assert f.reserve == s.reserve-1+f.amount and f.pose[1:] == s.pose[1:]
        if cmd.startswith("MOVE"):
            sign = {"MOVE+": 1, "MOVE-": -1}[cmd]
            assert s.velocity == REST and f.velocity == (sign*64, 0, 0)
            assert f.pose[0]-s.pose[0] == sign*2 and f.local_stock == (None, None)
            assert (f.outcome, f.amount) == ("MOVED", 0)
        elif cmd == "H":
            assert s.pose == f.pose and f.velocity == REST and f.amount == 0
            assert f.outcome == ("HELD" if s.velocity == REST else "BRAKED")
        else:
            assert cmd == "COLLECT" and s.pose == f.pose and s.velocity == f.velocity == REST
            here = [k for k, v in enumerate(s.local_stock) if v is not None]
            assert here == [k for k, v in enumerate(f.local_stock) if v is not None]
            if not here:
                assert (f.outcome, f.amount) == ("NOT_ELIGIBLE", 0)
            else:
                k, = here
                assert f.local_stock[k] == 0 and f.outcome in ("COLLECT_GRANTED", "NO_STOCK")
                assert f.amount == int(f.outcome == "COLLECT_GRANTED")
                assert s.local_stock[k] >= f.amount
        if f.local_stock[0] is not None:
            self.last_l = (f.tick, f.local_stock[0])
        self.current, self.pending = f, None
        self.history.append((p, f))
        self.receives += 1
