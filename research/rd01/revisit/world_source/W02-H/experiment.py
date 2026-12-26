"""W02-H joint world-side callable only. Not a B policy, standalone runner or actual."""
from collections import Counter
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import sys
import time

D_SHA = "ec40464ded952d7f5b9361d508395110ff9e7908bc20c3af0e061b2387dbde1e"
D_PATH = Path(__file__).resolve().parent.parent / "W02-D" / "experiment.py"
with D_PATH.open("rb") as f:
    raw = f.read(65537)
assert len(raw) <= 65536 and sha256(raw).hexdigest() == D_SHA
spec = spec_from_file_location("_genesis_rd02_w02h_frozen_w02d", D_PATH)
assert spec is not None and spec.loader is not None and spec.name not in sys.modules
D = module_from_spec(spec)
sys.modules[spec.name] = D
spec.loader.exec_module(D)
IDS, REGION_IDS, REGIONS = D.IDS, D.REGION_IDS, D.REGIONS
Own, Proposal, Ledger, Rejected = D.Own, D.Proposal, D.Ledger, D.Rejected
DT, ZERO, REST, MOVING = D.DT, D.ZERO, D.REST, D.MOVING
RETURNING = (-64, 0, 0)
COMMANDS = ("MOVE+", "MOVE-", "H", "COLLECT")
world_for, geometry_cut, emit = D.world_for, D.geometry_cut, D.emit
now = time.perf_counter_ns


def check_own(p):
    if not (type(p) is Own and type(p.id) is str and p.id in IDS and
            type(p.tick) is int and 0 <= p.tick <= 6 and type(p.reserve) is int and
            type(p.alive) is bool and p.alive and D.int_tuple(p.pose, 3) and
            D.int_tuple(p.velocity, 3) and p.pose[1:] == (0, 64) and
            type(p.local_stock) is tuple and len(p.local_stock) == 2 and
            all(v is None or type(v) is int and 0 <= v <= cap
                for v, cap in zip(p.local_stock, (1, 1), strict=True)) and
            p.ray is None and type(p.previous) is type(p.outcome) is str and type(p.amount) is int):
        raise Rejected("SCHEMA")
    x, v, s, t = p.pose[0], p.velocity, p.local_stock, p.tick
    k = (x, v, s, p.previous, p.outcome, p.amount)
    no = (None, None)
    l0, l1, r1, r0 = (0, None), (1, None), (None, 1), (None, 0)
    if p.id == "B":
        allowed = (
            ((0, REST, l1, "INIT", "NONE", 0),),
            ((2, MOVING, no, "MOVE+", "MOVED", 0),),
            ((2, REST, r1, "H", "BRAKED", 0),),
            ((2, REST, r0, "COLLECT", "COLLECT_GRANTED", 1),),
            ((0, RETURNING, no, "MOVE-", "MOVED", 0), (2, REST, r0, "H", "HELD", 0)),
            ((0, REST, l0, "H", "BRAKED", 0), (0, REST, l1, "H", "BRAKED", 0),
             (2, REST, r0, "H", "HELD", 0)),
            ((0, REST, l0, "H", "HELD", 0), (0, REST, l1, "H", "HELD", 0),
             (0, REST, l0, "COLLECT", "NO_STOCK", 0),
             (0, REST, l0, "COLLECT", "COLLECT_GRANTED", 1),
             (2, REST, r0, "H", "HELD", 0), (2, REST, r0, "COLLECT", "NO_STOCK", 0)))
        reserve = 7-t+int(t>=3)+(p.amount if t==6 else 0)
    else:
        far_init = (-44, REST, no, "INIT", "NONE", 0)
        far_c = (-44, REST, no, "COLLECT", "NOT_ELIGIBLE", 0)
        near_c = (-22, REST, l0, "COLLECT", "NO_STOCK", 0)
        allowed = (
            ((-22, REST, l1, "INIT", "NONE", 0), far_init),
            ((-22, REST, l0, "COLLECT", "COLLECT_GRANTED", 1), far_c),
            (near_c, far_c), (near_c, far_c), (near_c, far_c),
            (near_c, far_c), (near_c, far_c))
        reserve = 7-t+int(t>=1 and x==-22)
    if k not in allowed[t] or p.reserve != reserve:
        raise Rejected("OWN_DOMAIN")
    return p


def actor_view(route, p):
    assert check_own(p).id == route and not hasattr(p, "__dict__")
    return p


def allowed_commands(p):
    """Exact stage-local legal alternatives, not the B selector."""
    check_own(p)
    if p.tick == 6:
        raise Rejected("TERMINAL")
    if p.id == "A":
        return ("COLLECT",)
    return (("MOVE+",), ("H",), ("COLLECT",), ("MOVE-", "H"), ("H",), ("H", "COLLECT"))[p.tick]


def collect_a(p):
    assert check_own(p).id == "A" and allowed_commands(p) == ("COLLECT",)
    return "COLLECT"


class Gate(D.Gate):
    """Only unchanged D.state and seal are inherited; H-local exact admission."""
    def __init__(self, root, t, sources):
        self.root, self.t = root, t
        self.sources = dict(sources)
        assert 1 <= t <= 6 and set(self.sources) == set(IDS)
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
        if p.command not in allowed_commands(source):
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


def ledger_ok(l):
    assert type(l) is Ledger and len(l.reserve) == len(l.body) == 2 and l.body == (2, 2)
    cells = (*l.reserve, *l.body, l.left, l.right, l.unreleased, l.spent)
    assert all(type(v) is int and v >= 0 for v in cells) and sum(cells) == 20
    assert all(v > 0 for v in l.reserve) and l.left <= 1 and l.right <= 1 and l.unreleased == 0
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
    """Actual post-solver signed controls and strict local rest/reach only."""
    targets, motion = {}, {}
    for p in accepted:
        i, cmd = p.id, p.command
        a, b = source[i], returned[i]
        assert p.source.pose == a["pose"] and p.source.velocity == a["vel"]
        pos0, vel0, pos1, vel1 = a["pose"], a["vel"], b["pose"], b["vel"]
        assert a["geo"] == a["reach"] or vel0 != REST
        if cmd in ("MOVE+", "MOVE-"):
            assert i == "B" and vel0 == REST
            start, end, v, tick = (0, 2, MOVING, 0) if cmd == "MOVE+" else (2, 0, RETURNING, 3)
            assert p.tick == tick and pos0 == (start, 0, 64)
            assert pos1 == (end, 0, 64) and vel1 == v, "actual signed MOVE failed"
            assert b["reach"] == (False, False)
            targets[i] = None
            motion[i] = ("MOVED", 0)
        elif cmd == "H":
            assert i == "B" and pos0 == pos1 and vel1 == REST, "actual H failed"
            targets[i] = None
            motion[i] = ("HELD" if vel0 == REST else "BRAKED", 0)
        elif cmd == "COLLECT":
            assert pos0 == pos1 and vel0 == vel1 == REST, "actual collection rest failed"
            regions = [r for r,v,z in zip(REGION_IDS,a["reach"],b["reach"],strict=True) if v and z]
            assert len(regions) <= 1
            if i == "B":
                assert len(regions) == 1
            targets[i] = regions[0] if regions else None
        else:
            raise AssertionError("unsealed command")
    assert set(targets) == set(IDS)
    return targets, motion


def settle(l, accepted, targets, motion_reports):
    """One prospective immutable world ledger, A-then-B; all events conserving Q20; no release."""
    assert tuple(p.id for p in accepted) == IDS and set(targets) == set(IDS)
    assert set(motion_reports) == {p.id for p in accepted if p.command != "COLLECT"}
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
            assert targets[i] is None
            assert motion_reports[i][1] == 0 and motion_reports[i][0] in (
                {"MOVED"} if p.command in ("MOVE+", "MOVE-") else {"BRAKED", "HELD"})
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
    assert len(events) == 2+sum(p.command == "COLLECT" for p in accepted)
    assert staged.spent == l.spent+2
    for i in IDS:
        k = IDS.index(i)
        assert staged.reserve[k] == l.reserve[k]-1+reports[i][1]
    assert staged.left+staged.right+staged.unreleased == l.left+l.right+l.unreleased-sum(r[1] for r in reports.values())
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
    if type(command) is not str or command not in COMMANDS:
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


def run_world(scenario, actor_b, *, label, actor_a=collect_a, on_accepted, on_commit):
    """Trusted stage-local callable. Each selector sees one Own; per-ID hook
    maps must supply both actors with callable(Proposal)/callable(Own). No evaluator context
    goes to any selector or hook. A fresh actor/session is required per root.
    Fixed horizon, no general authority or isolation from hostile Python.
    """
    assert scenario in ("near", "far") and callable(actor_a) and callable(actor_b)
    assert type(label) is str and 1 <= len(label) <= 32
    root = (scenario, label)
    selectors = {"A": actor_a, "B": actor_b}
    accepts = dict(on_accepted)
    receives = dict(on_commit)
    for hooks in (accepts, receives):
        assert set(hooks) == set(IDS) and all(callable(h) for h in hooks.values())
    counts, times = Counter(init=2), Counter()
    wall_start = now()
    w, g = world_for(scenario), D.ReferenceGeometry()
    physics = D.ReferencePhysics(g)
    l = ledger_ok(Ledger((7, 7), (2, 2), 1, 1, 0, 0))
    previous, last = {i: "INIT" for i in IDS}, {i: ("NONE", 0) for i in IDS}
    start = now()
    cut = geometry_cut(w, g)
    assert cut["A"]["pose"] == (-22 if scenario == "near" else -44, 0, 64)
    assert cut["B"]["pose"] == (0, 0, 64) and all(cut[i]["vel"] == REST for i in IDS)
    current = {i: own(i, 0, cut, l, previous[i], last[i]) for i in IDS}
    initial_b = current["B"]
    times["projection_ns"] += now()-start
    emit("init", stage="W02-H", root=root, physical=cut, ledger=l, own=tuple(current[i] for i in IDS))
    history = []
    for t in range(1, 7):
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
            invoke(gate, i, selectors[i], accepts[i], counts, times)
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
            o.motion = [D.Keyframe(time=0, velocity={"MOVE+": (1., 0., 0.), "MOVE-": (-1., 0., 0.),
                                                                "H": ZERO, "COLLECT": ZERO}[commands[o.id]])]
        target_dump = target.model_dump_json()
        counts["solver_call"] += 1
        emit("solver_start", root=root, tick=t, sealed_commands=commands, solver_call=counts["solver_call"])
        start = now()
        try:
            returned = physics.step(target, (t-1)*DT)
        except Exception:
            emit("solver_failure", root=root, tick=t, next="UNKNOWN")
            raise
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
            invoke_hook("receive", receives[i], f, gate, i, counts, times)
            if t == 6:
                counts["terminal_receive"] += 1
        for p, f in zip(accepted, delivered, strict=True):
            counts[p.command] += 1
            counts[f.outcome] += 1
        for event in events:
            counts[event[0]] += 1
        history.append((accepted, delivered))
    assert counts["callback"] == counts["proposal"] == counts["bind"] == counts["receive"] == counts["fresh"] == 12
    assert counts["solver_call"] == counts["solver"] == counts["commit"] == 6
    assert counts["terminal_receive"] == 2 and counts["init_source"] == 2 and counts["continuity"] == 10
    times["residual_ns"] = now()-wall_start-sum(times.values())
    assert times["residual_ns"] >= 0
    emit("close", root=root, ledger=l, counts=counts, cost=times, next="UNKNOWN")
    return dict(init_b=initial_b, history=history, ledger=l, counts=counts, times=times)


def assess_arm(arm, result):
    """Evaluator-only, never called by an actor. Preserve mismatch and stop."""
    assert arm in ("near", "far") and len(result["history"]) == 6
    aseq, bseq, commands = [], [], []
    previous = None
    travel_q = 0
    for t, (accepted, fresh) in enumerate(result["history"], 1):
        assert tuple(p.id for p in accepted) == tuple(f.id for f in fresh) == IDS
        assert accepted[0].command == "COLLECT"
        for k, (p, f) in enumerate(zip(accepted, fresh, strict=True)):
            assert check_own(p.source).tick == p.tick == t-1 and check_own(f).tick == t
            assert p.source.id == p.id == f.id and p.command == f.previous
            assert p.command in allowed_commands(p.source)
            assert f.reserve == p.source.reserve-1+f.amount
            if previous is not None:
                assert p.source is previous[k]
        if t == 1:
            assert accepted[1].source is result["init_b"]
        travel_q += abs(fresh[1].pose[0]-accepted[1].source.pose[0])
        aseq.append(fresh[0]); bseq.append(fresh[1]); commands.append(accepted[1].command)
        previous = fresh
    l = ledger_ok(result["ledger"])
    near = arm == "near"
    cmds = tuple(commands)
    aout, bout = tuple(x.outcome for x in aseq), tuple(x.outcome for x in bseq)
    grant_a, grant_b = sum(x.amount for x in aseq), sum(x.amount for x in bseq)
    expected_commands = ("MOVE+", "H", "COLLECT", "MOVE-", "H", "H" if near else "COLLECT")
    expected_a = (("COLLECT_GRANTED",) + ("NO_STOCK",)*5) if near else ("NOT_ELIGIBLE",)*6
    expected_b = ("MOVED", "BRAKED", "COLLECT_GRANTED", "MOVED", "BRAKED",
                  "HELD" if near else "COLLECT_GRANTED")
    expected_stock = ((None,None), (None,1), (None,0), (None,None), (0 if near else 1,None), (0,None))
    matches = (cmds == expected_commands and aout == expected_a and bout == expected_b
               and tuple(x.local_stock for x in bseq) == expected_stock
               and tuple(x.pose[0] for x in bseq) == (2,2,2,0,0,0)
               and tuple(x.velocity for x in bseq) == (MOVING,REST,REST,RETURNING,REST,REST)
               and grant_a == int(near) and grant_b == (1 if near else 2) and travel_q == 4
               and l.reserve == ((2,2) if near else (1,3)) and l.spent == 12
               and l.left == l.right == l.unreleased == 0)
    return dict(arm=arm, predicted_match=matches, commands=cmds, A_outcomes=aout, B_outcomes=bout,
                B_return_observation=bseq[4].local_stock, B_original_L=result["init_b"].local_stock,
                B_travel_q=travel_q, A_actual_grant=grant_a, B_actual_grant=grant_b,
                terminal_reserve=l.reserve, remaining_L=l.left, remaining_R=l.right,
                spent=l.spent, solver=result["counts"]["solver"])
