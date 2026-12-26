"""Private, calibrated finite-horizon policy; no project/evaluator imports."""
from typing import NamedTuple

STATION = (9, 0, 64)
ACTIONS = ("H", "M", "C")


class Own(NamedTuple):
    tick: int
    remaining: int
    pose_q: tuple
    velocity_q: tuple
    tip_center_q: tuple
    tip_half_q: tuple
    tip_rotation: tuple
    tip_contains_station: bool
    reserve: int
    alive: bool
    public_stock: int
    previous_intent: str
    collection_receipt: str
    amount: int


class Calibration(NamedTuple):
    offset_q: tuple
    half_q: tuple
    rotation: tuple


def inside(center, half, rotation):
    delta = tuple(a - b for a, b in zip(STATION, center))
    local = tuple(sum(delta[i] * rotation[i][j] for i in range(3)) for j in range(3))
    return all(abs(a) <= b for a, b in zip(local, half))


def calibrate(p):
    assert p.tick == 0 and p.previous_intent == "INIT"
    return Calibration(tuple(c - x for c, x in zip(p.tip_center_q, p.pose_q)), p.tip_half_q, p.tip_rotation)


def reachable(x, cal):
    center = tuple(a + b for a, b in zip((x, 0, 64), cal.offset_q))
    return inside(center, cal.half_q, cal.rotation)


def check(p, cal):
    assert p.alive and p.reserve > 0 and p.remaining == 5-p.tick and 1 <= p.remaining <= 5
    assert p.pose_q[0] in (0, 4) and p.pose_q[1:] == (0, 64)
    assert p.velocity_q[0] in (0, 128) and p.velocity_q[1:] == (0, 0)
    assert p.tip_center_q == tuple(a+b for a,b in zip(p.pose_q, cal.offset_q))
    assert p.tip_half_q == cal.half_q and p.tip_rotation == cal.rotation
    assert reachable(p.pose_q[0], cal) == p.tip_contains_station
    assert type(p.public_stock) is int and 0 <= p.public_stock <= 2


def next_branch(state, action, cal):
    e, x, v, stock = state
    if action == "M" and (x, v) != (0, 0):
        return None
    if action == "C" and (v != 0 or not reachable(x, cal)):
        return None
    desired = 128 if action == "M" else 0
    nv = v + max(-128, min(128, desired-v))
    dx = nv // 32
    assert nv % 32 == 0 and dx in (0, 4)
    nx = x + dx
    assert nx in (0, 4)
    if action == "C":
        assert nx == x and nv == 0 and reachable(nx, cal)
    cost = 1+int(dx != 0)
    if e < cost:
        return None
    ne = e-cost
    if ne == 0:
        return None, (0, 0, -dx, -int(action == "C"))
    if action == "C" and stock > 0:
        ne += 1
        stock -= 1
    return (ne, nx, nv, stock), (0, 1, -dx, -int(action == "C"))


def values(n, state, cal):
    assert 1 <= n <= 5
    scores = {}
    for a in ACTIONS:
        branch = next_branch(state, a, cal)
        if branch is None:
            continue
        child, local = branch
        if child is None:
            scores[a] = local
        else:
            future = (1, 0, 0, 0) if n == 1 else max(values(n-1, child, cal).values())
            scores[a] = tuple(x+y for x,y in zip(local,future))
    assert scores
    return scores


def choose(p, cal):
    check(p, cal)
    scores = values(p.remaining, (p.reserve, p.pose_q[0], p.velocity_q[0], p.public_stock), cal)
    # Insertion order H,M,C; first maximizer wins ties.
    return max(scores, key=scores.get), scores


def comparator(p, cal):
    """Closed-form counterpart within this admitted E<=5, H<=5, stock<=2 family."""
    check(p, cal)
    e, n, stock = p.reserve, p.remaining, p.public_stock
    x, v = p.pose_q[0], p.velocity_q[0]
    assert e <= 5
    if v != 0:
        return "H"  # mandatory brake
    if p.tip_contains_station:
        # Defer a useful grant until one more uncollected debit would prevent
        # the following debit+grant. More stock cannot be useful if E>n.
        return "C" if e == 2 and e <= n and stock > 0 else "H"
    if x == 0 and reachable(4, cal):
        need = n+2-e  # one extra movement debit and final reserve >=1
        # Within E<=5 and horizon<=5, first collection after M,H requires E>=5.
        # If stock<=1 moving cannot increase lived ticks even when survival fails.
        if e <= n and e >= 5 and 1 <= need <= min(stock, n-2):
            return "M"
    return "H"
