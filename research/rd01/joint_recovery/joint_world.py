"""Sole joint actual harness for the frozen I callable, no old raw / world rerun."""
from collections import Counter
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
SOURCE = HERE / "world_source"
PROJECT = HERE.parents[2]
I_PATH = SOURCE / "W02-I" / "experiment.py"
I_SHA = "72291a29431ae3cfcb01b90b2d7ad923f8b3a163949ca9c66fb57ca91d50a03c"
G_SHA = "81d9cc1082b5d1b4ca3d808717b20e76496635753cf67fb10ca0e1a5296af988"
D_SHA = "ec40464ded952d7f5b9361d508395110ff9e7908bc20c3af0e061b2387dbde1e"
MANIFEST_SHA = "a10068d8bed8de928b432a926b56a07b4fdd73b615a355f5acae0e1cf98c0e1a"
HANDOFF_SHA = "010cde36b5647eab731e50ac0069d2f3554f2d96eb5e514fb62d6cf9102df5cb"


def verify():
    # The exact RD02 manifest is relocated only for explicitly named source copies.
    raw = (I_PATH.parent / "SOURCE_SHA256").read_bytes()
    assert sha256(raw).hexdigest() == MANIFEST_SHA
    assert sha256((I_PATH.parent / "FREEZE.md").read_bytes()).hexdigest() == HANDOFF_SHA
    names = set()
    relocated = {
        "research/rd02/W02-I/experiment.py": I_PATH,
        "research/rd02/W02-I/PREREG.md": I_PATH.parent / "PREREG.md",
        "research/rd02/W02-G/experiment.py": SOURCE / "W02-G" / "experiment.py",
        "research/rd02/W02-D/experiment.py": SOURCE / "W02-D" / "experiment.py",
    }
    for line in raw.decode("ascii").splitlines():
        digest, name = line.split("  ")
        assert name not in names and ".." not in Path(name).parts and not Path(name).is_absolute()
        names.add(name)
        if name in relocated:
            path = relocated[name]
        else:
            assert ((name.startswith("genesis_lite/") and name.endswith(".py")) or
                    name == "research/i1_cloud_integration_review/run_passive_check.py")
            path = PROJECT / name
        assert sha256(path.read_bytes()).hexdigest() == digest
    assert len(names) == 120 and set(relocated) <= names
    assert sum(n.startswith("genesis_lite/") for n in names) == 115
    assert sha256(I_PATH.read_bytes()).hexdigest() == I_SHA


def load_i():
    verify()
    # Exact I itself pins and loads G, which pins and loads D. No second import.
    spec = spec_from_file_location("_genesis_rd01_e05_frozen_w02i", I_PATH)
    assert spec is not None and spec.loader is not None and spec.name not in sys.modules
    i = module_from_spec(spec)
    sys.modules[spec.name] = i
    spec.loader.exec_module(i)
    assert i.G_SHA == G_SHA and i.G.D_SHA == D_SHA
    assert i.G.CAP == 128*1024 and i.G.LOG_BYTES == 0
    assert i.Own is i.G.Own is i.D.Own and i.Proposal is i.G.Proposal is i.D.Proposal
    return i


from consumer import RecoveryChoice, observed_region, REST, PARTIAL, MOVING


class OwnerBridge:
    """Evaluator log adapter; owner itself gets only typed own inputs."""
    def __init__(self, i, label):
        self.i = i
        self.label = label
        self.owner = None

    def __call__(self, own):
        if self.owner is None:
            assert own.tick == 0
            self.owner = RecoveryChoice(own, self.i.Own, self.i.Proposal,
                                        self.i.check_own, self.i.allowed_commands,
                                        self.i.ASSIGNED_X_Q)
        actor = self.owner
        command = actor.propose(own)
        source, selected, reason, legal = actor.selected
        assert source is own and selected == command
        self.i.emit("owner_choice", arm=self.label, source_tick=own.tick,
                    source_pose=own.pose, source_velocity=own.velocity,
                    source_outcome=own.outcome, reserve=own.reserve, legal=legal,
                    command=command, reason=reason, assigned_x_q=actor.target[0],
                    prior_received=actor.receives, selector_calls=actor.calls,
                    chosen_forecast="UNKNOWN", unchosen_outcome="UNKNOWN")
        return command

    def bind(self, accepted):
        actor = self.owner
        assert actor is not None
        reply = actor.bind(accepted)
        assert reply is None and actor.pending is accepted and actor.selected is None
        self.i.emit("owner_bound", arm=self.label, source_tick=accepted.tick,
                    command=accepted.command, pending=True, source_identity=True,
                    actual_binds=actor.binds, selector_calls=actor.calls)

    def receive(self, fresh):
        actor = self.owner
        assert actor is not None
        reply = actor.receive(fresh)
        assert reply is None and actor.current is fresh and actor.pending is None
        evidence = actor.latest
        assert evidence["fresh"] is fresh
        compact = {k: v for k, v in evidence.items() if k not in ("accepted", "fresh")}
        self.i.emit("owner_consumed", arm=self.label, tick=fresh.tick, pending=False,
                    terminal=fresh.tick == 4, current_pose=fresh.pose, current_velocity=fresh.velocity,
                    evidence=compact, counts=actor.counts, actual_receives=actor.receives,
                    unchosen_outcome="UNKNOWN")


class FixedHooks:
    """Scoped evaluator controls, no claim of an independently deciding actor."""
    def __init__(self, i, route, plan):
        self.i = i
        self.route = route
        self.plan = tuple(plan)
        assert len(self.plan) == 4 and route in i.IDS
        self.current = self.selected = self.pending = None
        self.calls = self.binds = self.receives = 0
        self.history = []

    def __call__(self, own):
        assert type(own) is self.i.Own and self.i.check_own(own) is own and own.id == self.route
        assert own.tick < 4 and self.selected is self.pending is None
        assert self.calls == self.binds == self.receives == own.tick
        if self.current is None:
            assert own.tick == 0
            self.current = own
        assert own is self.current
        command = self.plan[own.tick]
        assert command in self.i.allowed_commands(own)
        self.selected = (own, command)
        self.calls += 1
        return command

    def bind(self, accepted):
        assert type(accepted) is self.i.Proposal and self.selected is not None and self.pending is None
        source, command = self.selected
        assert source is self.current and accepted.source is source
        assert (accepted.id, accepted.tick, accepted.command) == (source.id, source.tick, command)
        assert self.calls == self.binds+1 and self.binds == self.receives
        self.pending, self.selected = accepted, None
        self.binds += 1

    def receive(self, fresh):
        assert type(fresh) is self.i.Own and self.i.check_own(fresh) is fresh
        assert self.pending is not None and self.selected is None
        accepted, command, source = self.pending, self.pending.command, self.pending.source
        assert source is self.current and fresh.id == source.id and fresh.tick == source.tick+1
        assert fresh.previous == command and fresh.reserve == source.reserve-1+fresh.amount
        assert self.calls == self.binds == self.receives+1
        if command == "H":
            if fresh.outcome == "H_NONSTATIONARY":
                assert self.route == "A" and fresh.pose[0]-source.pose[0] == 1 and fresh.velocity == PARTIAL
                assert (source.tick, source.pose[0], source.velocity) in (
                    (0, 16, REST), (1, 17, PARTIAL))
            else:
                assert fresh.pose == source.pose and fresh.velocity == REST
                assert fresh.outcome == ("HELD" if source.velocity == REST else "BRAKED")
            assert fresh.amount == 0
        elif command == "MOVE":
            assert self.route == "B" and source.tick == 0 and source.velocity == REST
            assert (fresh.pose[0]-source.pose[0], fresh.velocity, fresh.outcome) in (
                (1, PARTIAL, "MOVE_PARTIAL"), (2, MOVING, "MOVED"))
            assert fresh.amount == 0 and fresh.local_stock == (None, None)
        else:
            assert command == "COLLECT" and self.route == "B" and source.tick == 3
            assert fresh.pose == source.pose and fresh.velocity == source.velocity == REST
            region, stock = observed_region(source)
            assert region is not None and observed_region(fresh)[0] == region
            assert fresh.outcome in ("COLLECT_GRANTED", "NO_STOCK")
            assert fresh.amount == int(fresh.outcome == "COLLECT_GRANTED")
            assert stock != 0 or fresh.amount == 0
        self.current, self.pending = fresh, None
        self.history.append((accepted, fresh))
        self.receives += 1


def check_closed(session, result, k):
    assert session.calls == session.binds == session.receives == 4
    assert session.current.tick == 4 and session.selected is session.pending is None
    assert len(session.history) == len(result["history"]) == 4
    for t, ((p, f), (accepted, delivered)) in enumerate(zip(session.history, result["history"], strict=True), 1):
        assert p is accepted[k] and f is delivered[k]
        assert p.tick == t-1 and f.tick == t
        if t > 1:
            assert p.source is session.history[t-2][1]
    assert session.current is result["history"][-1][1][k]


def current_only(own):
    """Evaluator-only same-info comparator, applied to already realized own sources."""
    if own.tick == 0:
        return "MOVE"
    if own.tick == 1:
        if own.outcome == "MOVE_PARTIAL" and own.pose[0] < 2 and own.reserve > 3:
            return "MOVE"
        return "H"
    if own.tick == 2:
        return "H"
    assert own.tick == 3
    return "COLLECT"


def run():
    i = load_i()
    i.emit("schema", version="RD01-E05-I", frozen_I_sha256=I_SHA,
           frozen_G_sha256=G_SHA, frozen_D_sha256=D_SHA, ids=i.IDS, dt=i.DT,
           own_fields=i.Own._fields, proposal_fields=i.Proposal._fields,
           ledger_fields=i.Ledger._fields, local_stock_order=i.REGION_IDS,
           root_fields=("scenario", "label"), assigned_x_q=i.ASSIGNED_X_Q,
           event_shapes=[("upkeep", "id", "amount", "ledger_after"),
                         ("collection", "id", "actual_region", "outcome", "amount", "ledger_after")],
           scope="two real B owners and one fixed B no-retry control; A fixed H",
           old_originals_mounted=False)
    results, assessed, owners = [], [], []
    totals = Counter()
    actual_policy = Counter()
    for scenario, label in (("blocked", "blocked-retry"), ("clear", "clear-normal"),
                            ("blocked", "blocked-no-retry")):
        a = FixedHooks(i, "A", ("H",)*4)
        real = label != "blocked-no-retry"
        b = OwnerBridge(i, label) if real else FixedHooks(i, "B", ("MOVE", "H", "H", "COLLECT"))
        result = i.run_world(scenario, b, label=label, actor_a=a,
                             on_accepted={"A": a.bind, "B": b.bind},
                             on_commit={"A": a.receive, "B": b.receive})
        observed = i.assess_arm(label, result)
        i.emit("assessed", **observed)
        assert observed["predicted_match"], "actual arm mismatch; no retry"
        check_closed(a, result, 0)
        owner = b.owner if real else b
        check_closed(owner, result, 1)
        assert owner.history[0][0].source is result["init_b"]
        if real:
            assert all(p.command == current_only(p.source) for p, _ in owner.history)
            assert owner.counts == {"L": {}, "R": {1: (1, 0)}}
            assert owner.latest["position_target_met"] and owner.latest["at_rest"]
            owners.append(owner)
            actual_policy.update(calls=owner.calls, binds=owner.binds,
                                 receives=owner.receives, terminal=1)
        i.emit("session_verified", arm=label, real_owner=real, a_calls=a.calls, a_binds=a.binds,
               a_receives=a.receives, b_calls=owner.calls, b_binds=owner.binds,
               b_receives=owner.receives, terminals=2, pending=False,
               all_actual_source_identities=True, source_counters=bool(real),
               current_only_choice_equal=True if real else None, new_proposal=False)
        totals.update(result["counts"])
        results.append(result)
        assessed.append(observed)
    assert len(owners) == 2 and owners[0] is not owners[1]
    assert actual_policy == Counter(calls=8, binds=8, receives=8, terminal=2)
    assert results[0]["init_b"] == results[1]["init_b"] == results[2]["init_b"]
    first = [r["history"][0][0][1] for r in results]
    assert first[0] == first[1] == first[2]
    blocked_retry, _, blocked_control = results
    assert blocked_retry["history"][0][1][1] == blocked_control["history"][0][1][1]
    assert blocked_retry["history"][1][0][1].source == blocked_control["history"][1][0][1].source
    assert blocked_retry["history"][1][0][1].command != blocked_control["history"][1][0][1].command
    assert blocked_retry["history"][0][1][1] is not blocked_control["history"][0][1][1]
    expected = Counter(init=6, callback=24, callback_A=12, callback_B=12, proposal=24,
                       init_source=6, continuity=18, bind=24, precommit=12,
                       solver_call=12, solver=12, object_step=24, commit=12,
                       fresh=24, receive=24, terminal_receive=6, MOVE=4, MOVE_PARTIAL=3,
                       MOVED=1, H=17, H_NONSTATIONARY=3, BRAKED=5, HELD=9, COLLECT=3,
                       COLLECT_GRANTED=2, NO_STOCK=1, upkeep=24, collection=3)
    assert totals == expected
    physical = totals["init"]+2*totals["precommit"]+2*totals["solver"]
    ledger = totals["init"]//2+totals["precommit"]+totals["upkeep"]+totals["collection"]+totals["commit"]
    assert physical == ledger == 54
    assert i.G.CAP == 128*1024 and 0 < i.G.LOG_BYTES <= i.G.CAP
    i.emit("summary", result="E05_I_JOINT_RECOVERY_PENDING_EXTERNAL_AUDIT",
           totals=totals, actual_policy=actual_policy, fixed_A_calls=12, fixed_B_calls=4,
           same_value_all_initial_B=True, same_value_initial_proposals_B=True,
           same_value_blocked_B_t1_prefix=True, same_value_blocked_B_t2_source=True,
           all_within_root_source_identities=True, physical_actor_appearances=physical,
           ledger_appearances_excluding_close=ledger, current_only_equal_real_choices=8,
           actual_B_grants=[m["B_actual_grant"] for m in assessed],
           terminal_reserve=[m["terminal_reserve"] for m in assessed],
           cap_bytes=i.G.CAP, prior_trace_bytes=i.G.LOG_BYTES,
           unchosen_actual_outcome="UNKNOWN", next="UNKNOWN")
