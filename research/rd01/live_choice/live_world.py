"""01 E02 actual receipt consumer. Stage-local, two-hook E run_world lift.

Immutable E/D sources are separate exact copies, not modified or monkeypatched.
The ordinary 02 gate, solver and ledger functions below are original callables.
No archived result or control is loaded by this module.
"""
from collections import Counter
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
E_SHA = "ca3ed133d884dc11857b776a7649af11de0cc8657d94176e69157ae6c8bc6a28"
D_SHA = "ec40464ded952d7f5b9361d508395110ff9e7908bc20c3af0e061b2387dbde1e"
CONSUMER_SHA = "abfd8f62d90f5c77a336d2ff49bbdb94e857d75f4638a7e2b6709ba41752ee0c"
E_PATH = HERE / "world_source" / "W02-E" / "experiment.py"
D_PATH = HERE / "world_source" / "W02-D" / "experiment.py"

def verify(path, digest):
    with path.open("rb") as f:
        source = f.read(65537)
    assert len(source) <= 65536 and sha256(source).hexdigest() == digest

verify(E_PATH, E_SHA)
verify(D_PATH, D_SHA)
verify(HERE / "consumer.py", CONSUMER_SHA)
spec = spec_from_file_location("_genesis_rd01_e02_pinned_w02e", E_PATH)
assert spec is not None and spec.loader is not None and spec.name not in sys.modules
E = module_from_spec(spec)
sys.modules[spec.name] = E
spec.loader.exec_module(E)
assert E.D_SHA == D_SHA
from consumer import LiveChoice

# Exact E/D functions, never altered. Lift of E.run_world below is local.
D, IDS, REGION_IDS, REGIONS = E.D, E.IDS, E.REGION_IDS, E.REGIONS
Ledger, DT, ZERO, REST = E.Ledger, E.DT, E.ZERO, E.REST
Gate, fixed_selector, emit = E.Gate, E.fixed_selector, E.emit
ledger_ok, own, invoke = E.ledger_ok, E.own, E.invoke
classify_actual, settle, actor_view = E.classify_actual, E.settle, E.actor_view


class Bridge:
    """Evaluator wrapper: actor sees only own B data and accepted own command."""
    def __init__(self):
        self.actor = None
        self.calls = self.rechecks = self.receives = 0

    def __call__(self, own):
        assert own.id == "B"
        if self.actor is None:
            assert own.tick == 0
            self.actor = LiveChoice(own, E.check_own)
        self.calls += 1
        return self.actor.propose(own)

    def private(self):
        assert self.actor is not None
        return self.actor.private()

    def bind(self, accepted):
        assert self.actor is not None and accepted.id == "B"
        # Exact frozen LiveChoice.bind does one pure deterministic propose recheck.
        self.actor.bind(accepted)
        self.rechecks += 1

    def receive(self, actual_own):
        assert self.actor is not None and actual_own.id == "B"
        evidence = self.actor.receive(actual_own)
        self.receives += 1
        return evidence


def run_live_world(scenario, actor_b, *, label):
    """E run_world lifted unchanged except explicit post-submit and postcommit hooks.

    Scenario/label stay evaluator-only. The actual B bridge sees only its
    own source at a selector call, accepted own Proposal and committed own return.
    No evaluator audit is passed back to the bridge, including at terminal.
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
            if i == "B":
                # E.invoke has successfully submitted this exact actual Proposal.
                # The actor has no gate reference; no callback is repeated here.
                proposal = gate.accepted[i]
                private_before = actor_b.private()
                hook_start = time.perf_counter_ns()
                try:
                    actor_b.bind(proposal)
                except Exception:
                    emit("actor_bind_failure", root=root, tick=t, proposal=proposal,
                         private_before=private_before, private_after=actor_b.private())
                    raise
                hook_ns = time.perf_counter_ns()-hook_start
                times["actor_bind_ns"] += hook_ns
                counts["B_policy_calls"] += 1
                counts["B_bind"] += 1
                counts["B_bind_rechecks"] += 1
                emit("actor_bound", root=root, tick=t, proposal=proposal,
                     chosen_forecast="UNKNOWN", private_before=private_before,
                     private_after=actor_b.private(), bind_ns=hook_ns,
                     actual_B_policy_calls=actor_b.calls,
                     pure_B_bind_rechecks=actor_b.rechecks)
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
        # The ordinary E commit is already recorded. A failed individual hook
        # cannot erase it or justify a retry; the actual consumer is incomplete.
        private_before = actor_b.private()
        actual_own = delivered[1]
        assert actual_own.id == "B"
        hook_start = time.perf_counter_ns()
        try:
            evidence = actor_b.receive(actual_own)
        except Exception:
            emit("actor_receive_failure", root=root, tick=t, actual_own=actual_own,
                 world_already_committed=True, private_before=private_before,
                 private_after=actor_b.private())
            raise
        hook_ns = time.perf_counter_ns()-hook_start
        times["actor_receive_ns"] += hook_ns
        counts["B_receive"] += 1
        if t == 4:
            counts["B_terminal_receive"] += 1
        emit("actor_consumed", root=root, tick=t, actual_own=actual_own,
             world_already_committed=True, terminal=t==4, evidence=evidence,
             private_before=private_before, private_after=actor_b.private(),
             receive_ns=hook_ns)
        for p, f in zip(accepted, delivered, strict=True):
            counts[p.command] += 1
            counts[f.outcome] += 1
            gains[p.id] += f.amount
        for event in events:
            counts[event[0]] += 1
        history.append((accepted, delivered))
    grants = tuple(gains[i] for i in IDS)
    assert actor_b.calls == actor_b.rechecks == actor_b.receives == 4
    terminal_private = actor_b.private()
    assert terminal_private["current"] == current["B"] and terminal_private["pending"] is None
    assert terminal_private["current"].tick == 4
    emit("actor_terminal", root=root, private=terminal_private, next="UNKNOWN",
         new_proposal=False, actual_policy_calls=actor_b.calls,
         pure_bind_rechecks=actor_b.rechecks, actual_receives=actor_b.receives)
    emit("close", root=root, grants=grants, ledger=l, counts=counts, cost=times, next="UNKNOWN")
    return dict(init_b=init_b, history=history, grants=grants, ledger=l, counts=counts, times=times)



def run():
    emit("schema", version="RD01-E02", frozen_E_sha256=E_SHA, frozen_D_sha256=D_SHA,
         consumer_sha256=CONSUMER_SHA, ids=IDS, dt=DT,
         regions=dict(zip(REGION_IDS, REGIONS, strict=True)), own_fields=E.Own._fields,
         local_stock_order=REGION_IDS, proposal_fields=E.Proposal._fields,
         ledger_fields=Ledger._fields, root_fields=("scenario","label"),
         event_shapes=[("upkeep","id","amount","ledger_after"),
                       ("collection","id","actual_region_or_None","outcome","amount","ledger_after"),
                       ("release","region","amount","ledger_after")],
         scope="one real B callback + pure bind recheck + actual committed receive",
         chosen_forecast="UNKNOWN", no_ray="None means unobserved, not ray distance zero",
         archived_controls_mounted=False)
    roots, final = {}, {}
    counts, times = Counter(), Counter()
    for scenario in ("N","F","H"):
        bridge = Bridge()
        result = run_live_world(scenario, bridge, label="candidate")
        roots[scenario] = result
        counts.update(result["counts"])
        times.update(result["times"])
        final[scenario] = dict(commands=[pp[1].command for pp,_ in result["history"]],
                               grants=result["grants"], ledger=result["ledger"],
                               private=bridge.private(),
                               post_t1_B_grants=sum(fresh[1].amount for _,fresh in result["history"][1:]))
    f,h = roots["F"],roots["H"]
    same_initial = len({r["init_b"] for r in roots.values()}) == 1
    same_first = len({r["history"][0][0][1] for r in roots.values()}) == 1
    fh_same_t1 = f["init_b"] == h["init_b"] and f["history"][0][0][1] == h["history"][0][0][1] and f["history"][0][1][1] == h["history"][0][1][1]
    fh_same_t2 = f["history"][1][0][1] == h["history"][1][0][1]
    outcomes = (f["history"][1][1][1],h["history"][1][1][1])
    fh_different = tuple((p.outcome,p.amount) for p in outcomes) == (("COLLECT_GRANTED",1),("NO_STOCK",0))
    emit("counterexample", all_B_init_equal=same_initial, all_B_t1_proposal_equal=same_first,
         F_H_t0_t1_equal=fh_same_t1, F_H_t2_same_source_proposal=fh_same_t2,
         F_H_t2_different_actual_outcome=fh_different,
         F_t2_fresh=outcomes[0], H_t2_fresh=outcomes[1],
         unchosen_outcome="UNKNOWN")
    expected = Counter(init=6, init_source=6, continuity=18, callback=24, callback_A=12,
                       callback_B=12, proposal=24, solver_call=12, solver=12, object_step=24,
                       fresh=24, upkeep=24, release=9, collection=21, COLLECT=21,
                       MOVE=1, H=2, COLLECT_GRANTED=13, NO_STOCK=4, NOT_ELIGIBLE=4,
                       MOVED=1, HELD=1, BRAKED=1,
                       B_policy_calls=12, B_bind=12, B_bind_rechecks=12, B_receive=12,
                       B_terminal_receive=3)
    gate = (counts == expected and same_initial and same_first and fh_same_t1
            and fh_same_t2 and fh_different)
    emit("summary", roots=len(roots), counts=counts, cost=times, observed=final,
         complete_gate=gate, result="E02_LIVE_CONSUMER_ONLY_PENDING_EXTERNAL_PARITY" if gate else "FAIL",
         new_control_runs=0, terminal_next_unknown=6, no_motor_ray_peer_G5_updates=True,
         no_memory_or_strategy_advantage_claim=True)
    assert gate, "E02 actual denominator/ambiguity gate failed; preserve result, no rerun"
