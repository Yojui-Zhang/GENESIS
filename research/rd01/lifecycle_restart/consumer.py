"""One trusted private virtual owner. No world, label, peers, logs or transfer envelope."""
REST = (0, 0, 0)
MOVING = (64, 0, 0)


class Owner:
    def __init__(self, principal, Own, Proposal, validate, legal):
        assert principal in ("A", "B", "C")
        self.principal, self.Own, self.Proposal = principal, Own, Proposal
        self.validate, self.legal = validate, legal
        self.initial = self.current = self.selected = self.pending = None
        self.history = ()
        self.calls = self.binds = self.receives = 0
        self.closed = False

    def check(self, f):
        assert type(f) is self.Own and self.validate(f) is f and f.id == self.principal
        assert f.ray is None and f.alive == (f.reserve > 0)

    def empty(self):
        return (self.initial is self.current is self.selected is self.pending is None
                and not self.closed and not self.history and self.calls == self.binds == self.receives == 0)

    def mount(self, f):
        self.check(f)
        assert self.empty() and f.alive and f.tick == (1 if f.id == "C" else 0)
        assert (f.previous, f.outcome, f.amount) == ("INIT", "NONE", 0)
        self.current = self.initial = f

    def propose(self, f):
        self.check(f)
        assert not self.closed and f.alive and f is self.current and self.initial is not None
        assert self.pending is self.selected is None
        assert self.calls == self.binds == self.receives == f.tick - self.initial.tick
        menu = self.legal(f)
        if self.principal != "C":
            cmd = "BIRTH" if f.tick == 0 else "H"  # externally assigned
        elif "COLLECT" in menu and any(v is not None and v > 0 for v in f.local_stock):
            cmd = "COLLECT"
        elif "MOVE+" in menu:
            cmd = "MOVE+"  # funded runway, not knowledge of future R
        else:
            cmd = "H"
        assert cmd in menu
        self.selected = (f, cmd, menu)
        self.calls += 1
        return cmd

    def bind(self, p):
        assert not self.closed and type(p) is self.Proposal and self.pending is None
        f, cmd, menu = self.selected
        assert p.source is f is self.current and (p.id, p.tick, p.command) == (f.id, f.tick, cmd)
        assert self.calls == self.binds + 1 and self.binds == self.receives
        self.pending, self.selected = (p, menu), None
        self.binds += 1

    def receive(self, f):
        self.check(f)
        assert self.selected is None and self.pending is not None and not self.closed
        p, menu = self.pending
        s, cmd = p.source, p.command
        assert s is self.current and f is not s and self.calls == self.binds == self.receives + 1
        assert f.tick == s.tick + 1 and f.previous == cmd and s.pose[1:] == f.pose[1:]
        delta = 0
        if cmd == "BIRTH":
            assert self.principal != "C" and s.tick == 0 and s.velocity == f.velocity == REST
            assert s.pose == f.pose and (f.outcome, f.amount) in (("CREATED",3),("UNMATCHED",0))
            delta = -f.amount
        elif cmd == "MOVE+":
            assert self.principal == "C" and f.pose[0] - s.pose[0] == 2
            assert s.velocity == REST and f.velocity == MOVING and f.local_stock == (None,None)
            assert (f.outcome, f.amount) == ("MOVED",0)
        elif cmd == "COLLECT":
            assert self.principal == "C" and s.pose == f.pose and s.velocity == f.velocity == REST
            assert (f.outcome, f.amount) == ("COLLECT_GRANTED",1)
            k, = [i for i,v in enumerate(s.local_stock) if v is not None and v > 0]
            assert f.local_stock[k] == s.local_stock[k] - 1 and f.local_stock[1-k] is None
            delta = f.amount
        else:
            assert cmd == "H" and s.pose == f.pose and f.velocity == REST and f.amount == 0
            if not f.alive:
                assert self.principal != "C" and s.reserve == 1 and f.outcome == "EXPIRED" and f.local_stock == (None,None)
            else:
                assert f.outcome == ("BRAKED" if s.velocity != REST else "HELD")
        assert f.reserve == s.reserve - 1 + delta
        self.history += ((p, f, menu),)
        self.current, self.pending = f, None
        self.receives += 1
        self.closed = not f.alive or f.tick == 5

    def export(self):
        # Source of each accepted proposal is the immediately preceding receipt
        # (initial for the first row); verify the actual pointers before encoding.
        assert self.pending is self.selected is None and self.initial is not None
        prev, rows = self.initial, []
        for p, f, menu in self.history:
            assert p.source is prev and p.id == self.principal and p.tick == prev.tick
            rows.append(dict(tick=p.tick, command=p.command, menu=list(menu), fresh=f._asdict()))
            prev = f
        assert prev is self.current and self.calls == self.binds == self.receives == len(rows)
        return dict(initial=self.initial._asdict(), rows=rows, counts=[self.calls,self.binds,self.receives],
                    pending=None, selected=None, closed=self.closed)

    def restore(self, exact_current, saved, from_json):
        # Already validated own-only archive, not another measurement. No original
        # method (mount/propose/bind/receive) is invoked for historical records.
        self.check(exact_current)
        assert self.empty() and self.principal in ("A","C") and exact_current.alive and exact_current.tick == 3
        assert saved["closed"] is False and saved["pending"] is saved["selected"] is None
        self.initial = last = from_json(saved["initial"])
        self.check(last)
        for n, row in enumerate(saved["rows"]):
            f = from_json(row["fresh"])
            self.check(f)
            if n == len(saved["rows"])-1:
                assert f == exact_current
                f = exact_current  # actual new process source, never a synthetic read
            p = self.Proposal(self.principal, row["tick"], row["command"], last)
            menu = tuple(row["menu"])
            assert p.tick == last.tick and f.tick == p.tick+1 and f.previous == p.command
            assert menu == self.legal(last) and p.command in menu
            self.history += ((p, f, menu),)
            last = f
        assert last is exact_current
        self.calls, self.binds, self.receives = saved["counts"]
        assert self.calls == self.binds == self.receives == len(self.history) == last.tick-self.initial.tick
        self.current = exact_current
