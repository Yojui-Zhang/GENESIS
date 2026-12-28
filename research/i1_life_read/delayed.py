"""Test necessity of older information, without executing a world."""
from itertools import product

import audit
import pairs


def presses():
    # Given PRESS times only. Ignore evaluator relay state and policy reasons.
    a = pairs.read(121)[0, "A"]
    assert len(a) == 48
    expected = 1
    for step, (_, (action, target), _) in enumerate(a, 1):
        if action == 5:
            assert target in (1, 2)
            yield step, target, expected
            expected = 3 - target


def eligible(p, old):
    if old is None:
        return None
    assert old["tick"] + 1 == p["tick"] and old["owner"] == p["owner"]
    vx, vy, vz = map(float.fromhex, p["pv"][3:])
    assert vz == 0 and vx * vy == 0
    if (not (vx or vy) or p["reserve"] == p["cap"]
            or (p["due_in"] == 1 and p["reserve"] == 0)):
        return None
    for now, before in zip(p["channels"], old["channels"], strict=True):
        d = now["direction"]
        assert d == before["direction"] and d in ("N", "E", "S", "W")
        parallel = vy if d in ("N", "S") else vx
        if not parallel and 8 < audit.key(now) <= 12 and not 8 < audit.key(before) <= 12:
            return d
    return None


def queries():
    previous = {}
    for p, choice in audit.observations():
        who = p["owner"]
        prediction = eligible(p, previous.get(who))
        actual = (choice["direction"] if choice["reason"] == "ACTIVE_NEW_PERPENDICULAR_QUERY"
                  else None)
        yield who, p["tick"] + 1, actual, prediction
        previous[who] = p


def latch_cases():
    # One direction. Entry latch implies previous near. A tie can suppress
    # a query but cannot set a latch when the current channel isn't near.
    for prev, latch, near, ready in product((False, True), repeat=4):
        if latch and not prev:
            continue
        carried = latch and near
        adjacent = ready and near and not prev
        gated = adjacent and not carried
        assert not (carried or gated) or near
        yield adjacent, gated


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("validation required")
    keys, sides, cases = list(presses()), list(queries()), list(latch_cases())
    assert (len(keys), len(sides), len(cases)) == (3, 41, 12)
    print("E121 (step, actual, alternate)", keys)
    print("E126 actual or predicted", [r for r in sides if any(r[-2:])])
    for name, rows in (("PRESS", keys), ("query", sides), ("flag", cases)):
        print(name, len(rows), "differences", [r for r in rows if r[-2] != r[-1]])
