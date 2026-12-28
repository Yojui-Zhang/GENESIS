"""Offline, same-role exact matches. No imports from the archived worlds."""
from base64 import b64decode
import json
import subprocess
from hashlib import sha256
from itertools import combinations

SOURCES = {
    120: ("9f677842da7521438bd2d5c62d9e28c76a5f81d6", "life_driven_mechanism",
          "d898d0e366d34ff036d411f4cbf0f4bce2bf5676955ce90de8d7dc2e9d5281aa"),
    121: ("39c4a7e5d417413a7ca9ed28e2c1d4b8a3432968", "life_caused_relay",
          "8581811769a09565fbb99e3faf3c71e00771ff14b22c33cc078146b20e1e8386"),
}


def digest(value):
    return sha256(json.dumps(value, separators=(",", ":"), sort_keys=True,
                             allow_nan=False).encode()).hexdigest()


def read(case, decisions=None):
    rev, name, expected = SOURCES[case]
    path = f"{rev}:research/rd01/{name}/originals/actual/actual.log"
    raw = subprocess.check_output(["git", "show", path])
    assert sha256(raw).hexdigest() == expected
    single = case == 120
    roles = "A" if single else "AB"
    traces = {}
    current, pending, inputs = {}, {}, {}
    for line in raw.splitlines():
        if not line.startswith(b"["):
            continue
        row = json.loads(line)
        kind = row[0]
        if kind not in ("M", "P", "R"):
            continue
        # E120 carries a root column and scalar owner fields.
        root = row.pop(1) if single else 0
        for i, role in enumerate(roles):
            key = (root, role)
            def field(j):
                return row[j] if single else row[j][i]

            if kind == "P":
                assert key not in pending and current[key] == field(6)
                assert row[1] == len(traces[key]) + 1
                action, target, _reason = field(10)
                if decisions is not None:
                    packet, state = inputs[key]
                    assert sha256(state).hexdigest() == field(7)
                    decisions.setdefault(key, []).append((packet, state, (action, target)))
                pending[key] = (action, target)
                continue
            packet = field(7 if kind == "M" else 17)
            receipt = digest(packet)
            assert receipt == field(8 if kind == "M" else 5)
            if kind == "M":
                assert key not in traces and packet[0] == 0
                traces[key] = []
            else:
                assert packet[0] == row[1] == len(traces[key]) + 1
                traces[key].append((current[key], pending.pop(key), receipt))
            if decisions is not None:
                slot = 9 if kind == "M" else 18
                state = b64decode(field(slot), validate=True)
                assert sha256(state).hexdigest() == field(slot + 1)
                inputs[key] = packet, state
            current[key] = receipt
    assert not pending
    assert set(traces) == ({(0, "A"), (1, "A")} if single else {(0, "A"), (0, "B")})
    assert all(len(t) == (32 if single else 48) for t in traces.values())
    return traces


def compare(left, right):
    # Equal packets include tick. The shorter horizon bounds the overlap.
    same, history, action, surprise = [], [], [], []
    for step, ((p, a, r), (q, b, s)) in enumerate(zip(left, right), 1):
        if p != q:
            continue
        same.append(step)
        # Exclude the current packet, which is also the preceding return.
        different = [x[:2] for x in left[:step-1]] != [x[:2] for x in right[:step-1]]
        if different:
            history.append(step)
        if a != b:
            action.append(step)
        elif not different and r != s:
            surprise.append(step)
    return dict(same_own=same, different_history=history, different_action=action,
                identical_prefix_different_return=surprise)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("validation required")
    runs = {f"{case}.{root}.{role}": trace for case in SOURCES
            for (root, role), trace in read(case).items()}
    for name, trace in runs.items():
        print(name, len(trace))
    for x, y in combinations(runs, 2):
        if x[-1] == y[-1]:
            print(x, y, json.dumps(compare(runs[x], runs[y])))
