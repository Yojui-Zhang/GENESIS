"""Host-only F2 raw framing and equality; neither old nor new actors imported."""
from hashlib import sha256
import json


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=True, allow_nan=False).encode("ascii")


def hashval(value):
    return sha256(canonical(value)).hexdigest()


def hexid(value):
    return isinstance(value, str) and len(value) == 64 and all(c in "0123456789abcdef" for c in value)


def lines(data):
    require(type(data) is bytes and 0 < len(data) <= 450000 and data.endswith(b"\n"),
            "stream framing/cap")
    return data[:-1].split(b"\n")


def row(data, kind, tick=None, bound=8192):
    require(0 < len(data)+1 <= bound, "row cap")
    obj = json.loads(data)
    require(isinstance(obj, dict) and canonical(obj) == data and obj["kind"] == kind,
            "original canonical row")
    if tick is not None:
        require(type(obj["tick"]) is int and obj["tick"] == tick, "row tick")
    return obj


def owners(state, a, b, tick):
    for i, (name, data) in enumerate(zip(("A", "B"), (a, b), strict=True)):
        rec = row(data, "owner_receipt", tick, bound=4096 if tick else 8192)
        own = rec["own"]
        require(rec["owner"] == own["owner"] == name and own["alive"] is True
                and type(own["tick"]) is int and own["tick"] == tick and "pv" not in own,
                "live owner receipt")
        require(hashval(dict(own, pv=state["raw"][i])) == rec["own_sha256"]
                == state["own_sha256"][i], "own binding")
        require(own["due_in"] == (4, 3)[i]-(tick % (4, 3)[i]), "own deadline")


def step(rows, tick, world, ledger, prior):
    p = row(rows[0], "precommit", tick, 4096)
    r = row(rows[1], "return", tick)
    for entry in (p, r):
        require(entry["source_sha256"] == world and entry["old_ledger_sha256"] == ledger,
                "parent state")
    require(p["request_sha256"] == r["request_sha256"] and hexid(p["request_sha256"])
            and p["own_sha256"] == prior["own_sha256"] and len(p["choices"]) == 2
            and p["active"] == r["active_at_start"] == [True, True], "precommit binding")
    require(r["role_patch"] == [] and r["locations"]["retired"] == [None, None]
            and r["native_return_sha256"] == r["committed_world_sha256"]
            and hexid(r["committed_world_sha256"]) and hexid(r["ledger_sha256"]), "live commit")
    owners(r, rows[2], rows[3], tick)
    return r


def validate_prefix(prefix, tick, meter):
    require(type(tick) is int and 0 < tick <= 14 and tick+4 <= 18
            and type(meter) is int and meter == len(prefix), "prefix cut/meter")
    rows = lines(prefix)
    require(len(rows) == 4*(tick+1), "prefix row count")
    require(row(rows[0], "law")["arm"] == "W", "W only")
    state = row(rows[1], "mount", 0)
    require(state["ledger"]["pending"] is None and state["ledger"]["retired"] == [None, None],
            "new mount")
    owners(state, rows[2], rows[3], 0)
    world, ledger = state["world_sha256"], state["ledger_sha256"]
    for t in range(1, tick+1):
        state = step(rows[4*t:4*t+4], t, world, ledger, state)
        pending = state["locations"]["pending"]
        require((pending is not None) == (t == tick), "first live pending")
        require(not any(event[0] == "RELEASE" for event in state["environment_events"]),
                "premature release")
        world, ledger = state["committed_world_sha256"], state["ledger_sha256"]
    pending = state["locations"]["pending"]
    require(len(pending) == 3 and hexid(pending[0]) and pending[1] == tick+1
            and len(pending[2]) == len(set(pending[2])) == 2, "pending lineage")
    require(any(event[0] == "PROCESS2" and event[1][0] == pending[0]
                and event[1][1] == tick and event[2] == tick+1
                for event in state["environment_events"]), "actual process")
    return {"tick": tick, "meter": meter, "prefix_sha": sha256(prefix).hexdigest(),
            "world": world, "ledger": ledger, "head": state, "pending": pending}


def suffix_step(base, data, k, prior, world, ledger, meter):
    rows = lines(data)
    require(len(rows) == 5, "step framing")
    tick = base["tick"]
    t = tick+k+1
    frame = rows[:4]
    state = step(frame, t, world, ledger, prior)
    meter += sum(len(line)+1 for line in frame)
    require(meter <= 448976, "raw meter cap")
    events = state["environment_events"]
    pending = base["pending"]
    if k == 0:
        require(len(events) == 1 and events[0][0] == "RELEASE",
                "actual release missing")
        release = events[0][1]
        require(hexid(release[0]) and release[1:] == [pending[0], t, pending[2]]
                and state["locations"]["pending"] is None, "release lineage")
        require(state["locations"]["available"][2][-2:] == pending[2], "released C FIFO")
        for grant in state["grant_events"]:
            if grant[-1] is not None:
                require(grant[-1][4] not in pending[2], "same-cut grant of released token")
    else:
        require(not events and state["locations"]["pending"] is None,
                "post-release world")
    mark = rows[4].decode("ascii").split(" ")
    require(len(mark) == 5 and mark[0] == "@STATE" and mark[1] == str(t)
            and hexid(mark[2]) and mark[3] == str(meter) and mark[4] == str(tick+1),
            "state digest/meter/release marker")
    return {"state_sha": mark[2], "head": state, "meter": meter,
            "world": state["committed_world_sha256"], "ledger": state["ledger_sha256"]}


def compare_step(prefix, direct_first, restored_first):
    """Mandatory first-step check before admitting either second step."""
    require(direct_first == restored_first, "first suffix bytes differ")
    tick = len(lines(prefix))//4-1
    base = validate_prefix(prefix, tick, len(prefix))
    return suffix_step(base, direct_first, 0, base["head"], base["world"],
                       base["ledger"], len(prefix))


def compare(prefix, direct, restored):
    require(direct == restored, "suffix bytes differ")
    tick = len(lines(prefix))//4-1
    base = validate_prefix(prefix, tick, len(prefix))
    rows = lines(direct)
    require(len(rows) == 11 and rows[-1] == b"@DONE 2", "suffix framing")
    first = suffix_step(base, b"\n".join(rows[:5])+b"\n", 0, base["head"],
                        base["world"], base["ledger"], len(prefix))
    second = suffix_step(base, b"\n".join(rows[5:10])+b"\n", 1, first["head"],
                         first["world"], first["ledger"], first["meter"])
    return {"cut": tick, "release_tick": tick+1, "last_tick": tick+2,
            "actual_steps": tick+4, "prefix_bytes": len(prefix), "trajectory_bytes": second["meter"],
            "suffix_sha": sha256(direct).hexdigest(),
            "state_sha": [first["state_sha"], second["state_sha"]],
            "world": second["world"], "ledger": second["ledger"]}
