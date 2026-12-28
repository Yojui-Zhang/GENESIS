"""Supervisor-only checks for a detached E123 cut. Never give the actors this stream."""
from collections import Counter
from hashlib import sha256
import json

from codec import decode, require


def verify(n, raw, cut_sha, stream, prefix_sha):
    """Both pins come from outside the handoff. Check framing and links, not reachability."""
    require(type(stream) is bytes and 0 < len(stream) <= n.RAW_CAP, "prefix size")
    require(sha256(stream).hexdigest() == prefix_sha, "prefix digest")
    cut = decode(n, raw, cut_sha, prefix_sha)
    require(cut.raw_bytes == len(stream), "stream accounting")
    require(stream.endswith(b"\n") and stream.count(b"\n") == 4*(cut.ledger.tick+1), "framing")
    try:
        _check_rows(n, cut, iter(stream[:-1].split(b"\n")))
    except (KeyError, IndexError, AttributeError, TypeError, StopIteration,
            OverflowError, RecursionError) as exc:
        raise ValueError("invalid prefix") from exc
    return cut


def _check_rows(n, cut, lines):
    def row(kind, tick=None, limit=n.ROW_CAP):
        line = next(lines)
        require(len(line)+1 <= limit, "row size")
        data = json.loads(line)
        require(n.canon(data) == line and data["kind"] == kind, "row")
        if tick is not None:
            require(type(data["tick"]) is int and data["tick"] == tick, "tick")
        return data

    require(row("law")["arm"] == cut.policy, "policy")
    state = row("mount", 0)
    world, ledger = state["world_sha256"], state["ledger_sha256"]
    require(n.digest(state["world"]) == world and n.h(state["ledger"]) == ledger, "mount")
    reasons = Counter()
    for t in range(cut.ledger.tick+1):
        if t:
            pre = row("precommit", t, n.PRE_BOUND)
            result = row("return", t, n.RETURN_BOUND)
            for entry in (pre, result):
                require(entry["source_sha256"] == world and entry["old_ledger_sha256"] == ledger,
                        "parent")
            require(n.hexid(pre["request_sha256"]) and
                    pre["request_sha256"] == result["request_sha256"], "request")
            require(pre["own_sha256"] == state["own_sha256"], "prior receipts")
            require(len(pre["choices"]) == 2 and result["role_patch"] == [], "pair")
            reasons.update(c["reason"] for c in pre["choices"])
            state = result
            world, ledger = state["committed_world_sha256"], state["ledger_sha256"]
            require(n.hexid(world) and n.hexid(ledger) and state["native_return_sha256"] == world,
                    "committed")
        require(len(state["own_sha256"]) == 2, "roster")
        for i, owner in enumerate(n.OWNERS):
            receipt = row("owner_receipt", t, n.OWNER_BOUND if t else n.ROW_CAP)
            own = receipt["own"]
            require(receipt["owner"] == own["owner"] == owner and "pv" not in own and
                    type(own["tick"]) is int and own["tick"] == t and own["alive"] is True, "owner")
            # E123 omits pv on the wire but hashes it as part of Own.
            full = dict(own, pv=state["raw"][i])
            require(n.h(full) == receipt["own_sha256"] == state["own_sha256"][i], "receipt")
            if t == cut.ledger.tick:
                expected = n.Session.owner_row(t, i, cut.own[i], cut.rays[i], cut.local[i], cut.local[i])
                require(n.canon(receipt) == n.canon(expected), "final receipt")
    require(world == n.whash(cut.world) and ledger == n.ledger_hash(cut.ledger), "cut head")
    require(n.canon(state["locations"]) == n.canon(n.locations(cut.ledger)) and
            n.canon(state["raw"]) == n.canon(n.raw(cut.world)), "final state")
    require(reasons == cut.actions, "choice totals")
