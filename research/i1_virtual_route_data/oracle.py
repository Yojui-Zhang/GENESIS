"""Independent grid and support-set check; never called by Actor."""
# All dimensions are exact integer grid units, not read from a solver output.
# A wall tuple is (center x, center y, half x, half y); z center is 0, half 1.
def walls(preferred_sign, depth, phase_is_A):
    result = [(0, 8, 4, 1), (-preferred_sign * 6, 8, 2, 1)]
    if not phase_is_A:
        result.append((preferred_sign * 6, depth, 2, 1))
    return tuple(result)


def step(pose, cmd, rects):
    # Independent check uses integer rectangle intersection and cardinal penetration.
    assert pose[2] == 0
    moves = {1: (-1, 0, 0), 2: (1, 0, 0), 3: (0, 1, 0), 4: (0, -1, 0)}
    v = moves[cmd]
    def overlaps(p, wall):
        cx, cy, hx, hy = wall
        return abs(p[0]-cx) < hx+1 and abs(p[1]-cy) < hy+1
    assert not any(overlaps(pose, w) for w in rects)
    test = tuple(a+b for a, b in zip(pose, v))
    hits = [w for w in rects if overlaps(test, w)]
    if hits:
        assert len(hits) == 1
        # One lattice step crosses a grid-aligned face by exactly one unit.
        axis = 0 if v[0] else 1
        center, half = (hits[0][0], hits[0][2]) if axis == 0 else (hits[0][1], hits[0][3])
        bound = center - (half + 1) * v[axis]
        assert pose[axis] == bound and abs(test[axis]-bound) == 1
        assert not any(overlaps(pose, w) for w in rects)
        return pose, (0, 0, 0), True
    return test, v, False


def infer(ends, chosen, observed_y):
    # Enumerate supported previous A/B worlds ONLY using actual teaching and chosen probe.
    al, ar, bl, br = ends
    assert sorted((al, ar)) == [6, 14]
    if not chosen:
        assert observed_y is None
        return 0, ("A", "B")
    idx = chosen - 1
    assert idx in (0, 1)
    support = tuple(label for label, prior_y in (("A", (al, ar)[idx]), ("B", (bl, br)[idx]))
                    if min(prior_y, 8) == observed_y)
    assert support
    forecast = 1 if support == ("A",) else 2 if support == ("B",) else 0
    return forecast, support


def plan(chosen, pose, forecast):
    # Same-info recovery from the ACTUAL chosen side and postpose, not a retroactive C route.
    if chosen == 0:
        assert pose == (0, 0, 0) and forecast == 0
        return (1,)*10 + (3,)*16 + (2,)*10
    back = 3-chosen
    assert pose[0] == (-6 if chosen == 1 else 6) and pose[1] in (6, 8)
    y = pose[1]
    if forecast == 1:
        assert y == 8
        return (3,)*(16-y) + (back,)*6
    return (chosen,)*4 + (3,)*(16-y) + (back,)*10
