"""E96: could A know which policy gets the next grant sooner? Read hashes only."""
import json
import subprocess
from base64 import b64decode
from hashlib import sha256

REV = "645b0cb7512275c64f096e4e22c7f6aa74cfa8e6"
LOG = "research/rd01/dynamic_empty_belief/originals/actual.log"
EXPECTED = "b64544ec4742a8cf595297a39b3773fd3586812808b9aafadc23ab8ce02af6db"


def read(raw):
    assert sha256(raw).hexdigest() == EXPECTED
    trials = {}
    for line in raw.splitlines():
        if not line.startswith(b"["):
            continue
        row = json.loads(line)
        if row[0] not in ("M", "P", "R"):
            continue
        kind, case = row[:2]
        if kind == "M":
            assert case not in trials and row[2:4] == [case // 2, bool(case % 2)]
            encoded = json.dumps(row[8], separators=(",", ":"), allow_nan=False).encode()
            assert sha256(encoded).hexdigest() == row[9]
            trials[case] = ([row[9]], [], [], row[12])
            continue
        obs, actions, grants, state = trials[case]
        step = row[2]
        if kind == "P":
            assert step == len(obs) == len(actions)+1 and row[6] == obs[-1]
            before = b64decode(state, validate=True)
            assert len(before) == 160 and sha256(before).hexdigest() == row[8]
            actions.append(tuple(row[10][:2]))  # action, channel; no reason or world IDs
        else:
            assert step == len(actions) == len(obs)
            obs.append(row[5])
            if row[19] == 1:
                grants.append(step)
            trials[case] = (obs, actions, grants, row[26])
    assert set(trials) == set(range(4))
    for obs, actions, grants, _ in trials.values():
        assert len(obs) == 33 and len(actions) == 32 and len(grants) == 2
    return [trials[i] for i in range(4)]


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("validation required")
    runs = read(subprocess.check_output(["git", "show", f"{REV}:{LOG}"]))
    first = next(i for i in range(32) if len({r[1][i] for r in runs}) > 1)
    print("first different action", first+1)
    print("distinct full Own histories before action", len({tuple(r[0][:first+1]) for r in runs}))
    for i in (0, 1):
        x, y = runs[i], runs[i+2]
        diff = next((t for t, (a,b) in enumerate(zip(x[0], y[0], strict=True)) if a != b), None)
        print("FV"[i], "first changed/stable Own difference", diff, "grant steps", x[2], y[2])
