"""W02-E four real ticks with one trusted Own-to-command callback per actor/cut."""
from collections import Counter
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
from itertools import product
from pathlib import Path
import json
import sys
import time

D_SHA = "ec40464ded952d7f5b9361d508395110ff9e7908bc20c3af0e061b2387dbde1e"
D_PATH = Path(__file__).resolve().parent.parent / "W02-D" / "experiment.py"
with D_PATH.open("rb") as f:
    d_source = f.read(65537)
assert len(d_source) <= 65536 and sha256(d_source).hexdigest() == D_SHA
spec = spec_from_file_location("_genesis_rd02_w02e_frozen_w02d", D_PATH)
assert spec is not None and spec.loader is not None and spec.name not in sys.modules
D = module_from_spec(spec)
sys.modules[spec.name] = D
spec.loader.exec_module(D)

IDS, REGION_IDS, REGIONS = D.IDS, D.REGION_IDS, D.REGIONS
COMMANDS, COLLECTION = D.COMMANDS, D.COLLECTION
DT, ZERO, REST, MOVING = D.DT, D.ZERO, D.REST, D.MOVING
Own, Proposal, Ledger, Rejected = D.Own, D.Proposal, D.Ledger, D.Rejected
CAP = 192*1024
LOG_BYTES = 0


def emit(kind, **fields):
    global LOG_BYTES
    line = json.dumps(dict(kind=kind, **fields), sort_keys=True, separators=(",", ":"), allow_nan=False)
    size = len(line.encode("ascii"))+1
    assert size <= 8192 and LOG_BYTES+size <= CAP, "trace cap"
    LOG_BYTES += size
    print(line, flush=True)


def check_own(p):
    if not (type(p) is Own and type(p.id) is str and p.id in IDS and type(p.tick) is int and 0 <= p.tick <= 4 and
            type(p.reserve) is int and p.reserve > 0 and type(p.alive) is bool and p.alive and
            D.int_tuple(p.pose, 3) and D.int_tuple(p.velocity, 3) and type(p.local_stock) is tuple and
            len(p.local_stock) == 2 and all(v is None or type(v) is int and 0 <= v <= cap
                                            for v, cap in zip(p.local_stock, (4, 1), strict=True)) and
            p.ray is None and type(p.previous) is type(p.outcome) is str and type(p.amount) is int):
        raise Rejected("SCHEMA")
    valid = ((p.tick == 0 and p.previous == "INIT" and p.outcome == "NONE" and p.amount == 0) or
             (p.tick > 0 and ((p.previous == "COLLECT" and p.outcome in COLLECTION and
                              p.amount == int(p.outcome == "COLLECT_GRANTED")) or
                             (p.previous == "MOVE" and p.outcome == "MOVED" and p.amount == 0) or
                             (p.previous == "H" and p.outcome in ("BRAKED", "HELD") and p.amount == 0))))
    if not valid:
        raise Rejected("SCHEMA")
    return p


def actor_view(route, p):
    assert check_own(p).id == route and not hasattr(p, "__dict__")
    return p


class Gate(D.Gate):
    """Inherit unchanged D state/seal, extend only validator domain and finish."""
    def __init__(self, root, t, sources):
        self.root, self.t = root, t
        self.sources = dict(sources)
        assert set(self.sources) == set(IDS)
        assert all(check_own(p).id == i and p.tick == t-1 for i, p in self.sources.items())
        self.accepted = {}
        self.sealed = self.settled = False

    def view(self, route):
        return actor_view(route, self.sources[route])

    def submit(self, route, p):
        if self.sealed or self.settled:
            raise Rejected("CLOSED")
        if not (type(p) is Proposal and type(p.id) is type(p.command) is str and
                type(p.tick) is int and 0 <= p.tick <= 3):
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

    def finish(self, fresh):
        assert self.sealed and not self.settled and set(fresh) == set(IDS)
        for i in IDS:
            p = self.accepted[i]
            f = check_own(fresh[i])
            assert f.id == i and f.tick == p.tick+1 and f.previous == p.command
            assert f.reserve == p.source.reserve-1+f.amount
        self.settled = True


def fixed_selector(commands):
    """Independent assigned diagnostic policy, no evaluator context argument."""
    commands = tuple(commands)
    assert len(commands) == 4 and all(type(c) is str and c in COMMANDS for c in commands)
    def select(p):
        check_own(p)
        assert 0 <= p.tick < len(commands)
        return commands[p.tick]
    return select


def allowed_b(p):
    if p.tick == 0:
        assert p.previous == "INIT"
        return ("COLLECT",)
    if p.tick == 1:
        assert p.previous == "COLLECT"
        return ("COLLECT", "MOVE")
    if p.tick == 2:
        assert p.previous in ("COLLECT", "MOVE")
        return ("H",) if p.previous == "MOVE" else ("COLLECT",)
    assert p.tick == 3 and p.previous in ("H", "COLLECT")
    return ("COLLECT",)


def ledger_ok(l):
    assert type(l) is Ledger and len(l.reserve) == len(l.body) == 2 and l.body == (2, 2)
    cells = (*l.reserve, *l.body, l.left, l.right, l.unreleased, l.spent)
    assert all(type(v) is int and v >= 0 for v in cells) and sum(cells) == 19
    assert all(v > 0 for v in l.reserve) and l.left <= 4 and l.right <= 1 and l.unreleased <= 3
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
    held = tuple(p for p in accepted if p.command == "H" and source[p.id]["vel"] == REST)
    regular = tuple(p for p in accepted if p not in held)
    targets, motion = D.classify_actual(source, returned, regular)
    for p in held:
        i = p.id
        a, b = source[i], returned[i]
        assert i == "A" and p.tick == 0, "outside E held-at-rest scope"
        assert a["pose"] == b["pose"] and a["vel"] == b["vel"] == REST, "actual HELD failed"
        targets[i] = None
        motion[i] = ("HELD", 0)
    assert set(targets) == set(IDS)
    return targets, motion


def settle(l, t, accepted, targets, motion):
    assert tuple(p.id for p in accepted) == IDS and set(targets) == set(IDS)
    assert set(motion) == {p.id for p in accepted if p.command != "COLLECT"}
    staged = ledger_ok(l)
    events, reports = [], {}
    for i in IDS:
        staged = add_reserve(staged, i, -1, spent=staged.spent+1)
        events.append(("upkeep", i, 1, staged))
    for p in accepted:
        i = p.id
        assert i not in reports
        if p.command != "COLLECT":
            assert targets[i] is None and motion[i][1] == 0
            assert motion[i][0] in ({"MOVED"} if p.command == "MOVE" else {"HELD", "BRAKED"})
            reports[i] = motion[i]
            continue
        region = targets[i]
        if region is None:
            reports[i] = ("NOT_ELIGIBLE", 0)
        else:
            assert region in REGION_IDS
            field = {"L": "left", "R": "right"}[region]
            available = getattr(staged, field)
            if available > 0:
                staged = add_reserve(staged, i, 1, **{field: available-1})
                reports[i] = ("COLLECT_GRANTED", 1)
            else:
                reports[i] = ("NO_STOCK", 0)
        events.append(("collection", i, region, *reports[i], staged))
    if t <= 3:
        assert staged.unreleased > 0
        staged = ledger_ok(staged._replace(left=staged.left+1, unreleased=staged.unreleased-1))
        events.append(("release", "L", 1, staged))
    assert set(reports) == set(IDS)
    assert len(events) == 2+sum(p.command == "COLLECT" for p in accepted)+int(t <= 3)
    assert staged.spent == l.spent+2
    for i in IDS:
        k = IDS.index(i)
        assert staged.reserve[k] == l.reserve[k]-1+reports[i][1]
    assert staged.left+staged.right+staged.unreleased == l.left+l.right+l.unreleased-sum(r[1] for r in reports.values())
    return ledger_ok(staged), events, reports


def invoke(gate, route, selector, counts):
    """Exactly one actual call at this cutoff; callback receives one Own only."""
    start = time.perf_counter_ns()
    packet = gate.view(route)
    before = gate.state()
    assert route not in gate.accepted and not gate.sealed and not gate.settled
    admit_ns = time.perf_counter_ns()-start
    counts["callback"] += 1
    counts["callback_"+route] += 1
    start = time.perf_counter_ns()
    try:
        command = selector(packet)
    except Exception:
        emit("callback_failure", root=gate.root, tick=gate.t, route=route, source=packet,
             invocation=counts["callback"])
        raise
    callback_ns = time.perf_counter_ns()-start
    start = time.perf_counter_ns()
    assert gate.state() == before and packet == gate.view(route)
    if type(command) is not str or command not in COMMANDS:
        emit("callback_invalid", root=gate.root, tick=gate.t, route=route, source=packet,
             invocation=counts["callback"], reason="unsupported command/type")
        raise Rejected("ILLEGAL_COMMAND")
    if route == "B":
        assert command in allowed_b(packet), "command outside E choice window"
    else:
        assert command in ("COLLECT", "H")
    proposal = Proposal(route, packet.tick, command, packet)
    assert gate.submit(route, proposal) is None
    counts["proposal"] += 1
    counts["init_source" if gate.t == 1 else "continuity"] += 1
    admit_ns += time.perf_counter_ns()-start
    emit("callback", root=gate.root, tick=gate.t, route=route, invocation=counts["callback"],
         source=packet, returned_command=command, admitted=True, callback_ns=callback_ns)
    return admit_ns, callback_ns


def run_world(scenario, actor_b, *, label):
    """Trusted evaluator entry: four actual ticks, B selector(Own)->command.

    Scenario/label are evaluator-only; caller must supply a fresh legal selector
    for each run. Not a hostile isolation boundary or general authority/API.
    The actor receives actual committed own receipts at t0..3 only; the returned
    evaluator audit is not passed to either selector.
    """
    assert scenario in ("N", "F", "H") and callable(actor_b)
    assert type(label) is str and 1 <= len(label) <= 32
    root = (scenario, label)
    selectors = {"A": fixed_selector(("H", "COLLECT", "COLLECT", "COLLECT") if scenario == "H" else ("COLLECT",)*4),
                 "B": actor_b}
    w = D.world_for("far" if scenario == "F" else "near")
    g = D.ReferenceGeometry()
    physics = D.ReferencePhysics(g)
    l = ledger_ok(Ledger((5, 5), (2, 2), 1, 1, 3, 0))
    previous = {i: "INIT" for i in IDS}
    last = {i: ("NONE", 0) for i in IDS}
    start = time.perf_counter_ns()
    initial = D.geometry_cut(w, g)
    assert initial["A"]["pose"] == (-44 if scenario == "F" else -22, 0, 64)
    assert initial["B"]["pose"] == (0, 0, 64) and all(initial[i]["vel"] == REST for i in IDS)
    current = {i: own(i, 0, initial, l, previous[i], last[i]) for i in IDS}
    initial_projection_ns = time.perf_counter_ns()-start
    init_b = current["B"]
    assert init_b.local_stock == (1, None)
    emit("init", root=root, physical=initial, ledger=l, own=[current[i] for i in IDS], projection_ns=initial_projection_ns)
    counts = Counter(init=2)
    times = Counter(projection_ns=initial_projection_ns)
    gains = Counter({i:0 for i in IDS})
    history = []
    current_cut = initial
    for t in range(1, 5):
        start = time.perf_counter_ns()
        source = D.geometry_cut(w, g)
        assert source == current_cut
        for i in IDS:
            assert current[i] == own(i, t-1, source, l, previous[i], last[i])
        projection_ns = time.perf_counter_ns()-start
        start = time.perf_counter_ns()
        gate = Gate(root, t, current)
        admit_ns = time.perf_counter_ns()-start
        callback_ns = 0
        for i in IDS:
            admitted, called = invoke(gate, i, selectors[i], counts)
            admit_ns += admitted
            callback_ns += called
        assert counts["callback"] == counts["proposal"] == 2*t
        assert counts["callback_A"] == counts["callback_B"] == t
        start = time.perf_counter_ns()
        accepted = gate.seal()
        assert tuple(p.id for p in accepted) == IDS and all(p.source == current[p.id] for p in accepted)
        admit_ns += time.perf_counter_ns()-start
        emit("precommit", root=root, tick=t, physical=source, ledger=l, proposals=accepted,
             gate=gate.state(), callback_total=counts["callback"])
        source_dump = w.model_dump_json()
        target = w.model_copy(deep=True)
        commands = {p.id: p.command for p in accepted}
        assert set(commands) == set(IDS)
        for o in target.objects:
            velocity = (1., 0., 0.) if commands[o.id] == "MOVE" else ZERO
            o.motion_start = (t-1)*DT
            o.motion = [D.Keyframe(time=0, velocity=velocity)]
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
            after = D.geometry_cut(returned, g)
            projection_ns += time.perf_counter_ns()-start
        except Exception:
            emit("invalid_solver_return", root=root, tick=t, raw=D.raw_hex(returned), solver_ns=solver_ns)
            raise
        emit("solver_return", root=root, tick=t, physical=after, solver_ns=solver_ns)
        start = time.perf_counter_ns()
        targets, motion = classify_actual(source, after, accepted)
        settlement_ns = time.perf_counter_ns()-start
        before = l
        start = time.perf_counter_ns()
        staged, events, reports = settle(l, t, accepted, targets, motion)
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
        tick_cost = dict(callback_ns=callback_ns, admit_ns=admit_ns, solver_ns=solver_ns,
                         projection_ns=projection_ns, settlement_ns=settlement_ns, ledger_ns=ledger_ns)
        times.update(tick_cost)
        emit("commit", root=root, tick=t, targets=targets, actual_motion_reports=motion,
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
    expected = {("N", "stay"): ((4, 0), Ledger((5, 1), (2, 2), 0, 1, 0, 8)),
                ("N", "move"): ((4, 1), Ledger((5, 2), (2, 2), 0, 0, 0, 8)),
                ("F", "stay"): ((0, 4), Ledger((1, 5), (2, 2), 0, 1, 0, 8)),
                ("F", "move"): ((0, 2), Ledger((1, 3), (2, 2), 3, 0, 0, 8)),
                ("H", "stay"): ((3, 1), Ledger((4, 2), (2, 2), 0, 1, 0, 8)),
                ("H", "move"): ((3, 2), Ledger((4, 3), (2, 2), 0, 0, 0, 8))}
    grants, ledger = expected[(scenario, arm)]
    good = result["grants"] == grants and result["ledger"] == ledger
    for t, (pp, fresh) in enumerate(result["history"], 1):
        a, b = fresh
        a_status = "HELD" if scenario == "H" and t == 1 else "NOT_ELIGIBLE" if scenario == "F" else "COLLECT_GRANTED"
        good &= (a.outcome == a_status)
        if t == 1 or arm == "stay":
            b_status = "COLLECT_GRANTED" if scenario == "F" or (scenario == "H" and t == 1) else "NO_STOCK"
            good &= (b.local_stock == (1 if t < 4 else 0, None) and b.pose == (0, 0, 64) and
                     b.velocity == REST and b.outcome == b_status)
        else:
            good &= (b.local_stock == ((None, None) if t == 2 else (None, 1) if t == 3 else (None, 0)) and
                     b.pose == (2, 0, 64) and b.velocity == (MOVING if t == 2 else REST) and
                     b.outcome == ("MOVED" if t == 2 else "BRAKED" if t == 3 else "COLLECT_GRANTED"))
        good &= all(p.command == f.previous and p.source.tick == t-1 and f.tick == t for p, f in zip(pp, fresh, strict=True))
    return bool(good)


def run():
    emit("schema", version="W02-E", frozen_D_sha256=D_SHA, ids=IDS, q="1/64m; velocity q/second", dt=DT,
         regions=dict(zip(REGION_IDS, REGIONS, strict=True)), own_fields=Own._fields, local_stock_order=REGION_IDS,
         proposal_fields=Proposal._fields, ledger_fields=Ledger._fields, root_fields=("scenario", "label"),
         event_shapes=[("upkeep", "id", "amount", "ledger_after"),
                       ("collection", "id", "actual_region_or_None", "outcome", "amount", "ledger_after"),
                       ("release", "region", "amount", "ledger_after")],
         actor_callback="one Own -> one command at each committed cutoff; evaluator-only root/label",
         no_ray="None means unobserved; not ray distance zero")
    roots, checks = {}, []
    counts = Counter()
    times = Counter()
    for scenario, arm in product(("N", "F", "H"), ("stay", "move")):
        selector = fixed_selector(("COLLECT",)*4 if arm == "stay" else ("COLLECT", "MOVE", "H", "COLLECT"))
        r = run_world(scenario, selector, label=arm)
        roots[(scenario, arm)] = r
        checks.append(((scenario, arm), root_expectation(scenario, arm, r)))
        counts.update(r["counts"])
        times.update(r["times"])
    same_initial = len({r["init_b"] for r in roots.values()}) == 1
    same_first_proposal = len({r["history"][0][0][1] for r in roots.values()}) == 1
    fh = [roots[(s, a)] for s, a in product(("F", "H"), ("stay", "move"))]
    fh_same_t0_t1 = len({(r["init_b"], r["history"][0][0][1], r["history"][0][1][1]) for r in fh}) == 1
    f, h = roots[("F", "stay")], roots[("H", "stay")]
    fh_stay_t2_equal = f["history"][1][0][1] == h["history"][1][0][1]
    f_out, h_out = f["history"][1][1][1], h["history"][1][1][1]
    fh_t2_different = (f_out.outcome, f_out.amount) == ("COLLECT_GRANTED", 1) and (h_out.outcome, h_out.amount) == ("NO_STOCK", 0)
    emit("counterexample", all_B_init_equal=same_initial, all_B_t1_proposal_equal=same_first_proposal,
         F_H_t0_t1_equal=fh_same_t0_t1, F_H_stay_t2_same_source_proposal=fh_stay_t2_equal,
         F_H_stay_t2_different_actual_outcome=fh_t2_different,
         F_stay_t2_fresh=f_out, H_stay_t2_fresh=h_out,
         scope="same complete legal prefix cannot reveal hidden future competition")
    post = {s+"_"+a: sum(fresh[1].amount for _, fresh in roots[(s, a)]["history"][1:])
            for s, a in product(("N", "F", "H"), ("stay", "move"))}
    effects = {s: post[s+"_move"]-post[s+"_stay"] for s in ("N", "F", "H")}
    expected = Counter(init=12, init_source=12, continuity=36, callback=48, callback_A=24, callback_B=24,
                       proposal=48, solver_call=24, solver=24, object_step=48, fresh=48,
                       upkeep=48, collection=40, release=18, COLLECT=40, MOVE=3, H=5,
                       COLLECT_GRANTED=24, NO_STOCK=8, NOT_ELIGIBLE=8, MOVED=3, BRAKED=3, HELD=2)
    passed = (counts == expected and all(ok for _, ok in checks) and same_initial and same_first_proposal and
              fh_same_t0_t1 and fh_stay_t2_equal and fh_t2_different and effects == {"N":1, "F":-2, "H":1})
    emit("summary", roots=len(roots), counts=counts, cost=times, checks=checks,
         true_post_t1_B_grants=post, actual_post_t1_move_minus_stay=effects, terminal_next_unknown=len(roots)*len(IDS),
         complete_gate=passed, evidence_scope="bounded live callback and actual opportunity; no learning, memory gain or authority")
    assert passed, "predeclared control/denominator mismatch; no rerun"
