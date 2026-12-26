"""Evaluator-owned conserved virtual stock; event snapshots are immutable numeric tuples."""
from copy import deepcopy

Q = 19
CORPSE_DELAY = 6
AXES = ("X","Y")


class Ledger:
    def __init__(self):
        self.reserve = 13
        self.body = 2
        self.stock = [4,0]
        self.spent = 0
        self.corpse = 0
        self.death_tick = None
        self.snapshot()

    @property
    def alive(self):
        return self.death_tick is None

    def snapshot(self):
        numeric = (self.reserve,self.body,*self.stock,self.spent,self.corpse)
        assert all(type(v) is int and v >= 0 for v in numeric) and sum(numeric) == Q
        if self.alive:
            assert self.body == 2 and self.corpse == 0
        else:
            assert self.reserve == self.body == 0 and self.corpse == 2
        return (*numeric,self.death_tick)

    def relocate(self, site):
        assert self.alive and site in AXES and sum(self.stock) == 4 and sorted(self.stock) == [0,4]
        candidate = deepcopy(self)
        idx = AXES.index(site)
        moved = self.stock[1-idx]
        candidate.stock = [4,0] if idx == 0 else [0,4]
        return candidate, ("relocate",site,moved,candidate.snapshot())

    def query(self, axis):
        assert self.alive and self.reserve >= 2 and axis == "X" and sum(self.stock) == 4
        candidate = deepcopy(self)
        candidate.reserve -= 1
        candidate.spent += 1
        debit = ("query_debit",1,candidate.snapshot())
        observed = candidate.stock[0]
        # Only selected X receipt delivered to actor; full ledger stays evaluator-only.
        assert observed in (0,4)
        return candidate, debit, observed

    def tick(self,t,command,source,returned):
        after = deepcopy(self)
        events = []
        if not self.alive:
            assert command is None and 0<t-self.death_tick<CORPSE_DELAY and source == returned
            return after, events
        assert command in ("H","MX","MY","C")
        dx = abs(returned[0]-source[0])+abs(returned[1]-source[1])
        assert dx in (0,4)
        debit = 1+int(dx!=0)
        assert self.reserve >= debit, "unaffordable debit; no commit"
        after.reserve -= debit
        after.spent += debit
        events.append(("debit",debit,dx,after.snapshot()))
        if after.reserve == 0:
            after.corpse, after.body = after.body,0
            after.death_tick = t
            events.append(("expiry",t,t+CORPSE_DELAY,after.snapshot()))
        if command == "C":
            axis = "X" if source[:2] == (4,0) else "Y" if source[:2] == (0,4) else None
            rest = source == returned and source[3:] == (0,0,0)
            if not after.alive:
                result = "EXPIRED_BEFORE_COLLECTION"
            elif not rest or axis is None:
                result = "NOT_AT_REST_OR_STATION"
            elif after.stock[AXES.index(axis)] == 0:
                result = "NO_STOCK"
            else:
                after.stock[AXES.index(axis)] -= 1
                after.reserve += 1
                result = "GRANTED"
            events.append(("grant" if result == "GRANTED" else "denial",result,axis,int(result=="GRANTED"),after.snapshot()))
        assert after.alive == (after.reserve > 0)
        after.snapshot()
        return after, events
