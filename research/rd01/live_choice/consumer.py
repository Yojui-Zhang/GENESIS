"""Prospective E02 four-tick receipt-driven B policy, NOT an online world gate.

The evaluator supplies the exact immutable Own validator and constructs its
own Proposal. It calls bind only on an accepted proposal and receive only on
the actual committed own receipt. No world, peer, root, arm, unchosen result
or assumed R stock is an input. D's three-tick validator is insufficient for
E's prospective four ticks; the world-side E contract must be admitted first.
"""
REST = (0, 0, 0)
MOVING = (64, 0, 0)
LEFT, RIGHT = "L", "R"


def need(condition, reason):
    if not condition:
        raise ValueError(reason)


def observed_region(p):
    observed = [(i, v) for i, v in zip((LEFT, RIGHT), p.local_stock)
                if v is not None]
    need(len(observed) <= 1, "UNKNOWN_AMBIGUOUS_REGION")
    return observed[0] if observed else (None, None)


class LiveChoice:
    """One continuing private owner; the conditional counts are not a policy fit."""

    def __init__(self, initial, validate_own):
        self._validator = validate_own
        self._own_type = type(initial)
        self._check(initial)
        need(initial.tick == 0 and initial.previous == "INIT" and
             initial.outcome == "NONE" and initial.amount == 0 and
             initial.pose == (0, 0, 64) and initial.velocity == REST and
             initial.local_stock == (1, None), "UNKNOWN_INITIAL_SCOPE")
        self.current = initial
        self.pending = None
        self.latest = None
        self.counts = {LEFT: {}, RIGHT: {}}

    def _check(self, p):
        need(type(p) is self._own_type and isinstance(p, tuple),
             "UNKNOWN_OWN_TYPE")
        # The exact D-like Own schema requires explicit result fields.
        # Missing fields do not imply failure or an inferred resource credit.
        need(p.outcome is not None and p.amount is not None,
             "UNKNOWN_MISSING_RECEIPT")
        need(self._validator(p) is p, "UNKNOWN_OWN_VALIDATION")
        need(p.id == "B" and type(p.tick) is int and 0 <= p.tick <= 4 and
             p.alive is True and type(p.reserve) is int and p.reserve > 0 and
             type(p.local_stock) is tuple and len(p.local_stock) == 2 and
             all(v is None or (type(v) is int and v >= 0)
                 for v in p.local_stock) and p.ray is None,
             "UNKNOWN_OWN_SCOPE")
        observed_region(p)

    def private(self):
        return dict(current=self.current, pending=self.pending,
                    latest=None if self.latest is None else dict(self.latest),
                    counts={region: dict(buckets) for region, buckets in self.counts.items()},
                    unchosen_outcome="UNKNOWN")

    def propose(self, own):
        """Return only a command; no pending mutation before world admission."""
        self._check(own)
        need(own == self.current and self.pending is None, "UNKNOWN_SOURCE")
        t = own.tick
        need(t < 4, "UNKNOWN_AFTER_HORIZON")
        if t == 0:
            return "COLLECT"
        need(self.latest is not None and self.latest["fresh_tick"] == t,
             "UNKNOWN_PRIOR_RECEIPT")
        region, stock = observed_region(own)
        if self.latest["command"] == "MOVE":
            need(t == 2 and own.outcome == "MOVED" and
                 own.pose == (2, 0, 64) and own.velocity == MOVING and
                 region is None, "UNKNOWN_MOVE_RETURN")
            return "H"
        if self.latest["command"] == "H":
            need(t == 3 and own.outcome == "BRAKED" and
                 own.pose == (2, 0, 64) and own.velocity == REST and
                 region == RIGHT and stock is not None, "UNKNOWN_BRAKE_RETURN")
            # Observed 0 is empty, not unavailable; COLLECT is still the
            # scoped final diagnostic command. No assertion of a future grant.
            return "COLLECT"
        need(self.latest["command"] == "COLLECT" and own.velocity == REST
             and own.pose == (0, 0, 64) and region == LEFT,
             "UNKNOWN_COLLECTION_SOURCE")
        if (t == 1 and self.latest["source_region"] == LEFT and
                self.latest["source_stock"] is not None and
                self.latest["source_stock"] > 0 and
                self.latest["outcome"] == "NO_STOCK" and
                self.latest["actual_amount"] == 0):
            # Only enough remaining ticks for actual MOVE, brake, collect;
            # all three upkeep debits must fit even without a grant.
            need(own.reserve > 3, "UNKNOWN_ROUTE_BUDGET")
            return "MOVE"
        # Current/recency baselines can make the same one-receipt choice.
        # A later denial leaves too few ticks for this route. Keep its harm.
        return "COLLECT"

    def bind(self, accepted):
        """Called only after successful world admission, not attempted rejects."""
        source = accepted.source
        need(self.pending is None and accepted.id == self.current.id and
             type(accepted.tick) is int and accepted.tick == self.current.tick and
             type(source) is self._own_type and source == self.current and
             accepted.command == self.propose(source), "UNKNOWN_ACCEPTED_SOURCE")
        self.pending = (source, accepted.command)

    def receive(self, fresh):
        """Admit exactly one actual own return; validate before editing state."""
        self._check(fresh)
        need(self.pending is not None, "UNKNOWN_NO_PENDING")
        source, command = self.pending
        need(fresh.id == source.id and fresh.tick == source.tick + 1 and
             fresh.previous == command, "UNKNOWN_RECEIPT_ECHO")
        delta = fresh.reserve - source.reserve
        need(delta + 1 == fresh.amount, "UNKNOWN_RECEIPT_BALANCE")
        region, stock = observed_region(source)
        fresh_region, fresh_stock = observed_region(fresh)
        updated = {key: dict(value) for key, value in self.counts.items()}
        if command == "COLLECT":
            need(source.pose == fresh.pose and source.velocity == fresh.velocity == REST
                 and region == fresh_region, "UNKNOWN_COLLECTION_GEOMETRY")
            allowed = (("NOT_ELIGIBLE",) if stock is None else
                       ("NO_STOCK",) if stock == 0 else
                       ("COLLECT_GRANTED", "NO_STOCK"))
            need(fresh.outcome in allowed and
                 fresh.amount == int(fresh.outcome == "COLLECT_GRANTED"),
                 "UNKNOWN_COLLECTION_OUTCOME")
            if stock is not None and stock > 0:
                grants, denials = updated[region].get(stock, (0, 0))
                updated[region][stock] = (grants + int(fresh.outcome == "COLLECT_GRANTED"),
                                          denials + int(fresh.outcome == "NO_STOCK"))
        elif command == "MOVE":
            need(source.pose == (0, 0, 64) and source.velocity == REST and
                 region == LEFT and fresh.pose == (2, 0, 64) and
                 fresh.velocity == MOVING and fresh_region is None and
                 fresh.outcome == "MOVED" and fresh.amount == 0,
                 "UNKNOWN_MOVE_RETURN")
        elif command == "H":
            need(source.pose == fresh.pose == (2, 0, 64) and source.velocity == MOVING and
                 region is None and fresh.velocity == REST and fresh_region == RIGHT and
                 fresh.outcome == "BRAKED" and fresh.amount == 0,
                 "UNKNOWN_BRAKE_RETURN")
        else:
            raise ValueError("UNKNOWN_COMMAND")
        evidence = dict(source_tick=source.tick, command=command,
                        source_region=region, source_stock=stock, outcome=fresh.outcome,
                        actual_amount=fresh.amount, net_reserve_delta=delta,
                        fresh_tick=fresh.tick, fresh_region=fresh_region,
                        fresh_stock=fresh_stock)
        self.current, self.pending, self.latest, self.counts = fresh, None, evidence, updated
        return dict(evidence)
