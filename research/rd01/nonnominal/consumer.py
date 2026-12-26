"""RD01-E05 G-only owner receipt continuity candidate; NOT RUN.

Inject the exact frozen G.check_own, G.allowed_command and G.Proposal.
The trusted evaluator supplies one B Own, then only its actually accepted
Proposal (after gate.submit), then its actual committed Own (after commit).
A fresh instance is needed per root. G admits one command per cut, so this
candidate handles truthful receipt continuity, not recovery-policy choice.
A future world with distinct legal choices requires its own admitted domain.
"""
REST = (0, 0, 0)
PARTIAL = (32, 0, 0)
MOVING = (64, 0, 0)
START = (0, 0, 64)
TARGET = (2, 0, 64)
LEFT, RIGHT = "L", "R"


def need(condition, reason):
    if not condition:
        raise ValueError(reason)


def observed_region(own):
    observed = [(region, stock) for region, stock
                in zip((LEFT, RIGHT), own.local_stock) if stock is not None]
    need(len(observed) <= 1, "UNKNOWN_AMBIGUOUS_REGION")
    return observed[0] if observed else (None, None)


class ReceiptContinuity:
    """B-only, same live instance, exact committed Own and selected receipt."""

    def __init__(self, initial, validate_own, allowed_command, proposal_type):
        self._validator = validate_own
        self._allowed_command = allowed_command
        self._own_type = type(initial)
        self._proposal_type = proposal_type
        self._check(initial)
        need(initial.tick == 0 and initial.previous == "INIT" and
             initial.outcome == "NONE" and initial.amount == 0 and
             initial.reserve == 5 and initial.pose == START and
             initial.velocity == REST and initial.local_stock == (0, None),
             "UNKNOWN_INITIAL_SCOPE")
        self.current = initial
        self.selected = None
        self.pending = None
        self.latest = None
        self.counts = {LEFT: {}, RIGHT: {}}

    def _check(self, own):
        need(type(own) is self._own_type and isinstance(own, tuple),
             "UNKNOWN_OWN_TYPE")
        need(self._validator(own) is own, "UNKNOWN_OWN_VALIDATION")
        need(own.id == "B" and type(own.tick) is int and 0 <= own.tick <= 3 and
             own.alive is True and type(own.reserve) is int and own.reserve > 0 and
             type(own.local_stock) is tuple and len(own.local_stock) == 2 and
             all(v is None or (type(v) is int and v >= 0) for v in own.local_stock) and
             own.ray is None and type(own.outcome) is str and
             type(own.amount) is int and own.amount in (0, 1),
             "UNKNOWN_OWN_SCOPE")
        observed_region(own)

    def private(self):
        return dict(current=self.current, selected=self.selected, pending=self.pending,
                    latest=None if self.latest is None else dict(self.latest),
                    counts={region: dict(buckets) for region, buckets in self.counts.items()},
                    unchosen_outcome="UNKNOWN")

    def propose(self, own):
        """One actual callback; this is a fixed G admission, not optimization."""
        self._check(own)
        need(own is self.current and self.pending is self.selected is None,
             "UNKNOWN_SOURCE")
        need(own.tick < 3, "UNKNOWN_AFTER_HORIZON")
        if own.tick:
            need(self.latest is not None and self.latest["fresh"] is own,
                 "UNKNOWN_PRIOR_RECEIPT")
        command = self._allowed_command(own)
        need(type(command) is str and command == ("MOVE", "H", "COLLECT")[own.tick],
             "UNKNOWN_COMMAND_DOMAIN")
        self.selected = (own, command)
        return command

    def bind(self, accepted):
        """One actual post-submit hook; no admission or re-proposal here."""
        need(type(accepted) is self._proposal_type and isinstance(accepted, tuple),
             "UNKNOWN_PROPOSAL_TYPE")
        need(self.pending is None and self.selected is not None,
             "UNKNOWN_NO_SELECTION")
        source, command = self.selected
        need(source is self.current and accepted.source is source and
             type(accepted.id) is str and accepted.id == source.id and
             type(accepted.tick) is int and accepted.tick == source.tick and
             type(accepted.command) is str and accepted.command == command,
             "UNKNOWN_ACCEPTED_SOURCE")
        self.pending, self.selected = accepted, None

    def receive(self, fresh):
        """Actual postcommit hook, including terminal. Validate before mutation."""
        self._check(fresh)
        need(self.pending is not None and self.selected is None, "UNKNOWN_NO_PENDING")
        accepted = self.pending
        source, command = accepted.source, accepted.command
        need(source is self.current and fresh.id == source.id and
             fresh.tick == source.tick + 1 and fresh.previous == command,
             "UNKNOWN_RECEIPT_ECHO")
        delta = fresh.reserve - source.reserve
        need(delta + 1 == fresh.amount, "UNKNOWN_RECEIPT_BALANCE")
        region, stock = observed_region(source)
        fresh_region, fresh_stock = observed_region(fresh)

        # The pointwise G validator by itself does not establish continuity
        # between two valid rows (e.g. x1 then x2 on a supposedly still brake).
        updated = {key: dict(value) for key, value in self.counts.items()}
        if command == "MOVE":
            need(source.tick == 0 and source.pose == START and
                 source.velocity == REST and (region, stock) == (LEFT, 0) and
                 (fresh.pose, fresh.velocity, fresh.outcome) in (
                     ((1, 0, 64), PARTIAL, "MOVE_PARTIAL"),
                     (TARGET, MOVING, "MOVED")) and
                 fresh_region is None and fresh.amount == 0,
                 "UNKNOWN_MOVE_RETURN")
        elif command == "H":
            need(source.tick == 1 and source.velocity != REST and
                 source.pose == fresh.pose and fresh.velocity == REST and
                 region is None and fresh_region is not None and
                 fresh.outcome == "BRAKED" and fresh.amount == 0,
                 "UNKNOWN_BRAKE_RETURN")
        elif command == "COLLECT":
            need(source.tick == 2 and source.pose == fresh.pose and
                 source.velocity == fresh.velocity == REST and
                 region is not None and region == fresh_region,
                 "UNKNOWN_COLLECTION_SOURCE")
            # Only explicit own collection outcome/amount is evidence of credit.
            # Do not infer a grant from source/fresh stock change.
            allowed = (("NO_STOCK",) if stock == 0 else
                       ("COLLECT_GRANTED", "NO_STOCK"))
            need(fresh.outcome in allowed and
                 fresh.amount == int(fresh.outcome == "COLLECT_GRANTED"),
                 "UNKNOWN_COLLECTION_OUTCOME")
            if stock is not None and stock > 0:
                grants, denials = updated[region].get(stock, (0, 0))
                updated[region][stock] = (grants + int(fresh.outcome == "COLLECT_GRANTED"),
                                          denials + int(fresh.outcome == "NO_STOCK"))
        else:
            raise ValueError("UNKNOWN_COMMAND")

        evidence = dict(accepted=accepted, fresh=fresh, command=command,
                        source_tick=source.tick, fresh_tick=fresh.tick,
                        source_region=region, source_stock=stock,
                        fresh_region=fresh_region, fresh_stock=fresh_stock,
                        outcome=fresh.outcome, actual_amount=fresh.amount,
                        net_reserve_delta=delta,
                        position_target=TARGET, position_target_met=(fresh.pose == TARGET),
                        cause="UNKNOWN")
        self.current, self.pending, self.latest, self.counts = fresh, None, evidence, updated
        # Hook returns None. Only own pose/velocity and own measured stock are
        # retained, not a guessed arrival at a resource or an inferred cause.
