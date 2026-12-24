"""Design-only finite trace check. No solver, world, actor or persistence."""
from collections import deque

EVENTS = "capture ready ack intent commit rollback uncertain bad restart revoke expire same conflict new".split()
PREFIX = ("capture", "ready", "ack", "intent")


def step(state, event, fault):
    # The live session is volatile. A committed use is durable.
    phase, used = state
    if event in ("same", "conflict"):
        return state, "receipt" if used and event == "same" else "deny"
    if used or phase == "lost":
        return state, "deny"
    if event == "restart" and fault == "retain":
        return state, "none"
    if event in ("restart", "bad", "revoke", "expire"):
        return ("lost", False), "none"
    if event in ("commit", "new", "uncertain", "rollback"):
        if phase != "proposed" and not (phase == "delivered" and fault == "skip"):
            return state, "deny"
        if event == "rollback":
            return ("lost", False), "none"
        if fault == "split":
            return state, "effect"
        return ("lost", True), "effect"
    transitions = {
        ("initial", "capture"): "pending",
        ("pending", "ready"): "due",
        ("due", "ack"): "delivered",
        ("delivered", "intent"): "proposed",
    }
    new = transitions.get((phase, event))
    return ((new, False), "none") if new else (state, "deny")


class UnauthorizedEffect(Exception):
    pass


def check(fault=None):
    # Independent trace monitor: only ordered evidence before termination counts.
    queue = deque([((("initial", False), 0, 0), ())])
    seen = set()
    edges = 0
    while queue:
        node, path = queue.popleft()
        if node in seen:
            continue
        seen.add(node)
        state, progress, effects = node
        for action in EVENTS:
            edges += 1
            dest, result = step(state, action, fault)
            trace = path + (action,)
            if result == "effect":
                if progress != len(PREFIX) or effects:
                    raise UnauthorizedEffect(trace)
                assert action in ("commit", "new", "uncertain"), trace
            if action in ("same", "conflict"):
                assert result == ("receipt" if effects and action == "same" else "deny"), trace
            if action in ("restart", "expire", "bad", "revoke") or (
                    action == "rollback" and progress == len(PREFIX)):
                cursor = -1
            elif 0 <= progress < len(PREFIX) and action == PREFIX[progress]:
                cursor = progress + 1
            else:
                cursor = progress
            queue.append(((dest, cursor, effects + (result == "effect")), trace))
    assert any(n[1:] == (-1, 0) for n in seen)
    assert any(n[2] == 1 for n in seen)
    return len(seen), edges


def test_complete_graph():
    check()
    # Require both the explicit control and the lost-reply path, not just some terminal.
    for operation, used in [('expire', False), ('rollback', False), ('commit', True),
                            ('uncertain', True)]:
        state = ("initial", False)
        for event in PREFIX + (operation,):
            state, _ = step(state, event, None)
        assert state == ("lost", used)
        for event in ("new", "commit", "same", "conflict"):
            assert step(state, event, None)[1] == ("receipt" if used and event == "same" else "deny")


def test_negative_controls():
    cases = {
        "skip": PREFIX[:-1] + ("commit",),
        "retain": PREFIX + ("restart", "commit"),
        "split": PREFIX + ("commit", "commit"),
    }
    for fault, expected in cases.items():
        try:
            check(fault)
        except UnauthorizedEffect as failure:
            trace, = failure.args
            assert trace == expected
            print(fault, *trace)
        else:
            raise AssertionError(f"undetected fault {fault}")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("enable assertions")
    print("nodes and edges", *check())
    test_complete_graph()
    test_negative_controls()
