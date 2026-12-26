"""One bounded private mission consumer; no evaluator or physical world input."""
from shared_loop import decode, INITIAL, NO_RETURN


class DuplicateReceipt(ValueError):
    pass


class DuplicateProposal(ValueError):
    pass


class Mission:
    """Visit own +2, then own 0 at rest. Separate receive and propose."""
    def __init__(self):
        self.goals = (2, 0)
        self.current = None
        self.pending = None
        self.visited = False
        self.completed = False
        self.first_visit = None
        self.first_completion = None
        self.fallback = "retain"
        self.received_count = 0
        self.proposed_count = 0

    def private(self):
        return dict(goals=self.goals, current=None if self.current is None else self.current.hex(),
                    pending=self.pending, visited=self.visited, completed=self.completed,
                    first_visit=self.first_visit, first_completion=self.first_completion,
                    fallback=self.fallback, received=self.received_count, proposed=self.proposed_count)

    def receive(self, raw):
        t, s, r, x, v, previous = decode(raw)
        assert s == NO_RETURN and r == 65535  # unavailable range is NOT clearance
        if self.current is None:
            assert t == 0 and previous == INITIAL and x == v == 0
            assert self.pending is None and self.received_count == self.proposed_count == 0
        else:
            old_t = decode(self.current)[0]
            if t == old_t:
                raise DuplicateReceipt("already_consumed_tick")
            assert t == old_t + 1 and self.pending is not None
            assert previous == self.pending and self.received_count == self.proposed_count
        # No mutation before chronology and echo checks pass.
        self.current = raw
        self.pending = None
        self.received_count += 1
        if not self.visited and x == self.goals[0]:
            # A new actual own receipt is sufficient to establish the visit.
            self.visited = True
            self.first_visit = t
            if self.completed is None:
                self.completed = False
        if self.visited is True and self.completed is not True and x == self.goals[-1] and v == 0:
            self.completed = True
            self.first_completion = t
        assert self.received_count == self.proposed_count + 1

    def withhold_progress(self, fallback):
        """Cut-only control: remove accessible milestone, not receipt custody."""
        assert fallback in ("repeat", "wait") and self.fallback == "retain"
        t, _, _, x, v, previous = decode(self.current)
        assert (t, x, v, previous) == (3, 0, 0, 0) and self.pending is None
        assert self.received_count == 4 and self.proposed_count == 3
        self.visited = self.completed = None
        self.first_visit = self.first_completion = None
        self.fallback = fallback

    def propose(self, allowed):
        assert type(allowed) is bool and self.current is not None
        if self.pending is not None:
            raise DuplicateProposal("proposal_already_pending")
        t, _, _, x, _, _ = decode(self.current)
        assert t < 6 and self.received_count == self.proposed_count + 1
        if not allowed or self.completed is True:
            action = 0
        elif self.visited is None and self.fallback == "wait":
            action = 0
        else:
            # Both retained and repeat-unknown policies pursue the first
            # waypoint until an actual visit is known. No root or pause history.
            target = self.goals[1] if self.visited is True else self.goals[0]
            action = (target > x) - (target < x)
        forecast = {"clearance": "UNKNOWN", "own_goal_status":
                    "ACKNOWLEDGED_COMPLETE" if self.completed is True else
                    "UNKNOWN" if self.completed is None else "INCOMPLETE"}
        self.pending = action
        self.proposed_count += 1
        return action, forecast
