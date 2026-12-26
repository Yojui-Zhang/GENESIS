"""W02-I world-side callable only. No B policy, standalone runner or actual here."""
from collections import Counter
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import sys

G_SHA = "81d9cc1082b5d1b4ca3d808717b20e76496635753cf67fb10ca0e1a5296af988"
G_PATH = Path(__file__).resolve().parent.parent / "W02-G" / "experiment.py"
with G_PATH.open("rb") as f:
    raw = f.read(65537)
assert len(raw) <= 65536 and sha256(raw).hexdigest() == G_SHA
spec = spec_from_file_location("_genesis_rd02_w02i_frozen_w02g", G_PATH)
assert spec is not None and spec.loader is not None and spec.name not in sys.modules
G = module_from_spec(spec)
sys.modules[spec.name] = G
spec.loader.exec_module(G)
D, IDS, REGION_IDS = G.D, G.IDS, G.REGION_IDS
Own, Proposal, Ledger, Rejected = G.Own, G.Proposal, G.Ledger, G.Rejected
DT, ZERO, REST, MOVING, PARTIAL = G.DT, G.ZERO, G.REST, G.MOVING, G.PARTIAL
world_for, geometry_cut, ledger_ok, settle = G.world_for, G.geometry_cut, G.ledger_ok, G.settle
emit, invoke, invoke_hook, now = G.emit, G.invoke, G.invoke_hook, G.now
ASSIGNED_X_Q = 2  # original external target, not the retry command's nominal endpoint


def check_own(p):
    if not (type(p) is Own and type(p.id) is str and p.id in IDS and
            type(p.tick) is int and 0 <= p.tick <= 4 and type(p.reserve) is int and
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
            ((2, PARTIAL, no, "MOVE", "MOVE_PARTIAL", 0), (2, REST, r1, "H", "BRAKED", 0),
             (1, REST, l0, "H", "BRAKED", 0)),
            ((2, REST, r1, "H", "BRAKED", 0), (2, REST, r1, "H", "HELD", 0),
             (1, REST, l0, "H", "HELD", 0)),
            ((2, REST, r0, "COLLECT", "COLLECT_GRANTED", 1), (1, REST, l0, "COLLECT", "NO_STOCK", 0)))
    else:
        allowed = (
            ((16, REST, r1, "INIT", "NONE", 0), (22, REST, r1, "INIT", "NONE", 0)),
            ((17, PARTIAL, no, "H", "H_NONSTATIONARY", 0), (22, REST, r1, "H", "HELD", 0)),
            ((18, PARTIAL, no, "H", "H_NONSTATIONARY", 0), (22, REST, r1, "H", "HELD", 0),
             (17, REST, r1, "H", "BRAKED", 0)),
            ((18, REST, r1, "H", "BRAKED", 0), (22, REST, r1, "H", "HELD", 0),
             (17, REST, r1, "H", "HELD", 0)),
            ((18, REST, r0, "H", "HELD", 0), (22, REST, r0, "H", "HELD", 0),
             (17, REST, r1, "H", "HELD", 0)))
    if k not in allowed[t] or p.reserve != 5-t+p.amount:
        raise Rejected("OWN_DOMAIN")
    return p


def actor_view(route, p):
    assert check_own(p).id == route and not hasattr(p, "__dict__")
    return p


def allowed_commands(p):
    """Legal domain, not B's selector. No evaluator or other-actor inputs."""
    check_own(p)
    if p.tick == 4:
        raise Rejected("TERMINAL")
    if p.id == "A":
        return ("H",)
    if p.tick == 0:
        return ("MOVE",)
    if p.tick == 1 and p.outcome == "MOVE_PARTIAL" and p.pose[0] < ASSIGNED_X_Q:
        return ("MOVE", "H")
    if p.tick in (1, 2):
        return ("H",)
    return ("COLLECT",)


def hold_a(p):
    assert check_own(p).id == "A" and allowed_commands(p) == ("H",)
    return "H"


class Gate(D.Gate):
    """Only unchanged D.state and seal are inherited; I-local exact admission."""
    def __init__(self, root, t, sources):
        self.root, self.t = root, t
        self.sources = dict(sources)
        assert 1 <= t <= 4 and set(self.sources) == set(IDS)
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
            assert i == "B" and (p.tick, pos0, vel0) in (
                (0, (0, 0, 64), REST), (1, (1, 0, 64), PARTIAL))
            # Command-relative free +2q is NOT the original fixed assigned x=2q goal.
            dx = pos1[0] - pos0[0]
            if p.tick == 0 and dx == 2 and vel1 == MOVING:
                outcome = "MOVED"
            elif dx == 1 and vel1 == PARTIAL:
                outcome = "MOVE_PARTIAL"
            else:
                raise AssertionError("outside I actual MOVE domain")
            assert b["reach"] == (False, False)
            motion[i] = (outcome, 0)
        elif cmd == "H":
            if vel0 == vel1 == REST and pos0 == pos1:
                outcome = "HELD"
            elif vel0 != REST and vel1 == REST and pos0 == pos1:
                outcome = "BRAKED"
            elif i == "A" and (p.tick, pos0, vel0, pos1, vel1) in (
                    (0, (16, 0, 64), REST, (17, 0, 64), PARTIAL),
                    (1, (17, 0, 64), PARTIAL, (18, 0, 64), PARTIAL)):
                outcome = "H_NONSTATIONARY"
            else:
                raise AssertionError("outside I actual H domain")
            motion[i] = (outcome, 0)
        elif cmd == "COLLECT":
            assert i == "B" and pos0 == pos1 and vel0 == vel1 == REST
            regions = [r for r, v, z in zip(REGION_IDS, a["reach"], b["reach"], strict=True) if v and z]
            assert len(regions) == 1, "outside I actual collection domain"
            targets[i] = regions[0]
        else:
            raise AssertionError("unsealed command")
    assert set(targets) == set(IDS)
    return targets, motion


def run_world(scenario, actor_b, *, label, actor_a=hold_a, on_accepted, on_commit):
    """Trusted stage-local callable. Each selector sees one Own; per-ID hook
    maps must supply both actors with callable(Proposal)/callable(Own). No evaluator context
    goes to any selector or hook. A fresh actor/session is required per root.
    Fixed horizon, no general authority or isolation from hostile Python.
    """
    assert scenario in ("blocked", "clear") and callable(actor_a) and callable(actor_b)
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
    l = ledger_ok(Ledger((5, 5), (2, 2), 0, 1, 0, 0))
    previous, last = {i: "INIT" for i in IDS}, {i: ("NONE", 0) for i in IDS}
    start = now()
    cut = geometry_cut(w, g)
    assert cut["A"]["pose"] == (16 if scenario == "blocked" else 22, 0, 64)
    assert cut["B"]["pose"] == (0, 0, 64) and all(cut[i]["vel"] == REST for i in IDS)
    current = {i: own(i, 0, cut, l, previous[i], last[i]) for i in IDS}
    initial_b = current["B"]
    times["projection_ns"] += now()-start
    emit("init", stage="W02-I", assigned_x_q=ASSIGNED_X_Q, root=root, physical=cut, ledger=l, own=tuple(current[i] for i in IDS))
    history = []
    for t in range(1, 5):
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
            o.motion = [D.Keyframe(time=0, velocity=(1., 0., 0.) if commands[o.id] == "MOVE" else ZERO)]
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
            if t == 4:
                counts["terminal_receive"] += 1
        for p, f in zip(accepted, delivered, strict=True):
            counts[p.command] += 1
            counts[f.outcome] += 1
        for event in events:
            counts[event[0]] += 1
        history.append((accepted, delivered))
    assert counts["callback"] == counts["proposal"] == counts["bind"] == counts["receive"] == counts["fresh"] == 8
    assert counts["solver_call"] == counts["solver"] == counts["commit"] == 4
    assert counts["terminal_receive"] == 2 and counts["init_source"] == 2 and counts["continuity"] == 6
    times["residual_ns"] = now()-wall_start-sum(times.values())
    assert times["residual_ns"] >= 0
    emit("close", root=root, ledger=l, counts=counts, cost=times, next="UNKNOWN")
    return dict(init_b=initial_b, history=history, ledger=l, counts=counts, times=times)


def assess_arm(arm, result):
    """Evaluator-only: realized metrics and match vs prereg; never called by an actor.
    The joint driver must retain a mismatch, stop at it, and never retry.
    """
    plans = {
        "blocked-retry": (("MOVE", "MOVE", "H", "COLLECT"),
                          ("MOVE_PARTIAL", "MOVE_PARTIAL", "BRAKED", "COLLECT_GRANTED"),
                          ("H_NONSTATIONARY", "H_NONSTATIONARY", "BRAKED", "HELD"),
                          2, PARTIAL, 2, (None, 1), 1, 2, 0),
        "clear-normal": (("MOVE", "H", "H", "COLLECT"),
                         ("MOVED", "BRAKED", "HELD", "COLLECT_GRANTED"),
                         ("HELD",)*4, 2, REST, 2, (None, 1), 1, 2, 0),
        "blocked-no-retry": (("MOVE", "H", "H", "COLLECT"),
                             ("MOVE_PARTIAL", "BRAKED", "HELD", "NO_STOCK"),
                             ("H_NONSTATIONARY", "BRAKED", "HELD", "HELD"),
                             1, REST, 1, (0, None), 0, 1, 1)}
    plan = plans[arm]
    assert len(result["history"]) == 4
    aseq, bseq, commands = [], [], []
    previous = None
    for t, (accepted, fresh) in enumerate(result["history"], 1):
        assert tuple(p.id for p in accepted) == tuple(f.id for f in fresh) == IDS
        assert accepted[0].command == "H"
        for k, (p, f) in enumerate(zip(accepted, fresh, strict=True)):
            assert check_own(p.source).tick == p.tick == t-1 and check_own(f).tick == t
            assert p.source.id == p.id == f.id and p.command == f.previous
            assert f.reserve == p.source.reserve-1+f.amount
            if previous is not None:
                assert p.source is previous[k]
        if t == 1:
            assert accepted[1].source is result["init_b"]
        aseq.append(fresh[0]); bseq.append(fresh[1]); commands.append(accepted[1].command)
        previous = fresh
    l = ledger_ok(result["ledger"])
    cmds = tuple(commands)
    aout, bout = tuple(x.outcome for x in aseq), tuple(x.outcome for x in bseq)
    grant = sum(x.amount for x in bseq)
    observed = (cmds, bout, aout, bseq[1].pose[0], bseq[1].velocity,
                bseq[2].pose[0], bseq[2].local_stock, grant, bseq[3].reserve, l.right)
    matches = (observed == plan and l.reserve == (1,bseq[3].reserve) and l.spent == 8
               and aseq[-1].reserve == 1 and sum(x.amount for x in aseq) == 0)
    return dict(arm=arm, predicted_match=matches, commands=cmds, B_outcomes=bout, A_outcomes=aout,
                goal_x_q=ASSIGNED_X_Q, post2_position_goal=bseq[1].pose[0] == ASSIGNED_X_Q,
                post2_velocity=bseq[1].velocity, post3_position_goal=bseq[2].pose[0] == ASSIGNED_X_Q,
                post3_stock=bseq[2].local_stock, B_actual_grant=grant, terminal_reserve=l.reserve,
                remaining_R=l.right, spent=l.spent, solver=result["counts"]["solver"])
