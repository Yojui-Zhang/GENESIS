"""Finite private data records; no evaluator/world imports or executable inheritance."""
from typing import NamedTuple


class Own(NamedTuple):
    tick: int
    remaining: int
    pose_q: tuple
    velocity_q: tuple
    own_ray_q: int | None
    reserve: int
    previous_intent: str
    own_outcome: str
    contribution: int


class Individual:
    def __init__(self, identity, role):
        assert role in ("parent", "child")
        self.identity = identity
        self.role = role
        self.history = []

    def mount(self, p):
        assert not self.history and p.previous_intent == p.own_outcome == "INIT"
        assert p.tick == (0 if self.role == "parent" else 1)
        self.check(p)
        self.history.append(p)

    def check(self, p):
        assert p.remaining == 3-p.tick and 0 <= p.tick <= 3 and p.reserve > 0
        assert p.velocity_q == (0,0,0)
        assert (p.own_ray_q is None) == (self.role == "child")
        if p.own_ray_q is not None:
            assert type(p.own_ray_q) is int and p.own_ray_q >= 8

    def propose(self):
        p = self.history[-1]
        assert p.remaining > 0
        if self.role == "child":
            # A declared survival-only objective: hypothetical costly movement scores
            # less residual budget. No actual movement is executed or evaluated.
            h, m = p.reserve-p.remaining, p.reserve-p.remaining-1
            values = {"H": (int(h>0), h), "HYPOTHETICAL_M": (int(m>0), m)}
            assert max(values,key=values.get) == "H"
            return "H", {"forecast":"NO_OWN_BIRTH_REQUEST", "hypothetical_budget_values":values}
        eligible = p.tick == 0 and p.reserve >= p.remaining+3+1 and 0 <= p.own_ray_q-8 <= 8
        return ("BIRTH", {"forecast":"UNKNOWN_IF_RECIPROCATED"}) if eligible else (
            "H", {"forecast":"NO_OWN_BIRTH_REQUEST"})

    def receive(self, p, previous):
        self.check(p)
        assert self.history and p.tick == self.history[-1].tick+1 and p.previous_intent == previous
        self.history.append(p)
