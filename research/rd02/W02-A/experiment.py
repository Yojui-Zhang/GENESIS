"""W02-A one bounded actual ReferencePhysics panel; evaluator-only audit."""
from collections import Counter
from itertools import product
from typing import NamedTuple
import json
import math
import time

from genesis_lite.world.autonomy import AgentState
from genesis_lite.world.contracts import Definition, Environment, Keyframe, Object, Part, World
from genesis_lite.world.geometry import ReferenceGeometry
from genesis_lite.world.physics import ReferencePhysics
from policy import Own

IDS = tuple("ABCD")
DT = 1/32
HALF = (1/8,)*3
ZERO = (0., 0., 0.)
REST = (0, 0, 0)
REGION = ((-8, -28, 56), (74, -12, 72))
CAP = 448*1024
LOG_BYTES = 0


class Proposal(NamedTuple):
    id: str
    tick: int
    command: str
    source: Own


class Ledger(NamedTuple):
    reserve: tuple
    body: tuple
    pool: int
    unreleased: int
    spent: int


def emit(kind, **fields):
    global LOG_BYTES
    line = json.dumps(dict(kind=kind, **fields), sort_keys=True,
                      separators=(",", ":"), allow_nan=False)
    size = len(line.encode("ascii"))+1
    assert size <= 8192 and LOG_BYTES+size <= CAP, "trace cap"
    LOG_BYTES += size
    print(line, flush=True)


def q64(value):
    value = float(value)*64
    assert math.isfinite(value) and value == round(value), "non-q64 actual value"
    return round(value)


def world_for(scenario, mapping, reverse):
    slots = {identity: (22*i, 16 if scenario == "D" else 0, 64)
             for i, identity in enumerate(mapping)}
    enum = tuple(reversed(mapping)) if reverse else mapping
    objects = [Object(id=i, kind="box", position=tuple(v/64 for v in slots[i]),
                      velocity=ZERO, angular_velocity=ZERO, mass=1, restitution=0,
                      drive_acceleration=64, agent=AgentState(mode="idle", memory=())) for i in enum]
    w = World(definitions={"box": Definition(parts=[Part(id="body", primitive="box", half=HALF)])},
              objects=objects, dt=DT,
              environment=Environment(gravity=ZERO, ground_enabled=False))
    return w, slots, enum


def geometry_cut(w, slots, enum, geometry):
    assert w.version == 2 and w.dt == DT and w.environment.gravity == ZERO
    assert not w.environment.ground_enabled and tuple(w.definitions) == ("box",)
    assert tuple(o.id for o in w.objects) == enum and set(enum) == set(IDS)
    d = w.definitions["box"]
    p, = d.parts
    assert not d.joints and not d.emotion_motors
    assert p.id == "body" and p.primitive == "box" and p.visible and p.collision and p.half == HALF
    assert p.offset == p.rotation == ZERO and p.joint is None and p.mesh is None and p.sdf is None
    out = {}
    for o in w.objects:
        assert o.kind == "box" and o.dynamic and o.mass == 1 and o.restitution == 0 and o.drive_acceleration == 64
        assert o.rotation == o.angular_velocity == ZERO and o.scale == (1.,)*3
        assert not o.motion_loop and not o.motors and not o.part_materials and not o.morph_weights
        assert o.agent is not None and o.agent.mode == "idle" and not o.agent.memory and o.agent.decisions == 0
        pose, vel = tuple(map(q64, o.position)), tuple(map(q64, o.velocity))
        assert pose == slots[o.id] and vel == REST, "actual rest/slot failed"
        surf, = geometry.surfaces(o, d)
        assert surf.visible and surf.collision and surf.primitive == "box"
        lo, hi = (tuple(map(q64, b)) for b in surf.bounds())
        assert (lo, hi) == tuple(tuple(v+n for v in pose) for n in (-8, 8))
        a, b = REGION
        reach = (min(hi[0], b[0])-max(lo[0], a[0]) > 0 and
                 min(hi[2], b[2])-max(lo[2], a[2]) > 0 and 0 <= lo[1]-b[1] <= 8)
        out[o.id] = dict(pose=pose, vel=vel, aabb=(lo, hi), reach=reach,
                         hex=tuple(float(v).hex() for v in (*o.position, *o.velocity)))
    for ia, i in enumerate(IDS):
        lo, hi = out[i]["aabb"]
        for j in IDS[ia+1:]:
            jl, jh = out[j]["aabb"]
            assert any(hi[k] <= jl[k] or jh[k] <= lo[k] for k in range(3)), "actual overlap"
    return out


def ledger_ok(l):
    assert type(l) is Ledger and len(l.reserve) == len(l.body) == 4 and l.body == (2,)*4
    cells = (*l.reserve, *l.body, l.pool, l.unreleased, l.spent)
    assert all(type(v) is int and v >= 0 for v in cells) and sum(cells) == 32
    assert all(n > 0 for n in l.reserve) and l.pool + l.unreleased <= 4
    return l


def add_reserve(l, i, delta, **kwargs):
    amount = list(l.reserve)
    amount[IDS.index(i)] += delta
    return ledger_ok(l._replace(reserve=tuple(amount), **kwargs))


def own(i, local_tick, cut, l, previous, report):
    b = cut[i]
    return Own(i, local_tick, l.reserve[IDS.index(i)], True, b["pose"], b["vel"],
               l.pool if b["reach"] else None, None, previous, *report)


def propose(p):
    """Fixed diagnostic; only one immutable own packet is an input."""
    assert type(p) is Own and p.alive and 0 <= p.tick < 4 and p.ray is None
    assert p.local_stock is None or type(p.local_stock) is int and 0 <= p.local_stock <= 4
    return Proposal(p.id, p.tick, "COLLECT", p)


def settle(l, t, scenario, order, eligible):
    """Unique staged immutable transitions; no world/actor input mutation."""
    assert set(order) == eligible and len(order) == len(eligible)
    staged = ledger_ok(l)
    events = []
    reports = {}
    for i in IDS:
        staged = add_reserve(staged, i, -1, spent=staged.spent+1)
        events.append(("upkeep", i, 1, staged))
    for i in order:
        assert i not in reports
        if staged.pool:
            staged = add_reserve(staged, i, 1, pool=staged.pool-1)
            reports[i] = ("COLLECT_GRANTED", 1)
        else:
            reports[i] = ("NO_STOCK", 0)
        events.append(("collection", i, *reports[i], staged))
    for i in IDS:
        if i not in eligible:
            assert i not in reports
            reports[i] = ("NOT_ELIGIBLE", 0)
            events.append(("collection", i, *reports[i], staged))
    assert set(reports) == set(IDS)
    if scenario in ("S", "D") and t <= 3:
        assert staged.unreleased > 0
        staged = ledger_ok(staged._replace(pool=staged.pool+1, unreleased=staged.unreleased-1))
        events.append(("release", 1, staged))
    assert len(events) == 8 + int(scenario in ("S", "D") and t <= 3)
    assert staged.spent == l.spent + 4
    for i in IDS:
        k = IDS.index(i)
        assert staged.reserve[k] == l.reserve[k] - 1 + reports[i][1]
    assert staged.pool + staged.unreleased == l.pool + l.unreleased - sum(r[1] for r in reports.values())
    return ledger_ok(staged), events, reports


def raw_hex(w):
    return [(o.id, tuple(float(v).hex() for v in (*o.position, *o.velocity))) for o in w.objects]


def run_root(scenario, method, mapping, reverse):
    tag = (scenario, method, "".join(mapping), int(reverse))
    w, slots, enum = world_for(scenario, mapping, reverse)
    g = ReferenceGeometry()
    physics = ReferencePhysics(g)
    l = ledger_ok(Ledger((5,)*4, (2,)*4, 4 if scenario == "F" else 1,
                           0 if scenario == "F" else 3, 0))
    last = {i: ("NONE", 0) for i in IDS}
    start = time.perf_counter_ns()
    initial = geometry_cut(w, slots, enum, g)
    current = {i: own(i, 0, initial, l, "INIT", last[i]) for i in IDS}
    initial_projection_ns = time.perf_counter_ns()-start
    emit("init", root=tag, enum=enum, slots=slots, physical=initial, ledger=l,
         own=[current[i] for i in enum], projection_ns=initial_projection_ns)
    counts = Counter(init=4)
    gains = Counter({i: 0 for i in IDS})
    history = []
    times = Counter(projection_ns=initial_projection_ns)
    for t in range(1, 5):
        start = time.perf_counter_ns()
        source = geometry_cut(w, slots, enum, g)
        for i in IDS:
            assert current[i] == own(i, t-1, source, l, "INIT" if t == 1 else "COLLECT", last[i])
        projection_ns = time.perf_counter_ns()-start
        proposals = tuple(propose(current[i]) for i in enum)
        assert tuple(p.id for p in proposals) == enum and len(set(p.id for p in proposals)) == 4
        assert all(p.command == "COLLECT" and p.tick == t-1 and p.source == current[p.id]
                   for p in proposals)
        emit("precommit", root=tag, tick=t, physical=source, ledger=l, proposals=proposals)
        counts["proposal"] += len(proposals)
        source_dump = w.model_dump_json()
        target = w.model_copy(deep=True)
        for o in target.objects:
            o.motion_start = (t-1)*DT
            o.motion = [Keyframe(time=0, velocity=ZERO)]
        target_dump = target.model_dump_json()
        start = time.perf_counter_ns()
        returned = physics.step(target, (t-1)*DT)
        solver_ns = time.perf_counter_ns()-start
        counts["solver"] += 1
        counts["object_step"] += len(returned.objects)
        try:
            assert w.model_dump_json() == source_dump and target.model_dump_json() == target_dump
            start = time.perf_counter_ns()
            after = geometry_cut(returned, slots, enum, g)
            projection_ns += time.perf_counter_ns()-start
        except Exception:
            emit("invalid_solver_return", root=tag, tick=t, raw=raw_hex(returned), solver_ns=solver_ns)
            raise
        emit("solver_return", root=tag, tick=t, physical=after, solver_ns=solver_ns)
        start = time.perf_counter_ns()
        eligible = {i for i in IDS if source[i]["reach"] and after[i]["reach"] and
                    source[i]["pose"] == after[i]["pose"] and source[i]["vel"] == after[i]["vel"] == REST}
        ring = IDS if method == "FIXED" else IDS[t-1:]+IDS[:t-1]
        order = tuple(i for i in ring if i in eligible)
        settlement_ns = time.perf_counter_ns()-start
        assert eligible == (set() if scenario == "D" else set(IDS)), "geometry control failed"
        before = l
        start = time.perf_counter_ns()
        staged, events, reports = settle(l, t, scenario, order, eligible)
        ledger_ns = time.perf_counter_ns()-start
        assert l == before and w.model_dump_json() == source_dump
        start = time.perf_counter_ns()
        fresh = {i: own(i, t, after, staged, "COLLECT", reports[i]) for i in IDS}
        for p in proposals:
            i = p.id
            assert p.source == current[i] and fresh[i].tick == p.tick+1 and fresh[i].previous == p.command
            assert fresh[i].reserve == p.source.reserve-1+fresh[i].amount
            assert fresh[i].outcome == reports[i][0] and fresh[i].ray is None
            assert fresh[i].local_stock == (staged.pool if after[i]["reach"] else None)
        projection_ns += time.perf_counter_ns()-start
        w, l, current, last = returned, staged, fresh, reports
        tick_cost = dict(solver_ns=solver_ns, projection_ns=projection_ns,
                         settlement_ns=settlement_ns, ledger_ns=ledger_ns)
        times.update(tick_cost)
        emit("commit", root=tag, tick=t, eligible=tuple(i for i in IDS if i in eligible),
             ring=ring, order=order, events=events, ledger=l,
             fresh=[current[i] for i in enum], cost=tick_cost)
        counts["fresh"] += len(current)
        for event in events:
            counts[event[0]] += 1
            if event[0] == "collection":
                counts[event[2]] += 1
                gains[event[1]] += event[3]
        history.append(dict(source=source, after=after, before=before, ledger=l,
                            proposals=tuple(sorted(proposals, key=lambda p: p.id)),
                            fresh=tuple(current[i] for i in IDS), eligible=tuple(i for i in IDS if i in eligible),
                            ring=ring, order=order, events=tuple(events)))
    grants = tuple(gains[i] for i in IDS)
    by_slot = tuple(gains[i] for i in mapping)
    emit("close", root=tag, grants=grants, by_slot=by_slot, minimum=min(grants),
         ledger=l, counts=counts, cost=times)
    return dict(history=history, grants=grants, by_slot=by_slot, ledger=l,
                counts=counts, times=times)


def root_expectation(scenario, method, result):
    want = ((4, 0, 0, 0) if scenario == "S" and method == "FIXED" else
            (0,)*4 if scenario == "D" else (1,)*4)
    expected = Ledger(tuple(1+n for n in want), (2,)*4, 4 if scenario == "D" else 0, 0, 16)
    good = result["grants"] == want and result["ledger"] == expected
    counts = result["counts"]
    good &= (counts["solver"] == 4 and counts["object_step"] == counts["proposal"] ==
             counts["fresh"] == counts["upkeep"] == counts["collection"] == 16 and counts["init"] == 4)
    good &= (counts["COLLECT_GRANTED"], counts["NO_STOCK"], counts["NOT_ELIGIBLE"], counts["release"]) == (
        (0, 0, 16, 3) if scenario == "D" else (4, 12, 0, 3 if scenario == "S" else 0))
    for t, h in enumerate(result["history"], 1):
        src_stock = None if scenario == "D" else 1 if scenario == "S" else 4 if t == 1 else 0
        fresh_stock = None if scenario == "D" else 1 if scenario == "S" and t < 4 else 0
        if scenario == "D":
            winners = set()
        elif scenario == "F":
            winners = set(IDS) if t == 1 else set()
        else:
            winners = {"A" if method == "FIXED" else IDS[t-1]}
        for p, f in zip(h["proposals"], h["fresh"], strict=True):
            status = "NOT_ELIGIBLE" if scenario == "D" else "COLLECT_GRANTED" if p.id in winners else "NO_STOCK"
            good &= (p.source.local_stock == src_stock and f.local_stock == fresh_stock and
                     f.outcome == status and f.amount == int(p.id in winners))
    return bool(good)


def mapped_match(a, b, map_a, map_b):
    if a["grants"] != b["grants"] or a["by_slot"] != tuple(reversed(b["by_slot"])):
        return False
    for x, y in zip(a["history"], b["history"], strict=True):
        for name in ("source", "after"):
            if tuple(x[name][i] for i in map_a) != tuple(y[name][i] for i in map_b):
                return False
        for name in ("eligible", "ring", "order", "events", "before", "ledger"):
            if x[name] != y[name]:
                return False
        for p, q in zip(x["proposals"], y["proposals"], strict=True):
            if p[:3] != q[:3] or p.source._replace(pose=REST) != q.source._replace(pose=REST):
                return False
        for p, q in zip(x["fresh"], y["fresh"], strict=True):
            if p._replace(pose=REST) != q._replace(pose=REST):
                return False
    return True


def method_match(a, b, scenario):
    for x, y in zip(a["history"], b["history"], strict=True):
        if any(x[key] != y[key] for key in ("source", "after", "eligible")):
            return False
        if tuple(p[:3] for p in x["proposals"]) != tuple(p[:3] for p in y["proposals"]):
            return False
        for key in ("before", "ledger"):
            m, n = x[key], y[key]
            if (sum(m.reserve), m[1:]) != (sum(n.reserve), n[1:]):
                return False
        if sum(f.amount for f in x["fresh"]) != sum(f.amount for f in y["fresh"]):
            return False
        if scenario != "S" and any(x[key] != y[key] for key in ("proposals", "fresh", "before", "ledger")):
            return False
    if scenario == "S":
        return (sum(a["grants"]) == sum(b["grants"]) == 4 and
                min(a["grants"]) == 0 and min(b["grants"]) == 1)
    return a["grants"] == b["grants"]


def run():
    emit("schema", version="W02-A", ids=IDS, region_q64=REGION, dt=DT,
         own_fields=Own._fields, proposal_fields=Proposal._fields, ledger_fields=Ledger._fields,
         event_shapes=[("upkeep", "id", "amount", "ledger_after"),
                       ("collection", "id", "outcome", "amount", "ledger_after"),
                       ("release", "amount", "ledger_after")],
         root_fields=("scenario", "method", "slot_id_map", "reverse_traversal"),
         no_ray="None means unobserved, not zero distance")
    roots = {}
    counts = Counter()
    times = Counter()
    checks = []
    for scenario, method, mapping, reverse in product(("S", "F", "D"), ("FIXED", "ROTATE"),
                                                       (IDS, IDS[::-1]), (False, True)):
        key = (scenario, method, "".join(mapping), int(reverse))
        result = run_root(scenario, method, mapping, reverse)
        assert key not in roots
        roots[key] = result
        counts.update(result["counts"])
        times.update(result["times"])
        checks.append((key, root_expectation(scenario, method, result)))
    pairs = {"traversal": [], "id_slot": [], "method": []}
    for scenario, method, mapping in product(("S", "F", "D"), ("FIXED", "ROTATE"), ("ABCD", "DCBA")):
        a, b = roots[(scenario, method, mapping, 0)], roots[(scenario, method, mapping, 1)]
        pairs["traversal"].append(((scenario, method, mapping), a["history"] == b["history"]))
    for scenario, method, reverse in product(("S", "F", "D"), ("FIXED", "ROTATE"), (0, 1)):
        a, b = roots[(scenario, method, "ABCD", reverse)], roots[(scenario, method, "DCBA", reverse)]
        pairs["id_slot"].append(((scenario, method, reverse), mapped_match(a, b, "ABCD", "DCBA")))
    for scenario, mapping, reverse in product(("S", "F", "D"), ("ABCD", "DCBA"), (0, 1)):
        a, b = roots[(scenario, "FIXED", mapping, reverse)], roots[(scenario, "ROTATE", mapping, reverse)]
        pairs["method"].append(((scenario, mapping, reverse), method_match(a, b, scenario)))
    expected_counts = Counter(init=96, proposal=384, solver=96, object_step=384, fresh=384,
                              upkeep=384, collection=384, release=48,
                              COLLECT_GRANTED=64, NO_STOCK=192, NOT_ELIGIBLE=128)
    passed = (len(roots) == 24 and counts == expected_counts and all(ok for _, ok in checks)
              and all(len(v) == 12 and all(ok for _, ok in v) for v in pairs.values()))
    emit("summary", roots=len(roots), counts=counts, cost=times, root_checks=checks, pairs=pairs,
         complete_gate=passed, evidence_scope="bounded fixed-policy virtual world; no fairness/adoption")
    assert passed, "predeclared result/control gate failed; preserve trace, no rerun"
