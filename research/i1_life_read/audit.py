"""Read pinned public evidence only. Never import the experimental world."""
import hashlib
import json
import subprocess
import sys
from collections import Counter

ROOT = "5af75ca6cdeb3271c5195a0f8700cf675999f5c0:research/rd01/common_life_body_return/"
LOG = "8e0c371e7b36cd6b13f9fe564d33157202c200491c82db15e416a18674b5c74b"


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":"),
                                     allow_nan=False).encode()).hexdigest()


def observations():
    raw = subprocess.check_output(["git", "show", ROOT + "originals/batch/actual.log"])
    assert hashlib.sha256(raw).hexdigest() == LOG
    rows = [json.loads(line) for line in raw.splitlines() if line.startswith(b"{")]
    receipts = {}
    tick = -1
    for row in rows:
        kind = row["kind"]
        if kind in ("return", "mount"):
            tick += 1
            assert tick == row["tick"]
            pv = dict(zip(row.get("native_order", row.get("order")), row["raw"], strict=True))
            child = row.get("birth_object")
            if child:
                pv[child["id"]] = [float(v).hex() for v in child["position"] + child["velocity"]]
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
                yield p, choice
    assert tick == 16 and len(receipts) == 44


def key(channel):
    r = channel["rays"][1]
    if r == "NO_RETURN":
        return 0
    k = float.fromhex(r) * 64
    assert k.is_integer() and 0 < k <= 64
    return int(k)


def audit(binary, owner, trace):
    scores = {arm: Counter() for arm in ("all", "last", "clear", "near", "absent")}
    queries, positives = [], 0
    with subprocess.Popen([binary], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          text=True, bufsize=1) as reader:
        for index, (p, choice) in enumerate(trace):
            assert p["tick"] == trace[0][0]["tick"] + index
            channels = p["channels"]
            assert [c["direction"] for c in channels] == list("NESW")
            keys = list(map(key, channels))
            vx, vy, vz = map(float.fromhex, p["pv"][3:])
            assert vz == 0 and (vx == 0 or vy == 0)
            rest = vx == vy == 0
            print(int(rest), *keys, file=reader.stdin, flush=True)
            votes = list(map(int, reader.stdout.readline().split()))
            assert len(votes) == 8
            near = [8 < k <= 12 for k in keys]
            simple = actual = None
            if not rest and p["reserve"] < p["cap"] and not (p["due_in"] == 1 and not p["reserve"]):
                simple = next((i for i in range(4) if near[i] and (vy, vx)[i % 2] == 0), None)
            if choice["reason"] == "ACTIVE_NEW_PERPENDICULAR_QUERY":
                actual = "NESW".index(choice["direction"])
            if actual is not None or simple is not None:
                event = dict(step=p["tick"]+1, simple=simple, actual=actual)
                if actual is not None:
                    after = trace[index+1][0]
                    event.update(votes=votes[2*actual:2*actual+2],
                                 status=after["channels"][actual]["status"])
                queries.append(event)
            if rest:
                labels = [int(c["status"] == "AVAILABLE") for c in channels]
                print(*labels, file=reader.stdin, flush=True)
                positives += sum(labels)
                for i, label in enumerate(labels):
                    arms = (*votes[2*i:2*i+2], 0, 2*near[i]-1, -1)
                    for counts, v in zip(scores.values(), arms, strict=True):
                        counts[v*(2*label-1)] += 1
        reader.stdin.close()
        assert reader.wait(timeout=2) == 0 and not reader.stdout.read()
    return dict(decisions=len(trace), positives=positives, queries=queries,
                correct_wrong_unknown={k:[v[1], v[-1], v[0]] for k,v in scores.items()})


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("validation required")
    data = list(observations())
    assert len(data) == 41
    result = {o:audit(sys.argv[1], o, [(p,c) for p,c in data if p["owner"] == o])
              for o in "ABC"}
    assert sum(r["decisions"] for r in result.values()) == 41
    assert sum(e["actual"] is not None for r in result.values() for e in r["queries"]) == 1
    print(json.dumps(result, indent=2))
