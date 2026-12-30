"""NC01 independent frozen archive projection and external comparison. No world import."""
import hashlib
import json
import pathlib
import sys
from collections import Counter

ARCHIVE_SHA = "8e0c371e7b36cd6b13f9fe564d33157202c200491c82db15e416a18674b5c74b"
DIR = ["N", "E", "S", "W", None]
ACT = ["H", "N", "E", "S", "W", "COLLECT_ONE", "BIRTH_CONSENT", "INIT"]
WHY = ["ZERO_AT_NEXT_DUE", "LOCAL_PEER_CONTINUATION", "FULL", "LOCAL_AVAILABLE",
       "NO_WIDTH_CLEAR", "BRAKE_DIRECTION_CHANGE", "FINITE_CLEAR_CENTER",
       "BOUNDED_MISS_CLEAR", "ACTIVE_NEW_PERPENDICULAR_QUERY"]
STATUS = ["UNAVAILABLE", "AVAILABLE", "EMPTY"]
MAINT = ["NONE", "NOT_DUE", "PAID", "MISSED_TERMINAL"]
GRANT = ["NONE", "NO_OWN_COLLECT", "GRANTED", "TERMINAL_DUE_SUPPRESSED",
         "SOURCE_CHANGED_DURING_NATIVE", "RESERVE_FULL", "CONTENDED"]
CONT = ["NONE", "APPLIED", "NOT_APPLIED"]


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":"),
                                     ensure_ascii=True, allow_nan=False).encode("ascii")).hexdigest()


def code(values, val):
    if val not in values:
        raise ValueError("unrecognized archived value")
    return values.index(val)


def make_input(p, owner_tag):
    vx, vy, vz = map(float.fromhex, p["pv"][3:])
    velocity = {(0, 2, 0): 0, (2, 0, 0): 1, (0, -2, 0): 2,
                (-2, 0, 0): 3, (0, 0, 0): 4}[(vx, vy, vz)]
    assert p["alive"] is True
    assert type(p["tick"]) is int and type(p["reserve"]) is int
    row = [owner_tag, p["tick"], 1, velocity, p["reserve"], p["cap"], p["due_in"],
           code(ACT, p["previous"]), code(MAINT, p["maintenance"]),
           code(GRANT, p["grant"]), code(CONT, p["continuation"])]
    assert [c["direction"] for c in p["channels"]] == list("NESW")
    for c in p["channels"]:
        assert len(c["rays"]) == 3
        for x in c["rays"]:
            dist = 0.0 if x == "NO_RETURN" else float.fromhex(x)
            assert (x == "NO_RETURN" and dist == 0) or 0 < dist <= 1
            row.append(repr(dist))
        assert type(c["peer"]) is bool
        stock = -1 if c["stock"] is None else c["stock"]
        assert type(stock) is int
        row.extend([code(STATUS, c["status"]), stock, int(c["peer"])])
    return " ".join(map(str, row))


def project(raw, inputs, expected):
    blob = raw.read_bytes()
    assert hashlib.sha256(blob).hexdigest() == ARCHIVE_SHA
    assert len(blob) == 176292
    rows = [json.loads(x) for x in blob.splitlines() if x.startswith(b"{")]
    receipts, tags, counts = {}, {}, Counter()
    tick = -1
    input_rows, truth_rows = [], []
    for row in rows:
        kind = row["kind"]
        if kind in ("return", "mount"):
            tick += 1
            assert tick == row["tick"]
            pv = dict(zip(row.get("native_order", row.get("order")), row["raw"], strict=True))
            child = row.get("birth_object")
            if child:
                pv[child["id"]] = [float(x).hex() for x in child["position"] + child["velocity"]]
        elif kind == "owner_receipt":
            owner = row["owner"]
            p = dict(row["own"], pv=pv[owner])
            assert p["tick"] == tick == row["tick"] and p["owner"] == owner
            assert digest(p) == row["own_sha256"] and (owner, tick) not in receipts
            receipts[owner, tick] = p
        elif kind == "precommit":
            assert row["tick"] == tick + 1
            for owner, choice, sha in zip(row["owner_order"], row["choices"], row["own_sha256"], strict=True):
                if choice is None:
                    assert sha is None
                    continue
                p = receipts[owner, tick]
                assert p["alive"] and digest(p) == sha
                if owner not in tags:
                    assert p["previous"] == "INIT"
                    tags[owner] = len(tags) + 1
                counts[owner] += 1
                input_rows.append(make_input(p, tags[owner]))
                truth_rows.append({"owner": owner, "tick": tick,
                    "expected": [code(ACT, choice["action"]), code(DIR, choice["direction"]),
                                 code(WHY, choice["reason"])]})
    assert tick == 16 and len(receipts) == 44 and len(input_rows) == len(truth_rows) == 41
    assert counts == {"A": 16, "B": 12, "C": 13}
    # No choice/reason/world/foreign IDs appended to actor input.
    with inputs.open("x", encoding="ascii") as f:
        f.write("\n".join(input_rows) + "\n")
    with expected.open("x", encoding="ascii") as f:
        for row in truth_rows:
            f.write(json.dumps(row, separators=(",", ":"), sort_keys=True) + "\n")


def compare(expected, replies, output):
    truth = [json.loads(x) for x in expected.read_text().splitlines()]
    actual = replies.read_text().splitlines()
    mismatches = []
    rows = []
    for i, row in enumerate(truth):
        got = None
        if i < len(actual):
            try:
                v = [int(x) for x in actual[i].split()]
                if len(v) == 3:
                    got = v
            except ValueError:
                pass
        ok = got == row["expected"]
        result = dict(row, actual=got, match=ok)
        rows.append(result)
        if not ok:
            mismatches.append(result)
    excess = len(actual) - min(len(actual), len(truth))
    pass_all = len(rows) == 41 and not mismatches and excess == 0
    with output.open("x", encoding="ascii") as f:
        json.dump(dict(result="NC01_ARCHIVED_DECISION_PARITY" if pass_all else "NC01_PARITY_FAIL",
                       denom=41, actual_rows=len(actual), matches=sum(x["match"] for x in rows),
                       first_mismatch=mismatches[0] if mismatches else None, excess=excess,
                       rows=rows), f, indent=2)
        f.write("\n")
    return 0 if pass_all else 1


if __name__ == "__main__":
    if len(sys.argv) != 5:
        raise SystemExit(2)
    args = [pathlib.Path(x) for x in sys.argv[2:]]
    if sys.argv[1] == "project":
        project(*args)
    elif sys.argv[1] == "compare":
        raise SystemExit(compare(*args))
    else:
        raise SystemExit(2)
