"""Evaluator for one E14/O joint batch; no output or previous logs enter private policy."""
from collections import Counter
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import sys
import json

from consumer import Owner

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[2]
SOURCE = HERE / "world_source"
O_DIR = SOURCE / "W02-O"
O_SHA = "f6153f1c28573883cc1b50398064fe342925ac248d6cc384e16bb4f8c42a3b24"
D_SHA = "ec40464ded952d7f5b9361d508395110ff9e7908bc20c3af0e061b2387dbde1e"
MANIFEST_SHA = "a2b92ca5b64b3431138978382bdc0ade0214926111fd0dd19012580e540162ef"
FREEZE_SHA = "21cf3e288fe53903653e485c92452ece7bd843611fdcd0730b74778c3ca97055"


def load_provider():
    manifest = (O_DIR / "SOURCE_SHA256.txt").read_bytes()
    assert sha256(manifest).hexdigest() == MANIFEST_SHA
    assert sha256((O_DIR / "FREEZE.md").read_bytes()).hexdigest() == FREEZE_SHA
    moved = {f"research/rd02/{tail}": SOURCE / tail for tail in
             ("W02-D/experiment.py", "W02-O/PREREG.md", "W02-O/experiment.py")}
    names = set()
    for line in manifest.decode("ascii").splitlines():
        digest, name = line.split("  ")
        assert not Path(name).is_absolute() and ".." not in Path(name).parts and name not in names
        assert (name in moved or (name.startswith("genesis_lite/") and name.endswith(".py"))
                or name == "research/i1_cloud_integration_review/run_passive_check.py")
        assert sha256(moved.get(name, PROJECT / name).read_bytes()).hexdigest() == digest
        names.add(name)
    assert len(names) == 119 and set(moved) <= names and sum(n.startswith("genesis_lite/") for n in names) == 115
    path = O_DIR / "experiment.py"
    assert sha256(path.read_bytes()).hexdigest() == O_SHA
    spec = spec_from_file_location("_rd01_e14_exact_o", path)
    assert spec is not None and spec.loader is not None and spec.name not in sys.modules
    provider = module_from_spec(spec)
    sys.modules[spec.name] = provider
    spec.loader.exec_module(provider)
    assert provider.D_SHA == D_SHA and provider.Own is not provider.D.Own and provider.Proposal is not provider.D.Proposal
    assert provider.D.CAP == 128*1024 and provider.D.LOG_BYTES == 0
    return provider


def driver_sink(o):
    """Share the actual D writer across three roots; O and 01 have separate ceilings."""
    count = 0

    def emit(kind, **data):
        nonlocal count
        assert o.D.LOG_BYTES == o.O_BYTES + count
        line = json.dumps(dict(kind=kind, **data), sort_keys=True, separators=(",", ":"), allow_nan=False)
        size = len(line.encode("ascii")) + 1
        assert size <= 8192 and count + size <= 32*1024
        o.D.emit(kind, **data)
        count += size
        assert o.D.LOG_BYTES == o.O_BYTES + count <= 128*1024
    return emit


def analytical(p, available):
    """Current Own + already delivered Report; prediction of actual command, no other-world outcome."""
    if p.id == "B" and p.tick == 0 and p.velocity == (0, 0, 0) and p.reserve >= 3 and p.local_stock[1] is not None:
        return "REPORT"
    if (p.id == "A" and p.tick == 1 and available is not None and available.value > 0
            and p.pose == (0, 0, 64) and p.velocity == (0, 0, 0) and p.reserve >= 4):
        return "MOVE+"
    if not any(v is not None and v > 0 for v in p.local_stock) or p.reserve <= 1:
        return "H"
    # Independent threshold form, not the owner's quota arithmetic.
    boundary = 6 if p.id == "A" else 1 + (4 - p.tick)
    return "H" if p.reserve >= boundary else "REQUEST1" if p.reserve + 1 == boundary else "REQUEST2"


def choice_trace(owner):
    # References are represented on the wire only by the six actual packet fields.
    # Source value/version, command and outcome remain ordinary-own data.
    return [dict(t=p.tick + 1, command=p.command, basis=c.basis, used=c.consulted,
                 direct=p.source.local_stock, version=p.source.stock_version,
                 previous=p.source.previous, fresh_outcome=f.outcome, grant=f.granted)
            for c, p, f in owner.history]


def verify_owner(owner, r):
    # Post-horizon only; none of this evaluator state is supplied to either owner.
    rows = [(p, f) for ps, fs in r["history"] for p, f in zip(ps, fs, strict=True) if p.id == owner.id]
    assert owner.initial is r["init"][owner.id] and owner.closed and owner.selected is owner.pending is None
    assert owner.calls == owner.binds == owner.receives == len(rows) == len(owner.history) == 4
    delivery = r["report_delivery"] if owner.id == "A" else None
    if delivery is None:
        assert not owner.reports
    else:
        assert len(owner.reports) == 1 and owner.reports[0] is delivery is r["report"]
    matched = multi = 0
    prev = owner.initial
    for (c, p, f), (actual_p, actual_f) in zip(owner.history, rows, strict=True):
        assert c.source is prev is p.source and p is actual_p and f is actual_f and f is not prev
        assert c.command == p.command == f.previous and p.command in c.menu and p.tick + 1 == f.tick
        available = delivery if delivery is not None and delivery.delivery_tick <= prev.tick else None
        if owner.id == "A" and prev.tick == 1:
            assert available is delivery is not None and c.consulted is available
            assert c.basis == ("report_move" if available.value else "report_then_local")
        else:
            assert c.consulted is None
        multi += len(c.menu) > 1
        matched += analytical(prev, available) == p.command
        prev = f
    assert prev is owner.current is r["current"][owner.id] and prev.tick == r["last_ack"][owner.id]
    assert matched == len(rows)
    return matched, multi


def compare_histories(roots):
    # Across independent worlds compare values, never process IDs. Within each
    # world the actual delivered object was proven identical at selection.
    a, n, s = (pair["A"] for pair in roots)
    assert a.initial == n.initial == s.initial and a.history[0] == n.history[0] == s.history[0]
    assert a.reports[0] == s.reports[0] and a.reports[0] is not s.reports[0]
    assert a.reports[0].value == 2 and n.reports[0].value == 0
    assert all(x.history[1][0].consulted is x.reports[0] for x in (a, n, s))
    assert a.history[1][0].source == n.history[1][0].source == s.history[1][0].source
    assert a.history[1][1].command == s.history[1][1].command == "MOVE+" and n.history[1][1].command == "REQUEST1"
    assert a.history[:2] == s.history[:2] and a.history[2][:2] == s.history[2][:2]
    assert a.history[2][1].command == s.history[2][1].command == "H"
    for owner, right, cmd, grant in ((a, 2, "REQUEST2", 2), (s, 0, "H", 0)):
        braking = owner.history[2][2]
        choice, p, f = owner.history[3]
        assert braking.outcome == "BRAKED" and choice.source is p.source is braking
        assert braking.local_stock == (None, right) and braking.stock_version == 3
        assert choice.consulted is None and choice.basis == "direct_stock"
        assert owner.reports[0].value == 2 and (p.command, f.granted) == (cmd, grant)


def run():
    o = load_provider()  # exactly once; O and D counters are never cleared
    assert o.O_BYTES == o.D.LOG_BYTES == 0 and o.O_CAP == 96 * 1024
    emit = driver_sink(o)
    roots = ("positive", "negative", "stale")
    assert tuple(o.SCENARIOS) == roots
    emit("e14_schema", o_sha=O_SHA, d_sha=D_SHA, own=o.Own._fields, proposal=o.Proposal._fields,
         report=o.Report._fields, ledger=o.Ledger._fields, expected_roots=roots, A_next_target=5, B_terminal_target=1)
    interfaces = o.Own, o.Proposal, o.Report, o.check_own, o.allowed_commands
    results, sessions = [], []
    totals, matched, multi = Counter(), 0, 0
    for scenario in roots:
        owners = {i: Owner(i, *interfaces) for i in ("A", "B")}
        r = o.run_world(scenario, owners["A"].select, owners["B"].select, label="E14",
                        on_init={i:x.mount for i,x in owners.items()},
                        on_accepted={i:x.bind for i,x in owners.items()},
                        on_commit={i:x.receive for i,x in owners.items()}, on_report=owners["A"].receive_report)
        assert r["world_trace_bytes"] == o.O_BYTES
        trace = {i:choice_trace(x) for i,x in owners.items()}
        if not r["predicted_match"]:
            emit("e14_stop", scenario=scenario, completed_cuts=len(r["history"]), ordinary_acks=r["last_ack"],
                 delivered=r["report_delivery"], ledger=r["ledger"], actual_choices=trace, next="UNKNOWN")
            raise RuntimeError("actual departure after complete cut; stop entire batch, no retry")
        assert o.assess_arm(scenario, r)
        sender = r["report_source"]
        assert sender is owners["B"].history[0][1] and sender.source is owners["B"].initial
        assert sender.command == "REPORT" and sender.report_value == sender.source.local_stock[1] == r["report"].value
        checks = {i:verify_owner(x, r) for i,x in owners.items()}
        matched += sum(x[0] for x in checks.values())
        multi += sum(x[1] for x in checks.values())
        emit("e14_private_verified", scenario=scenario, selected_source_bound=True, actor_report_identity=True,
             ordinary_acks=r["last_ack"], delivered=r["report_delivery"], actual_choices=trace,
             comparator_matches={i:x[0] for i,x in checks.items()})
        results.append(r); sessions.append(owners); totals.update(r["counts"])
    assert len({id(x) for y in sessions for x in y.values()}) == 6
    assert o.assess_pair(*results)
    compare_histories(sessions)
    expected = dict(solver=12, solver_call=12, precommit=12, commit=12, world_commit=12, callback=24,
                    callback_A=12, callback_B=12, proposal=24, bind=24, fresh=24, receive=24,
                    init=6, init_source=6, continuity=18, terminal_receive=6, object_step=24,
                    physical_appearance=78, ledger_appearance=57, upkeep=24, grant=6,
                    requested_units=11, granted_units=11, report_commit=3, report_attempt=3,
                    report_delivery=3, REQUEST2=5, REQUEST1=1, REPORT=3, H=13, HELD=11,
                    BRAKED=2, MOVED=2, REPORT_SENT=3, FULL=6, **{"MOVE+":2})
    assert totals == Counter(expected) and matched == totals["callback"]
    assert [r["ledger"].reserve for r in results] == [(4,1),(3,1),(2,1)]
    emit("e14_summary", result="E14_O_DIRECT_REPORT_PENDING_EXTERNAL_AUDIT", totals=totals,
         report_values=[r["report_delivery"].value for r in results], same_A_positive_stale_through_t3_proposal=True,
         actual_final_ledgers=[r["ledger"] for r in results], current_plus_last_report_matches=matched,
         multi_option_sources=multi, no_report_counterfactual="NOT_RUN; fixed-stay 3/3/3 is analytical only",
         world_bytes=o.O_BYTES, driver_bytes_before_summary=o.D.LOG_BYTES-o.O_BYTES, outside_horizon="UNKNOWN")
