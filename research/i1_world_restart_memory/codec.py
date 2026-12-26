"""WRM01 closed, stdlib-only checkpoint schema and transfer framing."""
import base64
import hashlib
import json
import math

CAP = 65536
LOG_CAP = 524288
FRAME = b"WRM01_CHECKPOINT "
LOCATORS = ("R0", "R1", "R2")
ORIGIN = [0, 0, 64]
REST = [0, 0, 0]


def need(condition, code):
    if not condition:
        raise ValueError(code)


def keys(value, expected):
    need(type(value) is dict and set(value) == set(expected.split()), "schema")


def int_is(value, expected):
    return type(value) is int and value == expected


def int_vec(value, expected):
    return (type(value) is list and len(value) == len(expected)
            and all(int_is(x, y) for x, y in zip(value, expected)))


def safe_tree(value, depth=0):
    need(depth <= 24, "depth")
    if type(value) is dict:
        need(len(value) <= 64, "width")
        for k, v in value.items():
            need(type(k) is str and len(k) <= 128, "key")
            safe_tree(v, depth+1)
    elif type(value) is list:
        need(len(value) <= 64, "width")
        for v in value:
            safe_tree(v, depth+1)
    elif type(value) is str:
        need(len(value) <= 1024, "string")
    elif type(value) is int:
        need(abs(value) <= (1 << 53), "integer")
    elif type(value) is float:
        need(math.isfinite(value), "nonfinite")
    else:
        need(value is None or type(value) is bool, "type")


def canonical(value):
    # ASCII is a strict subset of UTF-8; no BOM, whitespace, or trailing LF.
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=True, allow_nan=False).encode("ascii")


def pairs(items):
    result = {}
    for k, v in items:
        need(k not in result, "duplicate_key")
        result[k] = v
    return result


def bad_constant(_):
    raise ValueError("nonfinite")


def parse(raw, cap):
    need(type(raw) is bytes and 0 < len(raw) <= cap, "size")
    result = json.loads(raw.decode("utf-8", "strict"), object_pairs_hook=pairs,
                        parse_constant=bad_constant)
    # A bounded frame has a longer base64 string than any checkpoint field.
    if cap == CAP:
        safe_tree(result)
    need(canonical(result) == raw, "noncanonical")
    return result


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def check_private(private, ledger):
    keys(private, "id goal current recent")
    need(private["id"] == "A", "identity")
    need(private["goal"] == "survive", "goal")
    p, q = private["current"], private["recent"]
    keys(p, "id tick reserve alive pose_q velocity_q previous local_axis local_stock remaining")
    keys(q, "id tick axis stock reserve alive")
    need(p["id"] == q["id"] == private["id"], "identity")
    need(int_is(p["tick"], 1) and int_is(q["tick"], 1)
         and int_is(p["remaining"], 6), "clock")
    need(int_is(p["reserve"], 5) and p["alive"] is True
         and int_is(q["reserve"], 6) and q["alive"] is True, "account")
    need(int_vec(p["pose_q"], ORIGIN) and int_vec(p["velocity_q"], REST)
         and p["previous"] == "H" and p["local_axis"] is None
         and p["local_stock"] is None, "own_cut")
    need(q["axis"] == "X" and type(q["stock"]) is int and q["stock"] in (0, 4)
         and q["stock"] == ledger["stock"][0], "selected_receipt")


def check_ledger(ledger):
    keys(ledger, "reserve body stock spent corpse death_tick alive total")
    need(all(int_is(ledger[k], v) for k, v in
             (("reserve", 5), ("body", 2), ("spent", 2), ("corpse", 0), ("total", 13)))
         and ledger["death_tick"] is None and ledger["alive"] is True, "account")
    stock = ledger["stock"]
    need(type(stock) is list and len(stock) == 2 and all(type(v) is int for v in stock)
         and sorted(stock) == [0, 4]
         and ledger["reserve"] + ledger["body"] + sum(stock)
             + ledger["spent"] + ledger["corpse"] == ledger["total"], "ledger")


def check_world_shell(world, private):
    # Exact world root and sole object schemas before importing project code.
    # Full nested schema, typed normalization and physical scope gate follow
    # World.model_validate in the consumer before ANY solver call.
    keys(world, "version definitions objects environment lights camera dt")
    need(int_is(world["version"], 2) and type(world["dt"]) is float
         and world["dt"] == 1/32, "world_clock")
    objects = world["objects"]
    need(type(objects) is list and len(objects) == 1, "body")
    body = objects[0]
    keys(body, "id kind position rotation scale velocity angular_velocity mass dynamic restitution friction material part_materials motors emotion motion motion_start motion_loop drive_acceleration agent morph_weights")
    need(body["id"] == private["id"] and body["kind"] == "box", "identity")
    for attr, q in (("position", private["current"]["pose_q"]),
                    ("velocity", private["current"]["velocity_q"])):
        v = body[attr]
        need(type(v) is list and len(v) == 3
             and all(type(x) in (int, float) and x*64 == y for x, y in zip(v,q)),
             "body_pose")
    need(type(world["definitions"]) is dict and set(world["definitions"]) == {"box"}
         and type(world["environment"]) is dict, "world_scope")


def decode(raw, digest):
    need(type(raw) is bytes and 0 < len(raw) <= CAP, "size")
    need(type(digest) is str and len(digest) == 64
         and all(c in "0123456789abcdef" for c in digest) and sha(raw) == digest,
         "digest")
    data = parse(raw, CAP)
    keys(data, "schema cut roots")
    need(data["schema"] == "WRM01-v1" and int_is(data["cut"], 1), "cut")
    roots = data["roots"]
    need(type(roots) is list and len(roots) == len(LOCATORS), "roots")
    for record, locator in zip(roots, LOCATORS):
        keys(record, "locator world ledger private")
        need(record["locator"] == locator, "locator")
        check_ledger(record["ledger"])
        check_private(record["private"], record["ledger"])
        check_world_shell(record["world"], record["private"])
    # Scope checks, not reconstruction from fixture or future outcomes.
    a,b,c = roots
    need(a["private"]["current"] == b["private"]["current"] == c["private"]["current"]
         and b["private"] == c["private"], "paired_history")
    need(a["world"] == b["world"] == c["world"]
         and b["ledger"] == c["ledger"], "paired_world")
    need(tuple(r["private"]["recent"]["stock"] for r in roots) == (4,0,0),
         "admitted_prefix")
    return data


def pack(data):
    raw = canonical(data)
    digest = sha(raw)
    decode(raw, digest)
    return raw, digest


def frame(raw, digest):
    decode(raw, digest)
    return FRAME + canonical({"b64": base64.b64encode(raw).decode("ascii"),
                              "length": len(raw), "sha256": digest})


def from_log(log):
    need(type(log) is bytes and 0 < len(log) <= LOG_CAP and log.endswith(b"\n"),
         "log_bound")
    frames = [row for row in log.split(b"\n") if row.startswith(FRAME)]
    need(len(frames) == 1, "frame_count")
    envelope = parse(frames[0][len(FRAME):], 4*((CAP+2)//3)+256)
    keys(envelope, "b64 length sha256")
    b64 = envelope["b64"]
    need(type(b64) is str and len(b64) <= 4*((CAP+2)//3), "base64_bound")
    raw = base64.b64decode(b64, validate=True)
    need(base64.b64encode(raw).decode("ascii") == b64
         and int_is(envelope["length"], len(raw)), "frame_length")
    digest = envelope["sha256"]
    decode(raw, digest)
    return raw, digest
