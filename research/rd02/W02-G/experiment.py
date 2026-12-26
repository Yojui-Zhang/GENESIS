"""W02-G bounded actual nonnominal own receipt, not general physics or cognition."""
from collections import Counter
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import json
import sys
import time

D_SHA = "ec40464ded952d7f5b9361d508395110ff9e7908bc20c3af0e061b2387dbde1e"
D_PATH = Path(__file__).resolve().parent.parent / "W02-D" / "experiment.py"
with D_PATH.open("rb") as f:
    source_bytes = f.read(65537)
assert len(source_bytes) <= 65536 and sha256(source_bytes).hexdigest() == D_SHA
spec = spec_from_file_location("_genesis_rd02_w02g_frozen_w02d", D_PATH)
assert spec is not None and spec.loader is not None and spec.name not in sys.modules
D = module_from_spec(spec)
sys.modules[spec.name] = D
spec.loader.exec_module(D)
IDS, REGION_IDS = D.IDS, D.REGION_IDS
Own, Proposal, Ledger, Rejected = D.Own, D.Proposal, D.Ledger, D.Rejected
DT, ZERO, HALF, REST, MOVING = D.DT, D.ZERO, D.HALF, D.REST, D.MOVING
PARTIAL = (32, 0, 0)
REGIONS = (((-30, -28, 56), (-6, -12, 72)), ((9, -28, 56), (30, -12, 72)))
CAP = 128*1024
LOG_BYTES = 0
now = time.perf_counter_ns


def emit(kind, **fields):
    global LOG_BYTES
    line = json.dumps(dict(kind=kind, **fields), sort_keys=True, separators=(",", ":"), allow_nan=False)
    size = len(line.encode("ascii"))+1
    assert size <= 8192 and LOG_BYTES+size <= CAP, "trace cap"
    LOG_BYTES += size
    print(line, flush=True)


def check_own(p):
    if not (type(p) is Own and type(p.id) is str and p.id in IDS and
            type(p.tick) is int and 0 <= p.tick <= 3 and type(p.reserve) is int and
            type(p.alive) is bool and p.alive and D.int_tuple(p.pose, 3) and
            D.int_tuple(p.velocity, 3) and p.pose[1:] == (0, 64) and
            type(p.local_stock) is tuple and len(p.local_stock) == 2 and
            all(v is None or type(v) is int and 0 <= v <= cap
                for v, cap in zip(p.local_stock, (0, 1), strict=True)) and
            p.ray is None and type(p.previous) is type(p.outcome) is str and type(p.amount) is int):
        raise Rejected("SCHEMA")
    x, v, s, t = p.pose[0], p.velocity, p.local_stock, p.tick
    k = (x, v, s, p.previous, p.outcome, p.amount)
    no = (None, None)
    l0, r1, r0 = (0, None), (None, 1), (None, 0)
    if p.id == "B":
        allowed = (
            ((0, REST, l0, "INIT", "NONE", 0),),
            ((1, PARTIAL, no, "MOVE", "MOVE_PARTIAL", 0), (2, MOVING, no, "MOVE", "MOVED", 0)),
            ((1, REST, l0, "H", "BRAKED", 0), (2, REST, r1, "H", "BRAKED", 0)),
            ((1, REST, l0, "COLLECT", "NO_STOCK", 0), (2, REST, r0, "COLLECT", "COLLECT_GRANTED", 1)))
    else:
        allowed = (
            ((16, REST, r1, "INIT", "NONE", 0), (22, REST, r1, "INIT", "NONE", 0)),
            ((17, PARTIAL, no, "H", "H_NONSTATIONARY", 0), (22, REST, r1, "H", "HELD", 0)),
            ((17, REST, r1, "H", "BRAKED", 0), (22, REST, r1, "H", "HELD", 0)),
            ((17, REST, r1, "H", "HELD", 0), (22, REST, r0, "H", "HELD", 0)))
    if k not in allowed[t] or p.reserve != 5-t+p.amount:
        raise Rejected("OWN_DOMAIN")
    return p


def actor_view(route, p):
    assert check_own(p).id == route and not hasattr(p, "__dict__")
    return p


def allowed_command(p):
    check_own(p)
    if p.tick == 3:
        raise Rejected("TERMINAL")
    return ("MOVE", "H", "COLLECT")[p.tick] if p.id == "B" else "H"


class Gate(D.Gate):
    """Only unchanged D.state and seal are inherited; G-local exact admission."""
    def __init__(self, root, t, sources):
        self.root, self.t = root, t
        self.sources = dict(sources)
        assert 1 <= t <= 3 and set(self.sources) == set(IDS)
        assert all(check_own(p).id == i and p.tick == t-1 for i, p in self.sources.items())
        self.accepted = {}
        self.sealed = self.settled = False

    def view(self, route):
        return actor_view(route, self.sources[route])

    def submit(self, route, p):
        if self.sealed or self.settled:
            raise Rejected("CLOSED")
        if not (type(p) is Proposal and type(p.id) is type(p.command) is str and type(p.tick) is int):
            raise Rejected("SCHEMA")
        if route not in IDS or p.id != route:
            raise Rejected("WRONG_ACTOR")
        if p.tick != self.t-1:
            raise Rejected("WRONG_TICK")
        source = check_own(p.source)
        if source.id != route or source.tick != p.tick:
            raise Rejected("WRONG_SOURCE")
        if source is not self.view(route):
            raise Rejected("SOURCE_MISMATCH")
        if p.command != allowed_command(source):
            raise Rejected("ILLEGAL_COMMAND")
        if route in self.accepted:
            raise Rejected("DUPLICATE")
        self.accepted[route] = p
        return p

    def finish(self, fresh):
        assert self.sealed and not self.settled and set(fresh) == set(IDS)
        for i in IDS:
            p = self.accepted[i]
            f = check_own(fresh[i])
            assert f.id == i and f.tick == p.tick+1 and f.previous == p.command
            assert f.reserve == p.source.reserve-1+f.amount
        self.settled = True


def world_for(scenario):
    assert scenario in ("blocked", "clear")
    slots = {"A": (16 if scenario == "blocked" else 22, 0, 64), "B": (0, 0, 64)}
    objects = [D.Object(id=i, kind="box", position=tuple(v/64 for v in slots[i]),
                        velocity=ZERO, angular_velocity=ZERO, mass=1, restitution=0,
                        drive_acceleration=64, agent=D.AgentState(mode="idle", memory=())) for i in IDS]
    return D.World(definitions={"box": D.Definition(parts=[D.Part(id="body", primitive="box", half=HALF)])},
                   objects=objects, dt=DT, environment=D.Environment(gravity=ZERO, ground_enabled=False))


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
        pose, vel = tuple(map(D.q64, o.position)), tuple(map(D.q64, o.velocity))
        assert pose[1:] == (0, 64) and vel[1:] == (0, 0)
        surf, = geometry.surfaces(o, d)
        assert surf.visible and surf.collision and surf.primitive == "box"
        lo, hi = (tuple(map(D.q64, b)) for b in surf.bounds())
        assert (lo, hi) == tuple(tuple(v+n for v in pose) for n in (-8, 8))
        margins = tuple((min(hi[0], b[0])-max(lo[0], a[0]), min(hi[2], b[2])-max(lo[2], a[2]), lo[1]-b[1])
                        for a, b in REGIONS)
        geo = tuple(x > 0 and z > 0 and 0 <= y <= 8 for x, z, y in margins)
        reach = tuple(v and vel == REST for v in geo)
        assert sum(geo) <= 1 and sum(reach) <= 1, "ambiguous region"
        out[o.id] = dict(pose=pose, vel=vel, aabb=(lo, hi), margins=margins, geo=geo, reach=reach,
                         hex=tuple(float(v).hex() for v in (*o.position, *o.velocity)))
    assert out["B"]["aabb"][1][0] <= out["A"]["aabb"][0][0], "actual penetration or order changed"
    return out


def ledger_ok(l):
    assert type(l) is Ledger and len(l.reserve) == len(l.body) == 2 and l.body == (2, 2)
    cells = (*l.reserve, *l.body, l.left, l.right, l.unreleased, l.spent)
    assert all(type(v) is int and v >= 0 for v in cells) and sum(cells) == 15
    assert all(v > 0 for v in l.reserve) and l.left == l.unreleased == 0 and l.right <= 1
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
    """Registered own command + measured same-actor actual motion only."""
    targets, motion = {}, {}
    for p in accepted:
        i, cmd = p.id, p.command
        a, b = source[i], returned[i]
        assert p.source.pose == a["pose"] and p.source.velocity == a["vel"]
        pos0, vel0, pos1, vel1 = a["pose"], a["vel"], b["pose"], b["vel"]
        targets[i] = None
        if cmd == "MOVE":
            assert i == "B" and pos0 == (0, 0, 64) and vel0 == REST
            if (pos1, vel1) == ((2, 0, 64), MOVING):
                outcome = "MOVED"
            elif (pos1, vel1) == ((1, 0, 64), PARTIAL):
                outcome = "MOVE_PARTIAL"
            else:
                raise AssertionError("outside G actual MOVE domain")
            assert b["reach"] == (False, False)
            motion[i] = (outcome, 0)
        elif cmd == "H":
            if vel0 == vel1 == REST and pos0 == pos1:
                outcome = "HELD"
            elif vel0 != REST and vel1 == REST and pos0 == pos1:
                outcome = "BRAKED"
            elif (i == "A" and p.tick == 0 and (pos0, vel0) == ((16, 0, 64), REST)
                  and (pos1, vel1) == ((17, 0, 64), PARTIAL)):
                outcome = "H_NONSTATIONARY"
            else:
                raise AssertionError("outside G actual H domain")
            motion[i] = (outcome, 0)
        elif cmd == "COLLECT":
            assert i == "B" and pos0 == pos1 and vel0 == vel1 == REST
            regions = [r for r, v, z in zip(REGION_IDS, a["reach"], b["reach"], strict=True) if v and z]
            assert len(regions) == 1, "outside G actual collection domain"
            targets[i] = regions[0]
        else:
            raise AssertionError("unsealed command")
    assert set(targets) == set(IDS)
    return targets, motion


def settle(l, accepted, targets, motion):
    assert tuple(p.id for p in accepted) == IDS and set(targets) == set(IDS)
    assert set(motion) == {p.id for p in accepted if p.command != "COLLECT"}
    staged = ledger_ok(l)
    events, reports = [], {}
    for i in IDS:
        staged = add_reserve(staged, i, -1, spent=staged.spent+1)
        events.append(("upkeep", i, 1, staged))
    for p in accepted:
        i = p.id
        if p.command != "COLLECT":
            assert targets[i] is None and motion[i][1] == 0
            assert motion[i][0] in ({"MOVED", "MOVE_PARTIAL"} if p.command == "MOVE" else
                                   {"HELD", "BRAKED", "H_NONSTATIONARY"})
            reports[i] = motion[i]
            continue
        region = targets[i]
        field = {"L": "left", "R": "right"}[region]
        available = getattr(staged, field)
        if available > 0:
            staged = add_reserve(staged, i, 1, **{field: available-1})
            reports[i] = ("COLLECT_GRANTED", 1)
        else:
            reports[i] = ("NO_STOCK", 0)
        events.append(("collection", i, region, *reports[i], staged))
    assert set(reports) == set(IDS) and staged.spent == l.spent+2
    assert len(events) == 2+sum(p.command == "COLLECT" for p in accepted)
    for i in IDS:
        k = IDS.index(i)
        assert staged.reserve[k] == l.reserve[k]-1+reports[i][1]
    assert staged.left+staged.right == l.left+l.right-sum(r[1] for r in reports.values())
    return ledger_ok(staged), events, reports


def invoke_hook(kind, hook, packet, gate, route, counts, times):
    """One exact typed argument, after caller's actual acceptance or commit."""
    if hook is None:
        return
    before = gate.state()
    counts[kind] += 1
    start = now()
    try:
        assert hook(packet) is None
    except Exception:
        emit(kind+"_failure", root=gate.root, tick=gate.t, route=route, packet=packet)
        raise
    elapsed = now()-start
    times["hook_ns"] += elapsed
    assert gate.state() == before
    emit(kind, root=gate.root, tick=gate.t, route=route, packet=packet,
         invocation=counts[kind], hook_ns=elapsed)


def invoke(gate, route, selector, accepted_hook, counts, times):
    start = now()
    packet = gate.view(route)
    before = gate.state()
    assert route not in gate.accepted and not gate.sealed and not gate.settled
    times["admit_ns"] += now()-start
    counts["callback"] += 1
    counts["callback_"+route] += 1
    start = now()
    try:
        command = selector(packet)
    except Exception:
        emit("callback_failure", root=gate.root, tick=gate.t, route=route, source=packet)
        raise
    elapsed = now()-start
    times["callback_ns"] += elapsed
    start = now()
    assert gate.state() == before and packet is gate.view(route)
    if type(command) is not str or command not in D.COMMANDS:
        emit("callback_invalid", root=gate.root, tick=gate.t, route=route, source=packet)
        raise Rejected("ILLEGAL_COMMAND")
    proposal = Proposal(route, packet.tick, command, packet)
    emit("callback", root=gate.root, tick=gate.t, route=route, source=packet,
         returned_command=command, invocation=counts["callback"], callback_ns=elapsed)
    admitted = gate.submit(route, proposal)
    assert admitted is proposal is gate.accepted[route]
    counts["proposal"] += 1
    counts["init_source" if gate.t == 1 else "continuity"] += 1
    times["admit_ns"] += now()-start
    emit("accepted", root=gate.root, tick=gate.t, route=route, proposal=admitted)
    invoke_hook("bind", accepted_hook, admitted, gate, route, counts, times)


def run_world(scenario, actor_b, *, label, actor_a=allowed_command, on_accepted=None, on_commit=None):
    """Trusted stage-local callable. Each selector sees one Own; per-ID hook
    maps optionally supply callable(Proposal)/callable(Own). No evaluator context
    goes to any selector or hook. A fresh actor/session is required per root.
    Fixed horizon, no general authority or isolation from hostile Python.
    """
    assert scenario in ("blocked", "clear") and callable(actor_a) and callable(actor_b)
    assert type(label) is str and 1 <= len(label) <= 32
    root = (scenario, label)
    selectors = {"A": actor_a, "B": actor_b}
    accepts = {} if on_accepted is None else dict(on_accepted)
    receives = {} if on_commit is None else dict(on_commit)
    for hooks in (accepts, receives):
        assert set(hooks) <= set(IDS) and all(callable(h) for h in hooks.values())
    counts, times = Counter(init=2), Counter()
    wall_start = now()
    w, g = world_for(scenario), D.ReferenceGeometry()
    physics = D.ReferencePhysics(g)
    l = ledger_ok(Ledger((5, 5), (2, 2), 0, 1, 0, 0))
    previous, last = {i: "INIT" for i in IDS}, {i: ("NONE", 0) for i in IDS}
    start = now()
    cut = geometry_cut(w, g)
    assert cut["A"]["pose"] == (16 if scenario == "blocked" else 22, 0, 64)
    assert cut["B"]["pose"] == (0, 0, 64) and all(cut[i]["vel"] == REST for i in IDS)
    current = {i: own(i, 0, cut, l, previous[i], last[i]) for i in IDS}
    initial_b = current["B"]
    times["projection_ns"] += now()-start
    emit("init", root=root, physical=cut, ledger=l, own=tuple(current[i] for i in IDS))
    history = []
    for t in range(1, 4):
        start = now()
        source = geometry_cut(w, g)
        assert source == cut
        for i in IDS:
            assert current[i] == own(i, t-1, source, l, previous[i], last[i])
        times["projection_ns"] += now()-start
        start = now()
        gate = Gate(root, t, current)
        times["admit_ns"] += now()-start
        for i in IDS:
            invoke(gate, i, selectors[i], accepts.get(i), counts, times)
        start = now()
        assert counts["callback"] == counts["proposal"] == 2*t
        accepted = gate.seal()
        assert tuple(p.id for p in accepted) == IDS and all(p.source is current[p.id] for p in accepted)
        times["admit_ns"] += now()-start
        counts["precommit"] += 1
        emit("precommit", root=root, tick=t, physical=source, ledger=l, proposals=accepted, gate=gate.state())
        source_dump = w.model_dump_json()
        target = w.model_copy(deep=True)
        commands = {p.id: p.command for p in accepted}
        for o in target.objects:
            o.motion_start = (t-1)*DT
            o.motion = [D.Keyframe(time=0, velocity=(1., 0., 0.) if commands[o.id] == "MOVE" else ZERO)]
        target_dump = target.model_dump_json()
        counts["solver_call"] += 1
        emit("solver_start", root=root, tick=t, sealed_commands=commands, solver_call=counts["solver_call"])
        start = now()
        returned = physics.step(target, (t-1)*DT)
        solver_ns = now()-start
        times["solver_ns"] += solver_ns
        counts["solver"] += 1
        counts["object_step"] += len(returned.objects)
        try:
            assert w.model_dump_json() == source_dump and target.model_dump_json() == target_dump
            start = now()
            after = geometry_cut(returned, g)
            times["projection_ns"] += now()-start
        except Exception:
            emit("invalid_solver_return", root=root, tick=t, raw=D.raw_hex(returned), solver_ns=solver_ns,
                 next="UNKNOWN")
            raise
        emit("solver_return", root=root, tick=t, physical=after, solver_ns=solver_ns)
        try:
            start = now()
            targets, motion = classify_actual(source, after, accepted)
            times["settlement_ns"] += now()-start
            start = now()
            staged, events, reports = settle(l, accepted, targets, motion)
            times["ledger_ns"] += now()-start
            assert w.model_dump_json() == source_dump
            start = now()
            fresh = {i: own(i, t, after, staged, commands[i], reports[i]) for i in IDS}
            times["projection_ns"] += now()-start
            start = now()
            gate.finish(fresh)
            assert gate.sealed and gate.settled
            times["admit_ns"] += now()-start
        except Exception:
            emit("invalid_actual", root=root, tick=t, raw=D.raw_hex(returned), next="UNKNOWN")
            raise
        w, l, current, cut, previous, last = returned, staged, fresh, after, commands, reports
        delivered = tuple(actor_view(i, current[i]) for i in IDS)
        counts["commit"] += 1
        counts["fresh"] += len(delivered)
        emit("commit", root=root, tick=t, targets=targets, actual_motion_reports=motion,
             events=events, ledger=l, fresh=delivered, gate=gate.state())
        for i, f in zip(IDS, delivered, strict=True):
            assert f is current[i] and gate.settled
            invoke_hook("receive", receives.get(i), f, gate, i, counts, times)
            if t == 3 and i in receives:
                counts["terminal_receive"] += 1
        for p, f in zip(accepted, delivered, strict=True):
            counts[p.command] += 1
            counts[f.outcome] += 1
        for event in events:
            counts[event[0]] += 1
        history.append((accepted, delivered))
    times["residual_ns"] = now()-wall_start-sum(times.values())
    assert times["residual_ns"] >= 0
    emit("close", root=root, ledger=l, counts=counts, cost=times, next="UNKNOWN")
    return dict(init_b=initial_b, history=history, ledger=l, counts=counts, times=times)


class Diagnostic:
    """Assigned own-only policy with explicit pending/bind/receive checks.
    This test consumer is not a learned or alternate strategy.
    """
    def __init__(self, route):
        self.route = route
        self.selected = self.pending = self.last = None
        self.calls = self.binds = self.receives = 0

    def select(self, p):
        assert check_own(p).id == self.route and self.selected is self.pending is None
        assert (p.tick == 0 and self.last is None) or self.last is p
        command = allowed_command(p)
        self.selected = (p, command)
        self.calls += 1
        return command

    def on_accepted(self, p):
        assert type(p) is Proposal and p.id == self.route and self.pending is None
        assert self.selected is not None and p.source is self.selected[0] and p.command == self.selected[1]
        assert p.tick == p.source.tick
        self.pending, self.selected = p, None
        self.binds += 1

    def on_commit(self, f):
        assert check_own(f).id == self.route and self.pending is not None and self.selected is None
        assert f.tick == self.pending.tick+1 and f.previous == self.pending.command
        assert f.reserve == self.pending.source.reserve-1+f.amount
        self.last, self.pending = f, None
        self.receives += 1


def root_expectation(scenario, result):
    blocked = scenario == "blocked"
    b_expect = ((1, PARTIAL, "MOVE_PARTIAL", (None, None)),
                (1, REST, "BRAKED", (0, None)),
                (1, REST, "NO_STOCK", (0, None))) if blocked else (
                (2, MOVING, "MOVED", (None, None)),
                (2, REST, "BRAKED", (None, 1)),
                (2, REST, "COLLECT_GRANTED", (None, 0)))
    a_expect = ((17, PARTIAL, "H_NONSTATIONARY"), (17, REST, "BRAKED"), (17, REST, "HELD")) if blocked else (
                (22, REST, "HELD"),)*3
    expected_ledger = Ledger((2, 2), (2, 2), 0, 1, 0, 6) if blocked else Ledger((2, 3), (2, 2), 0, 0, 0, 6)
    good = len(result["history"]) == 3 and result["ledger"] == expected_ledger
    prior = None
    for t, (pp, fresh) in enumerate(result["history"], 1):
        a, b = fresh
        good &= (b.pose[0], b.velocity, b.outcome, b.local_stock) == b_expect[t-1]
        good &= (a.pose[0], a.velocity, a.outcome) == a_expect[t-1]
        good &= b.amount == int(not blocked and t == 3) and a.amount == 0
        good &= tuple(p.command for p in pp) == ("H", ("MOVE", "H", "COLLECT")[t-1])
        good &= all(p.command == f.previous and p.source.tick == t-1 and f.tick == t
                    for p, f in zip(pp, fresh, strict=True))
        if prior is not None:
            good &= all(p.source is f for p, f in zip(pp, prior, strict=True))
        prior = fresh
    return bool(good)


def run():
    emit("schema", version="W02-G", frozen_D_sha256=D_SHA, ids=IDS, q="1/64m; velocity q/second", dt=DT,
         regions=dict(zip(REGION_IDS, REGIONS, strict=True)), own_fields=Own._fields, local_stock_order=REGION_IDS,
         proposal_fields=Proposal._fields, ledger_fields=Ledger._fields,
         event_shapes=[("upkeep", "id", "amount", "ledger_after"),
                       ("collection", "id", "actual_region", "outcome", "amount", "ledger_after")],
         actor_callback="one Own -> one command; accepted Proposal hook; committed Own hook; terminal included",
         scope="finite legal receipt domain, no attribution or prediction")
    roots, checks = {}, []
    counts, times = Counter(), Counter()
    for scenario in ("blocked", "clear"):
        actors = {i: Diagnostic(i) for i in IDS}
        r = run_world(scenario, actors["B"].select, label="diagnostic", actor_a=actors["A"].select,
                      on_accepted={i: actors[i].on_accepted for i in IDS},
                      on_commit={i: actors[i].on_commit for i in IDS})
        roots[scenario] = r
        consumed = all(a.calls == a.binds == a.receives == 3 and a.selected is a.pending is None
                       and a.last is r["history"][-1][1][k] and a.last.tick == 3
                       for k, a in enumerate(actors.values()))
        ok = consumed and root_expectation(scenario, r)
        checks.append((scenario, ok))
        counts.update(r["counts"])
        times.update(r["times"])
        if not ok:
            emit("invalid_root", root=scenario, checks=checks, next="UNKNOWN")
            raise AssertionError("predeclared root failure; no further roots")
    same_initial = roots["blocked"]["init_b"] == roots["clear"]["init_b"]
    same_first = roots["blocked"]["history"][0][0][1] == roots["clear"]["history"][0][0][1]
    expected = Counter(init=4, init_source=4, continuity=8, callback=12, callback_A=6, callback_B=6,
                       proposal=12, bind=12, precommit=6, solver_call=6, solver=6, object_step=12,
                       commit=6, fresh=12, receive=12, terminal_receive=4, upkeep=12, collection=2,
                       MOVE=2, H=8, COLLECT=2, MOVED=1, MOVE_PARTIAL=1, H_NONSTATIONARY=1,
                       BRAKED=3, HELD=4, NO_STOCK=1, COLLECT_GRANTED=1)
    passed = counts == expected and all(ok for _, ok in checks) and same_initial and same_first
    emit("summary", roots=len(roots), counts=counts, expected_counts=expected, cost=times, checks=checks,
         same_B_initial=same_initial, same_B_first_selected_proposal=same_first,
         final_ledgers={s:r["ledger"] for s, r in roots.items()}, terminal_next_unknown=4,
         release=counts["release"], not_eligible=counts["NOT_ELIGIBLE"], complete_gate=passed,
         scope="actual selected partial/hold -> brake -> legal collection receipt, no private/cognitive claim")
    assert passed, "predeclared denominator or matched-source failure; no rerun"
