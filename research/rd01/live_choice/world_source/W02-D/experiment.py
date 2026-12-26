"""W02-D finite live gate, actual ReferencePhysics and resource opportunity cost."""
from collections import Counter
from hashlib import sha256
from itertools import product
from typing import NamedTuple
import json
import math
import time

from genesis_lite.world.autonomy import AgentState
from genesis_lite.world.contracts import Definition, Environment, Keyframe, Object, Part, World
from genesis_lite.world.geometry import ReferenceGeometry
from genesis_lite.world.physics import ReferencePhysics

IDS = ("A", "B")
REGIONS = (((-30, -28, 56), (-6, -12, 72)), ((8, -28, 56), (30, -12, 72)))
REGION_IDS = ("L", "R")
COMMANDS = ("COLLECT", "MOVE", "H")
COLLECTION = ("COLLECT_GRANTED", "NO_STOCK", "NOT_ELIGIBLE")
DT = 1/32
HALF = (1/8,)*3
ZERO = (0., 0., 0.)
REST = (0, 0, 0)
MOVING = (64, 0, 0)
CAP = 128*1024
LOG_BYTES = 0


class Own(NamedTuple):
    id: str
    tick: int
    reserve: int
    alive: bool
    pose: tuple
    velocity: tuple
    local_stock: tuple
    ray: None
    previous: str
    outcome: str
    amount: int


class Proposal(NamedTuple):
    id: str
    tick: int
    command: str
    source: Own


class Ledger(NamedTuple):
    reserve: tuple
    body: tuple
    left: int
    right: int
    unreleased: int
    spent: int


class Rejected(ValueError):
    pass


def emit(kind, **fields):
    global LOG_BYTES
    line = json.dumps(dict(kind=kind, **fields), sort_keys=True, separators=(",", ":"), allow_nan=False)
    size = len(line.encode("ascii"))+1
    assert size <= 8192 and LOG_BYTES+size <= CAP, "trace cap"
    LOG_BYTES += size
    print(line, flush=True)


def int_tuple(v, n):
    return type(v) is tuple and len(v) == n and all(type(x) is int for x in v)


def check_own(p):
    if not (type(p) is Own and type(p.id) is str and p.id in IDS and type(p.tick) is int and 0 <= p.tick <= 3 and
            type(p.reserve) is int and p.reserve > 0 and type(p.alive) is bool and p.alive and
            int_tuple(p.pose, 3) and int_tuple(p.velocity, 3) and type(p.local_stock) is tuple and
            len(p.local_stock) == 2 and all(v is None or type(v) is int and 0 <= v <= cap
                                            for v, cap in zip(p.local_stock, (3, 1), strict=True)) and
            p.ray is None and type(p.previous) is type(p.outcome) is str and type(p.amount) is int):
        raise Rejected("SCHEMA")
    valid = ((p.tick == 0 and p.previous == "INIT" and p.outcome == "NONE" and p.amount == 0) or
             (p.tick > 0 and ((p.previous == "COLLECT" and p.outcome in COLLECTION and
                              p.amount == int(p.outcome == "COLLECT_GRANTED")) or
                             (p.previous == "MOVE" and p.outcome == "MOVED" and p.amount == 0) or
                             (p.previous == "H" and p.outcome == "BRAKED" and p.amount == 0))))
    if not valid:
        raise Rejected("SCHEMA")
    return p


def actor_view(route, p):
    assert check_own(p).id == route and not hasattr(p, "__dict__")
    return p


def choose(p, commands):
    """Assigned diagnostic sequence, not world/peer/arm input nor cognition."""
    check_own(p)
    assert len(commands) == 3 and 0 <= p.tick < 3
    return Proposal(p.id, p.tick, commands[p.tick], p)


class Gate:
    """Live single-cut typed admission; evaluator context never passed to actor."""
    def __init__(self, root, t, sources):
        self.root, self.t = root, t
        self.sources = dict(sources)
        assert set(self.sources) == set(IDS)
        assert all(check_own(p).id == i and p.tick == t-1 for i, p in self.sources.items())
        self.accepted = {}
        self.sealed = self.settled = False

    def state(self):
        return (self.root, self.t, tuple(self.sources[i] for i in IDS),
                tuple(self.accepted[i] for i in IDS if i in self.accepted), self.sealed, self.settled)

    def view(self, route):
        return actor_view(route, self.sources[route])

    def submit(self, route, p):
        if self.sealed or self.settled:
            raise Rejected("CLOSED")
        if not (type(p) is Proposal and type(p.id) is type(p.command) is str and
                type(p.tick) is int and 0 <= p.tick <= 2):
            raise Rejected("SCHEMA")
        if route not in IDS or p.id != route:
            raise Rejected("WRONG_ACTOR")
        if p.tick != self.t-1:
            raise Rejected("WRONG_TICK")
        if p.command not in COMMANDS:
            raise Rejected("ILLEGAL_COMMAND")
        source = check_own(p.source)
        if source.id != route:
            raise Rejected("WRONG_ACTOR")
        if source.tick != p.tick:
            raise Rejected("WRONG_TICK")
        if source != self.view(route):
            raise Rejected("SOURCE_MISMATCH")
        if route in self.accepted:
            raise Rejected("DUPLICATE")
        self.accepted[route] = p
        return None

    def seal(self):
        assert not self.sealed and not self.settled and set(self.accepted) == set(IDS)
        self.sealed = True
        return tuple(self.accepted[i] for i in IDS)

    def finish(self, fresh):
        assert self.sealed and not self.settled and set(fresh) == set(IDS)
        for i in IDS:
            p = self.accepted[i]
            f = check_own(fresh[i])
            assert f.id == i and f.tick == p.tick+1 and f.previous == p.command
            assert f.reserve == p.source.reserve-1+f.amount
        self.settled = True


def q64(value):
    v = float(value)*64
    assert math.isfinite(v) and v == round(v), "non-q64 actual value"
    return round(v)


def world_for(scenario):
    slots = {"A": (-22 if scenario == "near" else -44, 0, 64), "B": (0, 0, 64)}
    objects = [Object(id=i, kind="box", position=tuple(v/64 for v in slots[i]),
                      velocity=ZERO, angular_velocity=ZERO, mass=1, restitution=0,
                      drive_acceleration=64, agent=AgentState(mode="idle", memory=())) for i in IDS]
    return World(definitions={"box": Definition(parts=[Part(id="body", primitive="box", half=HALF)])},
                 objects=objects, dt=DT, environment=Environment(gravity=ZERO, ground_enabled=False))


def geometry_cut(w, geometry):
    assert w.version == 2 and w.dt == DT and w.environment.gravity == ZERO
    assert not w.environment.ground_enabled and tuple(w.definitions) == ("box",)
    assert tuple(o.id for o in w.objects) == IDS
    d = w.definitions["box"]
    p, = d.parts
    assert not d.joints and not d.emotion_motors and p.id == "body" and p.primitive == "box"
    assert p.visible and p.collision and p.half == HALF and p.offset == p.rotation == ZERO
    assert p.joint is None and p.mesh is None and p.sdf is None
    out = {}
    for o in w.objects:
        assert o.kind == "box" and o.dynamic and o.mass == 1 and o.restitution == 0 and o.drive_acceleration == 64
        assert o.rotation == o.angular_velocity == ZERO and o.scale == (1.,)*3
        assert not o.motion_loop and not o.motors and not o.part_materials and not o.morph_weights
        assert o.agent is not None and o.agent.mode == "idle" and not o.agent.memory and o.agent.decisions == 0
        pose, vel = tuple(map(q64, o.position)), tuple(map(q64, o.velocity))
        assert pose[1:] == (0, 64) and vel[1:] == (0, 0)
        surf, = geometry.surfaces(o, d)
        assert surf.visible and surf.collision and surf.primitive == "box"
        lo, hi = (tuple(map(q64, b)) for b in surf.bounds())
        assert (lo, hi) == tuple(tuple(v+n for v in pose) for n in (-8, 8))
        margins = tuple((min(hi[0], b[0])-max(lo[0], a[0]), min(hi[2], b[2])-max(lo[2], a[2]), lo[1]-b[1])
                        for a, b in REGIONS)
        geo = tuple(x > 0 and z > 0 and 0 <= y <= 8 for x, z, y in margins)
        reach = tuple(v and vel == REST for v in geo)
        assert sum(geo) <= 1 and sum(reach) <= 1, "ambiguous region"
        out[o.id] = dict(pose=pose, vel=vel, aabb=(lo, hi), margins=margins, geo=geo, reach=reach,
                         hex=tuple(float(v).hex() for v in (*o.position, *o.velocity)))
    assert out["B"]["aabb"][0][0] > out["A"]["aabb"][1][0], "actual touching or overlap"
    return out


def raw_hex(w):
    return [(o.id, tuple(float(v).hex() for v in (*o.position, *o.velocity))) for o in w.objects]


def ledger_ok(l):
    assert type(l) is Ledger and len(l.reserve) == len(l.body) == 2 and l.body == (2, 2)
    cells = (*l.reserve, *l.body, l.left, l.right, l.unreleased, l.spent)
    assert all(type(v) is int and v >= 0 for v in cells) and sum(cells) == 18
    assert all(v > 0 for v in l.reserve) and l.left <= 3 and l.right <= 1 and l.unreleased <= 2
    return l


def add_reserve(l, i, delta, **kwargs):
    values = list(l.reserve)
    values[IDS.index(i)] += delta
    return ledger_ok(l._replace(reserve=tuple(values), **kwargs))


def own(i, tick, cut, l, previous, report):
    c = cut[i]
    stock = tuple(v if reachable else None for v, reachable in zip((l.left, l.right), c["reach"], strict=True))
    return check_own(Own(i, tick, l.reserve[IDS.index(i)], True, c["pose"], c["vel"], stock,
                         None, previous, *report))


def classify_actual(source, returned, accepted):
    """True post-solver controls, geometry and motion receipt checks, no prediction fallback."""
    targets, motion_reports = {}, {}
    for p in accepted:
        i, cmd = p.id, p.command
        a, b = source[i], returned[i]
        if cmd == "COLLECT":
            assert a["pose"] == b["pose"] and a["vel"] == b["vel"] == REST, "actual COLLECT rest failed"
            regions = [r for r, v, z in zip(REGION_IDS, a["reach"], b["reach"], strict=True) if v and z]
            assert len(regions) <= 1
            targets[i] = regions[0] if regions else None
        elif cmd == "MOVE":
            assert i == "B" and a["pose"] == (0, 0, 64) and a["vel"] == REST
            assert b["pose"] == (2, 0, 64) and b["vel"] == MOVING, "actual MOVE failed"
            assert b["reach"] == (False, False)
            targets[i] = None
            motion_reports[i] = ("MOVED", 0)
        elif cmd == "H":
            assert i == "B" and a["pose"] == (2, 0, 64) and a["vel"] == MOVING
            assert b["pose"] == a["pose"] and b["vel"] == REST, "actual brake failed"
            assert b["reach"] == (False, True)
            targets[i] = None
            motion_reports[i] = ("BRAKED", 0)
        else:
            raise AssertionError("unsealed semantic command")
    return targets, motion_reports


def settle(l, t, accepted, targets, motion_reports):
    """One prospective immutable world ledger, A-then-B; all events conserving Q18."""
    assert tuple(p.id for p in accepted) == IDS and set(targets) == set(IDS)
    staged = ledger_ok(l)
    events = []
    reports = {}
    for i in IDS:
        staged = add_reserve(staged, i, -1, spent=staged.spent+1)
        events.append(("upkeep", i, 1, staged))
    for p in accepted:
        i = p.id
        assert i not in reports
        if p.command != "COLLECT":
            assert targets[i] is None and motion_reports[i] == ({"MOVE": ("MOVED", 0), "H": ("BRAKED", 0)}[p.command])
            reports[i] = motion_reports[i]
            continue
        r = targets[i]
        if r is None:
            reports[i] = ("NOT_ELIGIBLE", 0)
        else:
            assert r in REGION_IDS
            field = {"L": "left", "R": "right"}[r]
            available = getattr(staged, field)
            if available > 0:
                staged = add_reserve(staged, i, 1, **{field: available-1})
                reports[i] = ("COLLECT_GRANTED", 1)
            else:
                reports[i] = ("NO_STOCK", 0)
        events.append(("collection", i, r, *reports[i], staged))
    assert set(reports) == set(IDS)
    if t <= 2:
        assert staged.unreleased > 0
        staged = ledger_ok(staged._replace(left=staged.left+1, unreleased=staged.unreleased-1))
        events.append(("release", "L", 1, staged))
    assert len(events) == 2+sum(p.command == "COLLECT" for p in accepted)+int(t <= 2)
    assert staged.spent == l.spent+2
    for i in IDS:
        k = IDS.index(i)
        assert staged.reserve[k] == l.reserve[k]-1+reports[i][1]
    assert staged.left+staged.right+staged.unreleased == l.left+l.right+l.unreleased-sum(r[1] for r in reports.values())
    return ledger_ok(staged), events, reports


def gate_snapshot(w, l, gate, counts):
    return (w.model_dump_json(), l, gate.state(),
            (counts["solver_call"], counts["solver"], counts["fresh"]))


def live_reject(w, l, gate, counts, proposal, expected):
    """Actual attempted submit to THE live gate, no copied simulation or extra solve."""
    start = time.perf_counter_ns()
    before = gate_snapshot(w, l, gate, counts)
    try:
        value = gate.submit("B", proposal)
    except Rejected as err:
        reason, rejected, no_return = str(err), True, True
    else:
        reason, rejected, no_return = "ACCEPTED", False, value is None
    after = gate_snapshot(w, l, gate, counts)
    elapsed = time.perf_counter_ns()-start
    unchanged = before == after
    emit("live_rejection", root=gate.root, tick=gate.t, rejected_proposal=proposal,
         reason=reason, expected=expected, rejected=rejected, unchanged=unchanged, no_returned_fresh=no_return,
         before_world_sha256=sha256(before[0].encode()).hexdigest(), after_world_sha256=sha256(after[0].encode()).hexdigest(),
         before_ledger=before[1], after_ledger=after[1], before_gate=before[2], after_gate=after[2],
         before_solver_call_solver_fresh=before[3], after_solver_call_solver_fresh=after[3])
    assert rejected and reason == expected and unchanged and no_return, "live rejection failed"
    counts[reason] += 1
    return elapsed


def run_root(scenario, arm):
    root = (scenario, arm)
    w = world_for(scenario)
    g = ReferenceGeometry()
    physics = ReferencePhysics(g)
    l = ledger_ok(Ledger((5, 5), (2, 2), 1, 1, 2, 0))
    previous = {i: "INIT" for i in IDS}
    last = {i: ("NONE", 0) for i in IDS}
    policy = {"A": ("COLLECT",)*3, "B": ("COLLECT",)*3 if arm == "stay" else ("MOVE", "H", "COLLECT")}
    start = time.perf_counter_ns()
    initial = geometry_cut(w, g)
    assert initial["A"]["pose"] == (-22 if scenario == "near" else -44, 0, 64)
    assert initial["B"]["pose"] == (0, 0, 64) and all(initial[i]["vel"] == REST for i in IDS)
    current = {i: own(i, 0, initial, l, previous[i], last[i]) for i in IDS}
    initial_projection_ns = time.perf_counter_ns()-start
    init_b = current["B"]
    assert init_b.local_stock == (1, None)
    emit("init", root=root, physical=initial, ledger=l, own=[current[i] for i in IDS], projection_ns=initial_projection_ns)
    counts = Counter(init=2)
    times = Counter(projection_ns=initial_projection_ns)
    gains = Counter({i: 0 for i in IDS})
    history = []
    current_cut = initial
    for t in range(1, 4):
        start = time.perf_counter_ns()
        source = geometry_cut(w, g)
        assert source == current_cut
        for i in IDS:
            assert current[i] == own(i, t-1, source, l, previous[i], last[i])
        projection_ns = time.perf_counter_ns()-start
        start = time.perf_counter_ns()
        gate = Gate(root, t, current)
        admit_ns = time.perf_counter_ns()-start
        for i in IDS:
            start = time.perf_counter_ns()
            p = choose(gate.view(i), policy[i])
            admit_ns += time.perf_counter_ns()-start
            if i == "B" and t == 2:
                assert i not in gate.accepted and p.tick == 1 and init_b.tick == 0
                stale = p._replace(source=init_b)
                admit_ns += live_reject(w, l, gate, counts, stale, "WRONG_TICK")
            start = time.perf_counter_ns()
            assert gate.submit(i, p) is None
            admit_ns += time.perf_counter_ns()-start
            counts["proposal"] += 1
            counts["init_source" if t == 1 else "continuity"] += 1
            if i == "B" and t == 1:
                assert p.command in ("COLLECT", "MOVE")
                alt = p._replace(command="MOVE" if p.command == "COLLECT" else "COLLECT")
                admit_ns += live_reject(w, l, gate, counts, alt, "DUPLICATE")
        start = time.perf_counter_ns()
        accepted = gate.seal()
        assert tuple(p.id for p in accepted) == IDS and all(p.source == current[p.id] for p in accepted)
        admit_ns += time.perf_counter_ns()-start
        emit("precommit", root=root, tick=t, physical=source, ledger=l, proposals=accepted, gate=gate.state())
        source_dump = w.model_dump_json()
        target = w.model_copy(deep=True)
        commands = {p.id: p.command for p in accepted}
        assert set(commands) == set(IDS)
        for o in target.objects:
            velocity = (1., 0., 0.) if commands[o.id] == "MOVE" else ZERO
            o.motion_start = (t-1)*DT
            o.motion = [Keyframe(time=0, velocity=velocity)]
        target_dump = target.model_dump_json()
        counts["solver_call"] += 1
        emit("solver_start", root=root, tick=t, sealed_commands=commands, solver_call=counts["solver_call"])
        start = time.perf_counter_ns()
        returned = physics.step(target, (t-1)*DT)
        solver_ns = time.perf_counter_ns()-start
        counts["solver"] += 1
        counts["object_step"] += len(returned.objects)
        try:
            assert w.model_dump_json() == source_dump and target.model_dump_json() == target_dump
            start = time.perf_counter_ns()
            after = geometry_cut(returned, g)
            projection_ns += time.perf_counter_ns()-start
        except Exception:
            emit("invalid_solver_return", root=root, tick=t, raw=raw_hex(returned), solver_ns=solver_ns)
            raise
        emit("solver_return", root=root, tick=t, physical=after, solver_ns=solver_ns)
        start = time.perf_counter_ns()
        targets, motion_reports = classify_actual(source, after, accepted)
        settlement_ns = time.perf_counter_ns()-start
        before = l
        start = time.perf_counter_ns()
        staged, events, reports = settle(l, t, accepted, targets, motion_reports)
        ledger_ns = time.perf_counter_ns()-start
        assert l == before and w.model_dump_json() == source_dump
        start = time.perf_counter_ns()
        fresh = {i: own(i, t, after, staged, commands[i], reports[i]) for i in IDS}
        for p in accepted:
            assert p.source == current[p.id] and fresh[p.id].pose == after[p.id]["pose"]
            assert fresh[p.id].velocity == after[p.id]["vel"] and fresh[p.id].ray is None
        projection_ns += time.perf_counter_ns()-start
        start = time.perf_counter_ns()
        gate.finish(fresh)
        assert gate.sealed and gate.settled
        admit_ns += time.perf_counter_ns()-start
        w, l, current, current_cut, previous, last = returned, staged, fresh, after, commands, reports
        delivered = tuple(actor_view(i, current[i]) for i in IDS)
        counts["fresh"] += len(delivered)
        tick_cost = dict(admit_ns=admit_ns, solver_ns=solver_ns, projection_ns=projection_ns,
                         settlement_ns=settlement_ns, ledger_ns=ledger_ns)
        times.update(tick_cost)
        emit("commit", root=root, tick=t, targets=targets, actual_motion_reports=motion_reports,
             events=events, ledger=l, fresh=delivered, gate=gate.state(), cost=tick_cost)
        for p, f in zip(accepted, delivered, strict=True):
            counts[p.command] += 1
            counts[f.outcome] += 1
            gains[p.id] += f.amount
        for event in events:
            counts[event[0]] += 1
        history.append((accepted, delivered))
    grants = tuple(gains[i] for i in IDS)
    emit("close", root=root, grants=grants, ledger=l, counts=counts, cost=times, next="UNKNOWN")
    return dict(init_b=init_b, history=history, grants=grants, ledger=l, counts=counts, times=times)


def root_expectation(scenario, arm, result):
    expected = {("near", "stay"): ((3, 0), Ledger((5, 2), (2, 2), 0, 1, 0, 6)),
                ("near", "move"): ((3, 1), Ledger((5, 3), (2, 2), 0, 0, 0, 6)),
                ("far", "stay"): ((0, 3), Ledger((2, 5), (2, 2), 0, 1, 0, 6)),
                ("far", "move"): ((0, 1), Ledger((2, 3), (2, 2), 3, 0, 0, 6))}
    grants, ledger = expected[(scenario, arm)]
    good = result["grants"] == grants and result["ledger"] == ledger
    for t, (pp, fresh) in enumerate(result["history"], 1):
        a, b = fresh
        good &= (a.outcome == ("COLLECT_GRANTED" if scenario == "near" else "NOT_ELIGIBLE"))
        if arm == "stay":
            good &= (b.local_stock == (1 if t < 3 else 0, None) and b.pose == (0, 0, 64) and b.velocity == REST and
                     b.outcome == ("NO_STOCK" if scenario == "near" else "COLLECT_GRANTED"))
        else:
            good &= (b.local_stock == ((None, None) if t == 1 else (None, 1) if t == 2 else (None, 0)) and
                     b.pose == (2, 0, 64) and b.velocity == (MOVING if t == 1 else REST) and
                     b.outcome == ("MOVED" if t == 1 else "BRAKED" if t == 2 else "COLLECT_GRANTED"))
        good &= all(p.command == f.previous and p.source.tick == t-1 and f.tick == t for p, f in zip(pp, fresh, strict=True))
    return bool(good)


def run():
    emit("schema", version="W02-D", ids=IDS, q="1/64m; velocity q/second", dt=DT,
         regions=dict(zip(REGION_IDS, REGIONS, strict=True)), own_fields=Own._fields, local_stock_order=REGION_IDS,
         proposal_fields=Proposal._fields, ledger_fields=Ledger._fields, root_fields=("scenario", "arm"),
         event_shapes=[("upkeep", "id", "amount", "ledger_after"),
                       ("collection", "id", "actual_region_or_None", "outcome", "amount", "ledger_after"),
                       ("release", "region", "amount", "ledger_after")],
         no_ray="None means unobserved; not ray distance zero", timing="admit includes live diagnostic snapshot/equality, not logging")
    roots, checks = {}, []
    counts = Counter()
    times = Counter()
    for scenario, arm in product(("near", "far"), ("stay", "move")):
        r = run_root(scenario, arm)
        roots[(scenario, arm)] = r
        checks.append(((scenario, arm), root_expectation(scenario, arm, r)))
        counts.update(r["counts"])
        times.update(r["times"])
    initial_packets = tuple(r["init_b"] for r in roots.values())
    same_init = len(set(initial_packets)) == 1
    stay_near, stay_far = roots[("near", "stay")], roots[("far", "stay")]
    same_stay_t1_proposal = stay_near["history"][0][0][1] == stay_far["history"][0][0][1]
    different_stay_t1_outcome = (stay_near["history"][0][1][1].outcome == "NO_STOCK" and
                                stay_far["history"][0][1][1].outcome == "COLLECT_GRANTED")
    effects = {scenario: roots[(scenario, "move")]["grants"][1]-roots[(scenario, "stay")]["grants"][1]
               for scenario in ("near", "far")}
    expected = Counter(init=8, init_source=8, continuity=16, proposal=24, solver_call=12, solver=12,
                       object_step=24, fresh=24, upkeep=24, collection=20, release=8,
                       COLLECT=20, MOVE=2, H=2, COLLECT_GRANTED=11, NO_STOCK=3, NOT_ELIGIBLE=6,
                       MOVED=2, BRAKED=2, DUPLICATE=4, WRONG_TICK=4)
    passed = (counts == expected and all(ok for _, ok in checks) and same_init and same_stay_t1_proposal and
              different_stay_t1_outcome and effects == {"near": 1, "far": -2})
    emit("summary", roots=len(roots), counts=counts, cost=times, checks=checks,
         all_B_initial_own_equal=same_init, stay_t1_same_B_proposal=same_stay_t1_proposal,
         stay_t1_different_actual_outcome=different_stay_t1_outcome, actual_move_minus_stay_B_grants=effects,
         diagnostic_rejections=counts["DUPLICATE"]+counts["WRONG_TICK"], complete_gate=passed,
         evidence_scope="true bounded fixed-policy choice cost; no learning, fairness, formal authority")
    assert passed, "predeclared control/denominator mismatch; preserve trace, no rerun"
