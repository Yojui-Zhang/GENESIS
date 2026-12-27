"""E44 exact trusted cut codec, stdlib only; no world/projection import."""
from copy import deepcopy
from hashlib import sha256
import json
import math
import re
import struct

CAP = 16384
SCHEMA = "E44-cold-retask-v1"
WIRE = struct.Struct(">BBHhhb")
PREFIX = dict(solver_calls=2, world_commits=2, advance_invocations=2,
              precommit=4, select=4, mount=2, init_projection=2,
              fresh_projection=4, proposal_consumptions=4,
              terminal_consumptions=0, yield_count=1, resume_count=0,
              finish_count=0, retask=1)
FINAL = dict(solver_calls=5, world_commits=5, advance_invocations=5,
             precommit=10, select=10, mount=2, init_projection=2,
             fresh_projection=10, proposal_consumptions=10,
             terminal_consumptions=2, yield_count=1, resume_count=1,
             finish_count=1, retask=1)


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def unique(pairs):
    d = {}
    for k, v in pairs:
        require(k not in d, "DUPLICATE_KEY")
        d[k] = v
    return d


def bad_constant(_):
    raise ValueError("NONFINITE")


def shape(x, depth=0):
    require(depth <= 12, "DEPTH")
    t = type(x)
    if t is dict:
        require(len(x) <= 64 and all(type(k) is str and k.isascii() and
                                    0 < len(k) <= 128 for k in x), "DICT_WIDTH")
        for v in x.values():
            shape(v, depth + 1)
    elif t is list:
        require(len(x) <= 64, "LIST_WIDTH")
        for v in x:
            shape(v, depth + 1)
    elif t is str:
        require(x.isascii() and len(x) <= CAP, "STRING")
    elif t is int:
        require(abs(x) <= 2**63-1, "INTEGER")
    elif t is float:
        require(math.isfinite(x), "NONFINITE")
    else:
        require(t is bool or x is None, "TYPE")


def canonical(x):
    shape(x)
    return json.dumps(x, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=True, allow_nan=False).encode("ascii")


def parse(raw):
    require(type(raw) is bytes and 0 < len(raw) <= CAP and raw.isascii(), "SIZE")
    # Admission cap is also the hard parsing limit. Reject deeply nested
    # hostile input as invalid even if json's recursion guard fires first.
    try:
        x = json.loads(raw.decode("ascii"), object_pairs_hook=unique,
                       parse_constant=bad_constant)
    except (RecursionError, UnicodeError) as err:
        raise ValueError("JSON_STRUCTURE") from err
    shape(x)
    return x


def keys(x, expected):
    return type(x) is dict and set(x) == set(expected.split())


def int_eq(x, y):
    return type(x) is int and x == y


def vector_eq(x, y):
    return (type(x) is list and len(x) == len(y) and
            all(type(a) in (int, float) and a == b for a,b in zip(x,y,strict=True)))


def wire(x):
    require(type(x) is str and re.fullmatch("[0-9a-f]{18}", x) is not None, "WIRE")
    return WIRE.unpack(bytes.fromhex(x))


def decode(raw, digest):
    require(type(digest) is str and re.fullmatch("[0-9a-f]{64}", digest) is not None,
            "DIGEST_FORMAT")
    require(type(raw) is bytes and 0 < len(raw) <= CAP and sha256(raw).hexdigest() == digest,
            "DIGEST")
    x = parse(raw)
    require(canonical(x) == raw, "CANONICAL")
    require(keys(x,"schema phase total tick world_json queued private counts solver_and_projection_ns retask"), "SCHEMA")
    require(x["schema"] == SCHEMA and int_eq(x["tick"],2) and int_eq(x["total"],5), "COORDINATE")
    require(x["phase"] == "PAUSED", "PHASE")
    count = x["counts"]
    require(type(count) is dict and count.keys() == PREFIX.keys() and
            all(type(n) is int and 0 <= n <= 12 for n in count.values()), "COUNTS")
    require(count["retask"] == 1, "RETask_COUNT")
    require(count == PREFIX, "COUNTS")
    require(type(x["solver_and_projection_ns"]) is int and
            0 < x["solver_and_projection_ns"] <= 24_000_000_000, "TIME")
    event = x["retask"]
    require(keys(event,"tick prior next cursor") and int_eq(event["tick"],2)
            and int_eq(event["cursor"],1) and type(event["prior"]) is list
            and type(event["next"]) is list and
            all(type(v) is int for v in event["prior"] + event["next"])
            and event["prior"] == [2,8] and event["next"] == [2,0], "RETask_EVENT")
    require(type(x["queued"]) is list and len(x["queued"]) == 2, "QUEUE")
    q = [wire(v) for v in x["queued"]]
    require(all(v[0] == 2 for v in q), "QUEUED_TICK")
    private = x["private"]
    require(type(private) is list and len(private) == 2, "PRIVATE")
    for i,p in enumerate(private):
        require(keys(p,"port kind goals cursor last last_action"), "PRIVATE_SCHEMA")
        require(p["port"] == ("A","B")[i] and p["kind"] == ("follow","waypoint")[i],
                "OWNER")
        goals = p["goals"]
        require(type(goals) is list and all(type(v) is int for v in goals) and
                goals == ([0] if i == 0 else event["next"]), "GOAL_EVENT")
        require(int_eq(p["cursor"],i), "CURSOR")
        require(int_eq(p["last_action"],i), "LAST_ACTION")
        last = wire(p["last"])
        require(last == ((1,1,12,0,0,0) if i == 0 else (1,2,65535,2,64,1)),
                "LAST_SOURCE")
        require(p["last"] != x["queued"][i] and q[i][-1] == p["last_action"],
                "SOURCE_ECHO")
    encoded = x["world_json"]
    require(type(encoded) is str and encoded.isascii(), "WORLD_JSON")
    w = parse(encoded.encode("ascii"))
    require(keys(w,"version definitions objects environment lights camera dt"), "WORLD_SCHEMA")
    require(int_eq(w["version"],2) and type(w["dt"]) in (float,int) and
            w["dt"] == 1/32, "WORLD_TIME")
    objs = w["objects"]
    require(type(objs) is list and len(objs) == 2, "WORLD_OBJECTS")
    # The existing admitted scenario has exactly these physical coordinates
    # at cut2. Compare to actual saved world values, never re-observe or
    # derive a replacement wire from them for either owner.
    for i,o in enumerate(objs):
        require(type(o) is dict and o.get("id") == ("A","B")[i], "WORLD_OWNER")
        require(vector_eq(o.get("position"),((0,0,1),(22/64,0,1))[i]) and
                vector_eq(o.get("velocity"),((0,0,0),(1,0,0))[i]), "WORLD_PHYSICS")
    a,b = objs
    actual = tuple(round(v*64) for v in
                   (a["position"][0],b["position"][0],a["velocity"][0],b["velocity"][0]))
    require(q == [(2,1,actual[1]-actual[0]-8,actual[0],actual[2],0),
                  (2,2,65535,actual[1]-18,actual[3],1)], "QUEUED_PHYSICAL")
    return x


def rejected_copies(raw, digest):
    original = decode(raw, digest)
    cases = (
        ("stale_B_target","GOAL_EVENT", lambda x: x["private"][1].__setitem__("goals",[2,8])),
        ("wrong_phase","PHASE",lambda x: x.__setitem__("phase","CLOSED")),
        ("wrong_queued_tick","QUEUED_TICK",lambda x: x["queued"].__setitem__(0,"01"+x["queued"][0][2:])),
        ("wrong_cursor","CURSOR",lambda x: x["private"][1].__setitem__("cursor",0)),
        ("duplicate_retask","RETask_COUNT",lambda x: x["counts"].__setitem__("retask",2)),
        ("wrong_queued_physical","QUEUED_PHYSICAL",
         lambda x: x["queued"].__setitem__(1, WIRE.pack(2,2,65535,3,64,1).hex())),
    )
    for label, reason, mutate in cases:
        candidate = deepcopy(original)
        mutate(candidate)
        changed = canonical(candidate)
        h = sha256(changed).hexdigest()
        require(changed != raw and h != digest, "NEGATIVE_IDENTITY")
        try:
            decode(changed, h)
        except ValueError as err:
            require(str(err) == reason, "WRONG_REJECTION")
        else:
            raise AssertionError("negative accepted")
        require(canonical(original) == raw and sha256(raw).hexdigest() == digest,
                "ORIGINAL_CHANGED")
        yield dict(case=label,rejection=reason,mutated_sha256=h,
                   before_projection=True, original_unchanged=True)
