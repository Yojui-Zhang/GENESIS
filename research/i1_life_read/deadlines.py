"""Audit actual E123 private choice opportunities. Never execute an archived world."""
from hashlib import sha256
import json
import subprocess

REV = "2911d7397f338639f18eeb0fe9bf3d5ce64cc4dc"
LOGS = dict(C="ae4b80345a2a47d011f4e28337865acd56129b3dee5703fa63ce51c45555df92",
            W="b4dc54af75ae4a04a130483f0d23b9c3ed0340ed0130203b0712f225cf0dff04")


def digest(obj):
    return sha256(json.dumps(obj, sort_keys=True, separators=(",", ":"),
                             allow_nan=False).encode()).hexdigest()


def read(arm):
    path = f"research/rd01/deadline_local_recheck/originals/batch/{arm}/actual.log"
    raw = subprocess.check_output(["git", "show", f"{REV}:{path}"])
    assert sha256(raw).hexdigest() == LOGS[arm]
    traces = {"A": [], "B": []}
    tick, pending, packets = -1, None, {}
    for line in raw.splitlines():
        if not line.startswith(b"{"):
            continue
        r = json.loads(line)
        kind = r["kind"]
        if kind == "law":
            assert r["arm"] == arm and r["cadence_owner_order"] == ["A", "B"]
            assert r["cadence"] == [4, 3]
        elif kind == "precommit":
            assert pending is None and r["tick"] == tick+1
            for i, owner in enumerate(traces):
                p = packets[owner]
                assert p["alive"] and p["tick"] == tick and r["active"][i]
                assert digest(p) == r["own_sha256"][i]
            pending = r
        elif kind in ("mount", "return"):
            tick += 1
            assert tick == r["tick"]
            if tick:
                assert pending is not None and pending["request_sha256"] == r["request_sha256"]
                assert pending["source_sha256"] == r["source_sha256"]
            frame, prior, issued = r, packets, pending
            packets, pending = {}, None
        elif kind == "owner_receipt":
            owner = r["owner"]
            i = ("A", "B").index(owner)
            assert owner not in packets and r["tick"] == tick and pending is None
            p = dict(r["own"], pv=frame["raw"][i])
            assert p["owner"] == owner and p["tick"] == tick
            assert digest(p) == r["own_sha256"] == frame["own_sha256"][i]
            packets[owner] = p
            if tick:
                choice = issued["choices"][i]
                assert p["previous"] == choice["action"]
                traces[owner].append((prior[owner], (choice["action"], choice["direction"]), p))
    assert pending is None and tick == {"C": 12, "W": 16}[arm]
    assert all(len(t) == tick for t in traces.values())
    return traces


def contrast(p):
    """Exact region where the E123 stationary recheck and movement proposals differ."""
    if any(map(float.fromhex, p["pv"][3:])):
        return None
    reserve, due = p["reserve"], p["due_in"]
    if not ((reserve == 1 and due == 1) or (reserve == 0 and 1 < due <= 3)):
        return None
    channels = p["channels"]
    assert p["cap"] == 2 and [c["direction"] for c in channels] == list("NESW")
    if any(c["status"] == "AVAILABLE" for c in channels):
        return None
    if not any(c["status"] == "EMPTY" and c["stock"] == 0 for c in channels):
        return None

    def distance(ray):
        return float("inf") if ray == "NO_RETURN" else float.fromhex(ray)

    clear = [c for c in channels if all(x == "NO_RETURN" or 12/64 < distance(x) <= 1
                                      for x in c["rays"])]
    if clear:
        d = min(clear, key=lambda c: distance(c["rays"][1]))["direction"]
        return {"C": (d, d), "W": ("H", None)}
    return None


def audit(runs, owner):
    results = {}
    for arm, trace in runs.items():
        prefix = []
        for p, action, after in trace[owner]:
            prefix.append(digest(p))
            options = contrast(p)
            if options:
                assert action == options[arm]
                step = after["tick"]
                # Only actual owner outcomes. Trace index zero corresponds to step one.
                future = trace[owner][step-1:]
                dues = [(q["tick"], q["maintenance"]) for _, _, q in future
                        if q["maintenance"] != "NOT_DUE"][:2]
                due = p["tick"] + p["due_in"]
                assert not dues or dues[0][0] == due
                results.setdefault(tuple(prefix), {})[arm] = dict(
                    step=step, action=action, next_action=len(future) > 1,
                    dues=dues, grants=[q["tick"] for _, _, q in future
                                       if q["grant"] == "GRANTED"
                                       and q["tick"] <= due + {"A": 4, "B": 3}[owner]])
            prefix.append(action)
    return list(results.values())


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("validation required")
    runs = {arm: read(arm) for arm in LOGS}
    print(json.dumps({owner: audit(runs, owner) for owner in "AB"}, indent=2))
