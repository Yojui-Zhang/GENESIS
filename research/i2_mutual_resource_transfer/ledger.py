"""Evaluator-only closed material stock. Proposals from the same round settle together."""
from copy import deepcopy

UNIT = (1, 1)
ZERO = (0, 0)
TOTAL = (10, 7)
GIVES = {"H": ZERO, "X_FOR_Y": (1, 0), "Y_FOR_X": (0, 1)}


def plus(a, b):
    return (a[0] + b[0], a[1] + b[1])


def minus(a, b):
    return (a[0] - b[0], a[1] - b[1])


class Ledger:
    def __init__(self, reserves, spent):
        self.reserve = list(reserves)
        self.body = [UNIT, UNIT]
        self.spent = spent
        self.corpse = [ZERO, ZERO]
        self.death = [None, None]
        self.snapshot()

    def alive(self, i):
        return self.death[i] is None

    def snapshot(self):
        accounts = (*self.reserve, *self.body, self.spent, *self.corpse)
        assert all(len(a) == 2 and all(type(q) is int and q >= 0 for q in a) for a in accounts)
        total = tuple(map(sum, zip(*accounts)))
        assert total == TOTAL
        for i in (0, 1):
            if self.alive(i):
                assert self.body[i] == UNIT and self.corpse[i] == ZERO
            else:
                assert self.body[i] == self.reserve[i] == ZERO and self.death[i] in (1, 2)
        return {"reserve_xy": tuple(self.reserve), "body_xy": tuple(self.body),
                "spent_xy": self.spent, "corpse_xy": tuple(self.corpse), "total_xy": total,
                "death_tick": tuple(self.death), "alive": tuple(self.alive(i) for i in (0, 1))}

    def tick(self, t, intents, physical_gate):
        assert t in (1, 2)
        for i, value in enumerate(intents):
            assert (value in GIVES if self.alive(i) else value is None)
            if self.alive(i):
                assert sum(self.reserve[i]) > 0
            else:
                assert 0 < t - self.death[i] < 3  # corpse remains locked
        new = deepcopy(self)
        events = []

        def log(kind, **details):
            events.append({"kind": kind, **details, "ledger_after": new.snapshot()})

        gave = [ZERO, ZERO]
        got = [ZERO, ZERO]
        offers = [v is not None and v != "H" for v in intents]
        if not any(offers):
            result = "NO_OFFERS"
        elif intents not in (("X_FOR_Y", "Y_FOR_X"), ("Y_FOR_X", "X_FOR_Y")):
            result = "UNMATCHED"
        elif physical_gate != "ELIGIBLE":
            assert physical_gate in ("RANGE", "NOT_AT_REST")
            result = physical_gate
        else:
            give = tuple(GIVES[v] for v in intents)
            assert all(self.alive(i) for i in (0, 1))
            if any(min(minus(self.reserve[i], give[i])) < 0 for i in (0, 1)):
                result = "INSUFFICIENT"
            else:
                # Read both immutable pre-event balances; assign both outputs together.
                new.reserve = [plus(minus(self.reserve[i], give[i]), give[1-i]) for i in (0, 1)]
                gave, got = list(give), list(reversed(give))
                result = "MATCH"
        log("exchange", outcome=result, gave_xy=tuple(gave), received_xy=tuple(got))
        for i in (0, 1):
            if not self.alive(i):
                continue
            before = new.reserve[i]
            enough = min(before) >= 1
            if enough:
                new.reserve[i], new.spent = minus(before, UNIT), plus(new.spent, UNIT)
                log("maintenance", actor=i, paid_xy=UNIT)
            else:
                log("maintenance_denied", actor=i, paid_xy=ZERO)
            if not enough or sum(new.reserve[i]) == 0:
                assert new.death[i] is None and new.corpse[i] == ZERO
                new.corpse[i] = plus(new.body[i], new.reserve[i])
                new.body[i] = new.reserve[i] = ZERO
                new.death[i] = t
                log("expiry", actor=i, release_eligible_at=t + 3)
        new.snapshot()
        for i in (0, 1):
            assert new.alive(i) == (sum(new.reserve[i]) > 0)
        # A holder does not learn the counterparty's action, even from a failed offer.
        own = tuple((result if offers[i] else "NO_OWN_OFFER", gave[i], got[i])
                    if self.alive(i) else None for i in (0, 1))
        return new, events, own
