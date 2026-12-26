"""Exact conserved abstract reserve, station and corpse accounts."""
from copy import deepcopy

CORPSE_DELAY = 5


class Ledger:
    def __init__(self, stock):
        assert stock in (1, 2)
        self.reserve = 5
        self.body = 2
        self.stock = stock
        self.spent = 6-stock
        self.corpse = 0
        self.death_tick = None
        self.snapshot()

    @property
    def alive(self):
        return self.death_tick is None

    def snapshot(self):
        accounts = (self.reserve, self.body, self.stock, self.spent, self.corpse)
        assert all(type(x) is int and x >= 0 for x in accounts)
        assert sum(accounts) == 13
        if self.alive:
            assert self.body == 2 and self.corpse == 0
        else:
            assert self.body == self.reserve == 0 and self.corpse == 2
        return {"reserve": self.reserve, "body": self.body, "public_stock": self.stock,
                "spent": self.spent, "corpse": self.corpse, "alive": self.alive,
                "death_tick": self.death_tick, "total": sum(accounts)}

    def tick(self, t, action, physical_source, physical_return):
        after = deepcopy(self)
        events = []
        def record(kind, **fields):
            events.append({"kind": kind, **fields, "ledger_after": after.snapshot()})
        if not self.alive:
            assert action is None and 0 < t-self.death_tick < CORPSE_DELAY
            return after, events, None
        assert action in ("H", "M", "C")
        dx = physical_return["pose_q"][0]-physical_source["pose_q"][0]
        assert dx in (0, 4)
        cost = 1+int(dx != 0)
        assert after.reserve >= cost, "unaffordable debit; no commit"
        after.reserve -= cost
        after.spent += cost
        record("debit", paid=cost, upkeep=1, travel=int(dx != 0), actual_distance_q=dx)
        if after.reserve == 0:
            assert after.corpse == 0
            after.corpse, after.body = after.body, 0
            after.death_tick = t
            record("expiry", death_tick=t, release_eligible_at=t+CORPSE_DELAY)
        report = ("NO_REQUEST", 0)
        if action == "C":
            rest = (physical_source["velocity_q"] == physical_return["velocity_q"] == (0,0,0)
                    and physical_source["pose_q"] == physical_return["pose_q"])
            reachable = physical_source["tip_contains_station"] and physical_return["tip_contains_station"]
            if not after.alive:
                result = "EXPIRED_BEFORE_COLLECTION"
            elif not rest:
                result = "NOT_AT_REST"
            elif not reachable:
                result = "OUT_OF_REACH"
            elif after.stock == 0:
                result = "NO_STOCK"
            else:
                after.stock -= 1
                after.reserve += 1
                result = "GRANTED"
            amount = int(result == "GRANTED")
            record("collection" if amount else "collection_denied", outcome=result,
                   amount=amount, actual_source_and_return_rest=rest,
                   actual_source_and_return_reach=reachable)
            report = (result, amount)
        assert after.alive == (after.reserve > 0)
        after.snapshot()
        return after, events, report
