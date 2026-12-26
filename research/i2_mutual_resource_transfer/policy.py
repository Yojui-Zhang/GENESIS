"""Private actor input and deterministic survival policy. No world/ledger import."""
from typing import NamedTuple


class Own(NamedTuple):
    tick: int
    remaining: int
    pose_q: tuple
    velocity_q: tuple
    ray_q: int
    reserve_xy: tuple
    alive: bool
    previous_intent: str
    own_exchange: str
    gave_xy: tuple
    received_xy: tuple


def propose(p):
    assert p.alive and p.remaining == 2 - p.tick and p.remaining in (1, 2)
    n = p.remaining
    x, y = p.reserve_xy
    if x >= n and y >= n and x + y > 2*n:
        return "H"
    if 0 <= p.ray_q - 8 <= 8:
        if x < n <= y and y >= 2:
            return "Y_FOR_X"
        if y < n <= x and x >= 2:
            return "X_FOR_Y"
    return "H"


def forecast(p, intent):
    # Willingness never observed at precommit. A diagnostic may contradict local reach.
    if intent == "H":
        return "NO_OWN_OFFER"
    if not 0 <= p.ray_q - 8 <= 8:
        return "OUT_OF_RANGE"
    return "UNKNOWN_IF_RECIPROCATED"
