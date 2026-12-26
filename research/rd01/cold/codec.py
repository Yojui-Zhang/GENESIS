"""Closed, project-free RD01-C01 data admission. No actor code is imported."""
import hashlib
import json
import math
import struct

CAP = 32768
ARCHIVE_SIZE = 60035
ARCHIVE_SHA = "6ad3718e6aca53fc591362729fc366b652f45a2931824a2c09824163ca30cf64"
ARCHIVE_COMMIT = "d19c4f40a33cfd8a61e9e5bf43810cf6837284fe"
WORLD_SIZE = 2659
WORLD_SHA = "22683603e59b4dc94e2faa735d7c12d291db1c2eb866299b79e0c4d086d7b5dd"
SCHEMA = "RD01-C01-cut-v1"
ROOTS = ("P", "Q")
WIRE = struct.Struct(">BBHhhb")


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def canonical(data):
    return json.dumps(data, ensure_ascii=True, sort_keys=True,
                      separators=(",", ":"), allow_nan=False).encode("ascii")


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def pairs(items):
    out = {}
    for k, v in items:
        need(k not in out, "REJECT_DUPLICATE_KEY")
        out[k] = v
    return out


def bad_constant(_):
    raise ValueError("REJECT_NONFINITE")


def parse(raw):
    return json.loads(raw.decode("utf-8", "strict"), object_pairs_hook=pairs,
                      parse_constant=bad_constant)


def keys(data, expected, reason="REJECT_SCHEMA"):
    need(type(data) is dict and set(data) == set(expected.split()), reason)


def int_is(value, expected):
    return type(value) is int and value == expected


def int_vec(value, expected):
    return (type(value) is list and len(value) == len(expected)
            and all(int_is(v, w) for v, w in zip(value, expected)))


def safe_tree(value, depth=0):
    need(depth <= 24, "REJECT_SCHEMA")
    if type(value) is dict:
        need(len(value) <= 64, "REJECT_SCHEMA")
        for k, v in value.items():
            need(type(k) is str and len(k) <= 128, "REJECT_SCHEMA")
            safe_tree(v, depth+1)
    elif type(value) is list:
        need(len(value) <= 64, "REJECT_SCHEMA")
        for v in value:
            safe_tree(v, depth+1)
    elif type(value) is str:
        need(len(value) <= 4096, "REJECT_SCHEMA")
    elif type(value) is int:
        need(abs(value) <= (1 << 53), "REJECT_SCHEMA")
    elif type(value) is float:
        need(math.isfinite(value), "REJECT_NONFINITE")
    else:
        need(value is None or type(value) is bool, "REJECT_SCHEMA")


def unpack(hexwire, port, tick):
    need(type(hexwire) is str and len(hexwire) == 18
         and all(c in "0123456789abcdef" for c in hexwire), "REJECT_W9")
    t, s, r, x, v, prev = WIRE.unpack(bytes.fromhex(hexwire))
    need(t == tick and (s == 1 and 0 < r <= 64 if port == "A"
                        else s == 2 and r == 65535), "REJECT_W9")
    need((prev == -128 if tick == 0 else
          prev in ((0, 2) if port == "A" else (-1, 0, 1)))
         and -16 <= x <= 16 and -128 <= v <= 128, "REJECT_W9")
    return t, s, r, x, v, prev


def milestone(decoded_own):
    """Reduce only the individual's already delivered own x/v receipts."""
    visit = complete = None
    for t, _, _, x, v, _ in decoded_own:
        if visit is None and x == 2:
            visit = t
        if visit is not None and complete is None and x == v == 0:
            complete = t
    return dict(visited=visit is not None, completed=complete is not None,
                first_visit=visit, first_completion=complete)


def check_world(record, cut_a, cut_b):
    world_json = record["world_json"]
    need(type(world_json) is str, "REJECT_WORLD")
    raw = world_json.encode("utf-8")
    need(len(raw) == WORLD_SIZE and record["world_sha256"] == WORLD_SHA
         and sha(raw) == WORLD_SHA, "REJECT_WORLD")
    world = parse(raw)
    safe_tree(world)
    keys(world, "version definitions objects environment lights camera dt",
         "REJECT_WORLD")
    need(int_is(world["version"], 2) and type(world["dt"]) is float
         and world["dt"] == 1/32, "REJECT_WORLD")
    keys(world["definitions"], "box", "REJECT_WORLD")
    need(type(world["objects"]) is list and len(world["objects"]) == 2,
         "REJECT_WORLD")
    for body, locator, origin, packet in zip(world["objects"], ("A", "B"),
                                               (0, 18), (cut_a, cut_b)):
        keys(body, "id kind position rotation scale velocity angular_velocity mass dynamic restitution friction material part_materials motors emotion motion motion_start motion_loop drive_acceleration agent morph_weights",
             "REJECT_WORLD")
        need(body["id"] == locator and body["kind"] == "box"
             and body["dynamic"] is True, "REJECT_WORLD")
        # Validate actual owner-relative receipt at the parked cut; no observer.
        for field, target in (("position", (origin+packet[3], 0, 64)),
                              ("velocity", (packet[4], 0, 0))):
            vec = body[field]
            need(type(vec) is list and len(vec) == 3 and
                 all(type(v) in (int, float) and v*64 == x
                     for v, x in zip(vec, target)), "REJECT_WORLD")
        # Polling the archived stationary state must not generate a new command.
        need(body["motion_start"] == 2/32 and type(body["motion"]) is list
             and len(body["motion"]) == 1 and body["motion"][0]["velocity"] == [0., 0., 0.]
             and packet[5] == 0, "REJECT_WORLD")


def check_root(record, locator):
    keys(record, "locator world_json world_sha256 A_prefix B_prefix A_private B_private")
    need(record["locator"] == locator, "REJECT_SCHEMA")
    prefix = {}
    for port in ("A", "B"):
        raw = record[port+"_prefix"]
        need(type(raw) is list and len(raw) == 4, "REJECT_W9")
        prefix[port] = [unpack(w, port, t) for t, w in enumerate(raw)]
    a, b = prefix["A"], prefix["B"]
    need(a[0][3:5] == b[0][3:5] == (0, 0), "REJECT_W9")
    for t in range(4):
        need(a[t][3:5] == (0, 0) and a[t][2] == 18+b[t][3]-8
             and b[t][3] in (0, 2), "REJECT_W9")
        if t:
            # In this frozen no-contact prefix, previous command echoes explain
            # realized own movement. Host also verifies the actual precommits.
            need(a[t][5] == 0 and b[t][3] == b[t-1][3]+2*b[t][5]
                 and b[t][4] == 64*b[t][5], "REJECT_W9")
    need(a[3] == (3, 1, 10, 0, 0, 0)
         and b[3] == (3, 2, 65535, 0, 0, 0), "REJECT_W9")
    pa, pb = record["A_private"], record["B_private"]
    keys(pa, "goals cursor last last_action", "REJECT_PHASE_A")
    need(int_vec(pa["goals"], (0,)) and int_is(pa["cursor"], 0)
         and pa["last"] == record["A_prefix"][2]
         and int_is(pa["last_action"], a[3][5]), "REJECT_PHASE_A")
    keys(pb, "goals current pending visited completed first_visit first_completion fallback received proposed",
         "REJECT_PHASE_B")
    need(int_vec(pb["goals"], (2, 0)) and pb["current"] == record["B_prefix"][3]
         and pb["pending"] is None and pb["fallback"] == "retain"
         and int_is(pb["received"], 4) and int_is(pb["proposed"], 3),
         "REJECT_PHASE_B")
    derived = milestone(b)
    for k, expected in derived.items():
        need(type(pb[k]) is type(expected) and pb[k] == expected, "REJECT_MILESTONE")
    need((derived["first_visit"], derived["first_completion"]) ==
         ((1, 3) if locator == "P" else (None, None)), "REJECT_MILESTONE")
    check_world(record, a[3], b[3])


def decode(raw, digest):
    need(type(raw) is bytes and 0 < len(raw) <= CAP
         and type(digest) is str and len(digest) == 64
         and all(c in "0123456789abcdef" for c in digest)
         and sha(raw) == digest, "REJECT_DIGEST")
    data = parse(raw)
    safe_tree(data)
    need(canonical(data) == raw, "REJECT_NONCANONICAL")
    keys(data, "schema archive_commit archive_sha256 cut A_t3_pending_consumption B_t3_consumed allowed_on_resume roots")
    need(data["schema"] == SCHEMA and data["archive_commit"] == ARCHIVE_COMMIT
         and data["archive_sha256"] == ARCHIVE_SHA and int_is(data["cut"], 3),
         "REJECT_SCHEMA")
    need(data["A_t3_pending_consumption"] is True, "REJECT_PHASE_A")
    need(data["B_t3_consumed"] is True and data["allowed_on_resume"] is True,
         "REJECT_PHASE_B")
    records = data["roots"]
    need(type(records) is list and len(records) == 2, "REJECT_SCHEMA")
    for record, locator in zip(records, ROOTS):
        check_root(record, locator)
    need(records[0]["world_json"] == records[1]["world_json"]
         and all(records[0][p+"_prefix"][3] == records[1][p+"_prefix"][3]
                 for p in ("A", "B")), "REJECT_WORLD")
    return data
