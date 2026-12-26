"""I-specific 01 own-receipt recovery candidate. No world, root or peer input."""
REST = (0, 0, 0)
PARTIAL = (32, 0, 0)
MOVING = (64, 0, 0)
START = (0, 0, 64)
LEFT, RIGHT = "L", "R"


def need(condition, reason):
    if not condition:
        raise ValueError(reason)


def observed_region(own):
    observed = [(r, n) for r, n in zip((LEFT, RIGHT), own.local_stock, strict=True)
                if n is not None]
    need(len(observed) <= 1, "UNKNOWN_AMBIGUOUS_REGION")
    return observed[0] if observed else (None, None)


class RecoveryChoice:
    """One live B owner; current source -> select -> real bind -> real receive."""

    def __init__(self, initial, own_type, proposal_type, validate_own,
                 allowed_commands, assigned_x_q):
        self._own_type = own_type
        self._proposal_type = proposal_type
        self._validate = validate_own
        self._allowed = allowed_commands
        need(type(assigned_x_q) is int and assigned_x_q == 2, "UNKNOWN_TARGET")
        self.target = (assigned_x_q, 0, 64)
        self._check(initial)
        need(initial.tick == 0 and initial.previous == "INIT" and
             initial.outcome == "NONE" and initial.amount == 0 and
             initial.reserve == 5 and initial.pose == START and
             initial.velocity == REST and initial.local_stock == (0, None),
             "UNKNOWN_INITIAL_SCOPE")
        self.current = initial
        self.selected = self.pending = self.latest = None
        self.counts = {LEFT: {}, RIGHT: {}}
        self.calls = self.binds = self.receives = 0
        self.history = []

    def _check(self, own):
        need(type(own) is self._own_type and isinstance(own, tuple) and
             self._validate(own) is own, "UNKNOWN_OWN_TYPE")
        need(own.id == "B" and type(own.tick) is int and 0 <= own.tick <= 4 and
             own.alive is True and type(own.reserve) is int and own.reserve > 0 and
             own.ray is None and type(own.amount) is int and own.amount in (0, 1),
             "UNKNOWN_OWN_SCOPE")
        observed_region(own)

    def propose(self, own):
        self._check(own)
        need(own is self.current and self.selected is self.pending is None and
             self.calls == self.binds == self.receives == own.tick and
             own.tick < 4, "UNKNOWN_SOURCE")
        if own.tick:
            need(self.latest is not None and self.latest["fresh"] is own,
                 "UNKNOWN_PRIOR_RECEIPT")
        legal = self._allowed(own)
        if own.tick == 0:
            need(legal == ("MOVE",), "UNKNOWN_COMMAND_DOMAIN")
            command, reason = "MOVE", "INITIAL_ASSIGNED_POSITION"
        elif own.tick == 1:
            need(self.latest["command"] == "MOVE", "UNKNOWN_PRIOR_MOVE")
            if own.outcome == "MOVE_PARTIAL" and own.pose[0] < self.target[0]:
                need(own.pose == (1, 0, 64) and own.velocity == PARTIAL and
                     legal == ("MOVE", "H") and own.local_stock == (None, None),
                     "UNKNOWN_RETRY_DOMAIN")
                # Need positive reserve after all remaining three upkeep debits,
                # without assuming a future grant or resource station observation.
                if own.reserve > 3:
                    command, reason = "MOVE", "PARTIAL_TARGET_UNMET_BUDGET_OK"
                else:
                    command, reason = "H", "PARTIAL_BUDGET_INSUFFICIENT"
            else:
                need(own.outcome == "MOVED" and own.pose == self.target and
                     own.velocity == MOVING and legal == ("H",),
                     "UNKNOWN_NOMINAL_DOMAIN")
                command, reason = "H", "POSITION_MET_NOT_AT_REST"
        elif own.tick == 2:
            need(legal == ("H",), "UNKNOWN_H_DOMAIN")
            command = "H"
            reason = "BRAKE" if own.velocity != REST else "MATCHED_TIME_HOLD"
        else:
            need(legal == ("COLLECT",) and own.velocity == REST and
                 observed_region(own)[0] is not None, "UNKNOWN_COLLECT_DOMAIN")
            command, reason = "COLLECT", "ADMITTED_LOCAL_COLLECTION"
        need(command in legal, "UNKNOWN_COMMAND")
        self.selected = (own, command, reason, legal)
        self.calls += 1
        return command

    def bind(self, accepted):
        need(type(accepted) is self._proposal_type and isinstance(accepted, tuple) and
             self.selected is not None and self.pending is None,
             "UNKNOWN_PROPOSAL_TYPE")
        source, command, _, _ = self.selected
        need(source is self.current and accepted.source is source and
             accepted.id == source.id and type(accepted.tick) is int and
             accepted.tick == source.tick and accepted.command == command and
             self.calls == self.binds+1 and self.binds == self.receives,
             "UNKNOWN_ACCEPTED_SOURCE")
        self.pending, self.selected = accepted, None
        self.binds += 1

    def receive(self, fresh):
        self._check(fresh)
        need(self.pending is not None and self.selected is None and
             self.calls == self.binds == self.receives+1, "UNKNOWN_NO_PENDING")
        accepted = self.pending
        source, command = accepted.source, accepted.command
        need(source is self.current and fresh.id == source.id and
             fresh.tick == source.tick+1 and fresh.previous == command,
             "UNKNOWN_RECEIPT_ECHO")
        delta = fresh.reserve-source.reserve
        need(delta+1 == fresh.amount, "UNKNOWN_RECEIPT_BALANCE")
        region, stock = observed_region(source)
        fresh_region, fresh_stock = observed_region(fresh)
        updated = {k: dict(v) for k, v in self.counts.items()}
        if command == "MOVE":
            if source.tick == 0:
                move_valid = (source.pose == START and source.velocity == REST and
                              (region, stock) == (LEFT, 0) and
                              (fresh.pose, fresh.velocity, fresh.outcome) in (
                                  ((1, 0, 64), PARTIAL, "MOVE_PARTIAL"),
                                  (self.target, MOVING, "MOVED")))
            else:
                move_valid = (source.tick == 1 and source.pose == (1, 0, 64) and
                              source.velocity == PARTIAL and source.outcome == "MOVE_PARTIAL" and
                              region is None and fresh.pose == self.target and
                              fresh.velocity == PARTIAL and fresh.outcome == "MOVE_PARTIAL")
            need(move_valid and fresh_region is None and fresh.amount == 0,
                 "UNKNOWN_MOVE_RETURN")
        elif command == "H":
            need(source.tick in (1, 2) and source.pose == fresh.pose and
                 fresh.velocity == REST and fresh_region is not None and
                 fresh.amount == 0, "UNKNOWN_H_RETURN")
            if source.velocity == REST:
                need(source.tick == 2 and fresh.outcome == "HELD" and
                     (region, stock) == (fresh_region, fresh_stock),
                     "UNKNOWN_HELD_RETURN")
            else:
                need(region is None and fresh.outcome == "BRAKED",
                     "UNKNOWN_BRAKE_RETURN")
        elif command == "COLLECT":
            need(source.tick == 3 and source.pose == fresh.pose and
                 source.velocity == fresh.velocity == REST and region is not None and
                 region == fresh_region and
                 fresh.outcome in ("COLLECT_GRANTED", "NO_STOCK") and
                 fresh.amount == int(fresh.outcome == "COLLECT_GRANTED") and
                 (stock != 0 or fresh.amount == 0),
                 "UNKNOWN_COLLECTION_RETURN")
            if stock is not None and stock > 0:
                grants, denials = updated[region].get(stock, (0, 0))
                updated[region][stock] = (grants+int(fresh.amount == 1),
                                          denials+int(fresh.outcome == "NO_STOCK"))
        else:
            raise ValueError("UNKNOWN_COMMAND")
        # Validate before any state change. Pose-target attainment is separate
        # from true relative MOVE classification, rest and local stock.
        evidence = dict(accepted=accepted, fresh=fresh, command=command,
                        source_region=region, source_stock=stock,
                        fresh_region=fresh_region, fresh_stock=fresh_stock,
                        outcome=fresh.outcome, actual_amount=fresh.amount,
                        net_reserve_delta=delta, position_target=self.target,
                        position_target_met=fresh.pose == self.target,
                        at_rest=fresh.velocity == REST, cause="UNKNOWN")
        self.current, self.pending, self.latest, self.counts = fresh, None, evidence, updated
        self.history.append((accepted, fresh))
        self.receives += 1
        # Exact postcommit hook contract returns None.
