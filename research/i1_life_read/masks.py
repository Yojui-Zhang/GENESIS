"""Offline hub-only proposal ablation. Never write masked bytes into a world."""
from collections import Counter

import pairs

W, E = 1, 2
IDLE, OPEN = 0, 2
PRESS, RELEASE = 5, 6
ARMS = ("full", "map", "empty", "both", "simple")


def proposal(p, s, case, arm, last_press, last_button, last_empty):
    # Project reads only. No state transition, solver or invented feedback.
    buttons, phase = p[3:5]
    assert all(buttons)
    cutoff = last_press if arm in ("map", "both") else 0
    routes = {b: s[j] for b, j in ((W, 0), (E, 2)) if s[j] and s[j+1] >= cutoff}
    cutoff = last_press if arm in ("empty", "both") else 0
    empty = {d for d in (1, 2) if s[6] & d and s[6+d] >= cutoff}
    if phase == IDLE:
        assert not any(s[i] for i in (4, 5, 9, 10))
        if arm == "simple":
            return PRESS, 3 - last_button if last_button else W
        known = [b for b in routes if routes[b] not in empty]
        unknown = [b for b in (W, E) if b not in routes]
        if known or unknown:
            return PRESS, (known or unknown)[0]
        if case == 121 and not s[13]:
            return PRESS, min((s[1], W), (s[3], E))[1]
        return None
    assert phase == OPEN and s[4] == last_button and s[9:11] == bytes([128, 128])
    # The simple arm uses current finite width, not the stored map.
    wide = [d for d in (0, 2) if all(v is not None and 20 < v <= 64 for v in p[2][d])]
    assert len(wide) == 1 and s[5] == 1 + wide[0] // 2
    if arm == "simple":
        depleted = 1 + wide[0] // 2 == last_empty
    else:
        depleted = s[5] in empty
    return (RELEASE, last_button) if depleted else (wide[0], None)


def inspect(case, rows):
    press = button = empty = 0
    for p, s, actual in rows:
        tick, pv, _, _, phase, _, _, reserve, alive, materials = p[:10]
        assert alive and len(s) == 16 and all(s[i] <= tick for i in (1, 3, 7, 8))
        if reserve < 2:
            for d, i in ((1, 0), (2, 2)):
                if materials[i][0] == 1:
                    assert materials[i][1] == 0 and s[6] & d and s[6+d] and s[10+d]
                    empty = d
        if (pv == [0, 0, 1, 0, 0, 0] and phase in (IDLE, OPEN) and reserve < 2
                and not (reserve == 0 and (tick+1) % 16 == 0)
                and not any(m[0] == 2 for m in materials)):
            choices = {a: proposal(p, s, case, a, press, button, empty) for a in ARMS}
            assert choices["full"] == actual
            yield tick+1, actual, {k: v for k, v in choices.items() if v != actual}
        if actual[0] == PRESS:
            press, button = tick+1, actual[1]


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("validation required")
    counts = Counter()
    for case in (120, 121):
        streams = {}
        pairs.read(case, streams)
        for (root, role), rows in streams.items():
            if role == "A":
                for step, actual, diff in inspect(case, rows):
                    print(case, root, step, actual, diff)
                    counts.update(diff.keys())
    print("differences", [counts[a] for a in ARMS])
