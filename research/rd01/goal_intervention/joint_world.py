"""Evaluator for the single E16/Q suffix. Prior source is a cut only, no old worker/suffix."""
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import json
import sys

from consumer import Owner

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[2]
SOURCE = HERE / "world_source"
Q_DIR, P_DIR = SOURCE / "W02-Q", SOURCE / "W02-P"
LINEAGE = HERE / "lineage"
Q_SHA = "bbeb00c1541c58a07dc9c31f3b0c0afa3f11f1c01a6323eec125185dcc205569"
P_SHA = "8899373c1b63e96de55e5d8f505cdc203082eeac7aeb7a14d5428cfad8f14e86"
D_SHA = "ec40464ded952d7f5b9361d508395110ff9e7908bc20c3af0e061b2387dbde1e"
PREFIX_SHA = "0292c4fefbf7d44f160eff2b68106a1af9e481d4a8352c0b5b870b803b586621"
Q_MANIFEST_SHA = "4aeb97e0382e25824c5212532df4ad48c2e549c96e50cddf9d7324c2c0006004"
P_MANIFEST_SHA = "c653751ff94ae67cdaeb61ae6002ce0a70fb8144e1eddb37d93dc3f358b5631e"
Q_FREEZE_SHA = "5a054ef8da284eaabc0cd919af3d247ef45ac373bfcb5333b8a2ffa0c6697faf"
P_FREEZE_SHA = "197f0642de02aee9e10979842c1f77222416796094035fd9dce0855b5505c6cc"
OLD_MANIFEST_SHA = "da7a94c59673945d32613bcc9db00fcf6c71884f07fed9e6ce8ec29f4fba812e"
OLD_CONSUMER_SHA = "746b8e0e801f1d31525eda15e5aca0a3af866478b878d9317ee34614d4a3e9e0"
OLD_EVALUATOR_SHA = "9860225dd48b850d235a80cd269801054c5666be927920b19ceda1b5eb841bae"
GUARD = "research/i1_cloud_integration_review/run_passive_check.py"


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def read_manifest(path, expected, entries):
    raw = path.read_bytes()
    assert sha256(raw).hexdigest() == expected
    result = {}
    for line in raw.decode("ascii").splitlines():
        h, name = line.split("  ")
        assert len(h) == 64 and all(x in "0123456789abcdef" for x in h)
        assert not Path(name).is_absolute() and ".." not in Path(name).parts and name not in result
        result[name] = h
    assert len(result) == entries
    return result


def verify_sources():
    q = read_manifest(Q_DIR / "SOURCE_SHA256.txt", Q_MANIFEST_SHA, 121)
    p = read_manifest(P_DIR / "SOURCE_SHA256.txt", P_MANIFEST_SHA, 119)
    base = {n for n in q if n.startswith("genesis_lite/") and n.endswith(".py")}
    assert len(base) == 115 and {n for n in p if n.startswith("genesis_lite/")} == base
    base.add(GUARD)
    for rows, tails in ((q, ("W02-D/experiment.py", "W02-P/experiment.py", "W02-Q/PREREG.md",
                              "W02-Q/PREFIX.jsonl", "W02-Q/experiment.py")),
                        (p, ("W02-D/experiment.py", "W02-P/PREREG.md", "W02-P/experiment.py"))):
        moved = {f"research/rd02/{tail}": SOURCE / tail for tail in tails}
        assert set(rows) == base | set(moved)
        for name, h in rows.items():
            assert digest(moved.get(name, PROJECT / name)) == h
    assert digest(Q_DIR / "FREEZE.md") == Q_FREEZE_SHA and digest(P_DIR / "FREEZE.md") == P_FREEZE_SHA
    assert digest(Q_DIR / "experiment.py") == Q_SHA and digest(P_DIR / "experiment.py") == P_SHA
    assert q["research/rd02/W02-D/experiment.py"] == p["research/rd02/W02-D/experiment.py"] == D_SHA
    assert digest(LINEAGE / "consumer.py") == OLD_CONSUMER_SHA
    assert digest(LINEAGE / "joint_world.py") == OLD_EVALUATOR_SHA
    old = read_manifest(LINEAGE / "SOURCE_SHA256", OLD_MANIFEST_SHA, 128)
    orig = "research/rd01/report_continuation/"
    mapped = {"consumer.py": LINEAGE / "consumer.py", "joint_world.py": LINEAGE / "joint_world.py"}
    mapped.update({f"world_source/{tail}": SOURCE / tail for tail in
                   ("W02-D/experiment.py", "W02-P/experiment.py", "W02-P/PREREG.md",
                    "W02-P/FREEZE.md", "W02-P/SOURCE_SHA256.txt")})
    # These old metadata/runner files are only recorded in the pinned old manifest;
    # never restore or import them. Verify all copied old entries separately.
    unmapped = ("PREREG.md", "README.md", "STATIC_BUDGET.md", "run.py", "run_batch.sh")
    assert set(old) == base | {orig + tail for tail in (*mapped, *unmapped)}
    for n in base:
        assert old[n] == q[n] == p[n]
    for tail, path in mapped.items():
        assert old[orig + tail] == digest(path)
    with (Q_DIR / "PREFIX.jsonl").open("rb") as f:
        prefix = f.read(4291)
    assert len(prefix) == 4290 and sha256(prefix).hexdigest() == PREFIX_SHA
    return prefix


def load_provider():
    prefix = verify_sources()
    path = Q_DIR / "experiment.py"
    spec = spec_from_file_location("_rd01_e16_exact_q", path)
    assert spec is not None and spec.loader is not None and spec.name not in sys.modules
    provider = module_from_spec(spec)
    sys.modules[spec.name] = provider
    spec.loader.exec_module(provider)
    assert provider.D_SHA == D_SHA and provider.P_SOURCE_SHA == P_SHA
    assert provider.PREFIX_SHA == PREFIX_SHA and provider.PREFIX_SIZE == 4290 and provider.PREFIX_ROWS == 17
    assert provider.Own is not provider.D.Own and provider.Proposal is not provider.D.Proposal
    assert provider.D.CAP == 128*1024 and provider.D.LOG_BYTES == provider.Q_BYTES == 0
    assert provider.Q_CAP == 96*1024
    return provider, prefix


def driver_sink(q):
    """Same writer and cumulative accounting as P; include external banners in cap reserve."""
    limits = {"e16_schema": 2048, "e16_goal_change": 1024, "e16_owner": 2048, "e16_summary": 3072}
    count = 0

    def emit(kind, **data):
        nonlocal count
        assert q.D.LOG_BYTES == q.Q_BYTES + count
        line = json.dumps(dict(kind=kind, **data), sort_keys=True, separators=(",", ":"), allow_nan=False)
        size = len(line.encode("ascii")) + 1
        assert size <= limits[kind] and count + size <= 32768 - 256
        q.D.emit(kind, **data)
        count += size
        assert q.D.LOG_BYTES == q.Q_BYTES + count <= 131072 - 256
    return emit


def analytical(p, target):
    """After run only: independent threshold-form current-only prediction."""
    end = p.reserve + p.tick - 4
    rest = p.velocity == (0, 0, 0)
    known_supply = rest and any(v is not None and v > 0 for v in p.local_stock)
    if known_supply and p.reserve > 1 and end < target:
        return "REQUEST1" if end == target - 1 else "REQUEST2"
    if (p.id == "A" and end < target and not known_supply and rest and p.pose == (0, 0, 64)
            and p.reserve >= 4 and p.tick <= 1):
        return "MOVE+"
    if (p.id == "B" and end >= target and p.tick == 0 and p.reserve >= 3
            and rest and p.local_stock[1] is not None):
        return "REPORT"
    return "H"


def goal_intervention(owners, emit):
    """No arguments from world. The private B assignment occurs AFTER both restore ACKs."""
    changed = []

    def on_ready():
        assert not changed
        A, B = owners["A"], owners["B"]
        old = {}
        for i, owner in owners.items():
            assert owner.restored is not None and owner.target == 3 and owner.target_change is None
            assert owner.calls == owner.binds == owner.receives == len(owner.history) == 1
            assert owner.current is owner.restored.fresh and owner.current.tick == 1
            assert owner.selected is owner.pending is None and not owner.closed and not owner.reports
            choice, p, f = owner.history[0]
            assert choice.source is p.source is owner.initial is owner.restored.initial
            assert p is owner.restored.proposal and f is owner.current
            assert choice.target == 3 and choice.menu == owner.restored.menu
            old[i] = owner.history
        B.set_future_target(5)  # no peer state or argument is furnished to B
        assert A.target == 3 and A.target_change is None
        assert B.target == 5 and B.target_change == (1, 3, 5)
        for i, owner in owners.items():
            assert owner.history is old[i] and owner.history[0][0].target == 3
            assert owner.history[0][2] is owner.current is owner.restored.fresh
        changed.append((old, B.target_change))
        emit("e16_goal_change", coordinate=1, actor="B", previous=3, future=5, unchanged_A=3,
             historical_targets=(3, 3), restored_private_histories_unchanged=True,
             after_both_restore_acks=True, no_world_argument=True, new_observation=False)
    return on_ready, changed


def inspect_owner(owner, result, old_history, event):
    """Post-horizon validation of exact bindings; old history not a new callback."""
    i = owner.id
    k = ("A", "B").index(i)
    record = result["restored"][i]
    assert owner.restored is record and owner.initial is record.initial and not owner.reports
    assert owner.closed and owner.selected is owner.pending is None
    assert owner.calls == owner.binds == owner.receives == len(owner.history) == 4
    assert len(old_history) == 1 and owner.history[0] is old_history[0]
    old_choice, old_proposal, old_fresh = owner.history[0]
    assert old_choice.source is old_proposal.source is record.initial
    assert old_choice.menu is record.menu and old_proposal is record.proposal and old_fresh is record.fresh
    assert old_choice.target == 3
    assert old_choice.command == old_proposal.command == old_fresh.previous
    assert old_choice.basis == ("local_deficit" if i == "A" else "spare_slot")
    assert owner.target_change == (event if i == "B" else None)
    assert owner.target == (5 if i == "B" else 3)
    rows, matches, multi, prev = [], 0, 0, old_fresh
    for (choice, proposal, fresh), (ps, fs) in zip(owner.history[1:], result["history"], strict=True):
        assert choice.source is proposal.source is prev and proposal is ps[k] and fresh is fs[k]
        assert fresh is not prev and fresh.tick == prev.tick + 1 and proposal.tick == prev.tick
        assert choice.command == proposal.command == fresh.previous and choice.command in choice.menu
        assert choice.target == owner.target
        guess = analytical(prev, choice.target)
        matches += int(guess == choice.command)
        multi += int(len(choice.menu) > 1)
        rows.append((prev, choice.menu, choice.command, choice.basis, choice.target, fresh, guess))
        prev = fresh
    assert prev is owner.current is result["current"][i] and result["last_ack"][i] == prev.tick == 4
    return rows, matches, multi


def assess_witness(result):
    """Pure observation comparison; never invoked until the actual suffix is complete."""
    expected = (
        (("H", "REQUEST2"), (3, 7), (0, 2), ("BRAKED", "FULL")),
        (("H", "H"), (2, 6), (0, 0), ("HELD", "HELD")),
        (("H", "H"), (1, 5), (0, 0), ("HELD", "HELD")),
    )
    actual = tuple((tuple(p.command for p in ps), tuple(f.reserve for f in fs),
                    tuple(f.granted for f in fs), tuple(f.outcome for f in fs))
                   for ps, fs in result["history"])
    return (actual == expected and result["ledger"] == ((1, 5), (2, 2), (0, 0), 4, 8)
            and all(f.local_stock == (None, 0) for _, fs in result["history"] for f in fs))


def run():
    q, prefix = load_provider()  # one Q instance, no P/old-lineage import
    assert "lineage.consumer" not in sys.modules and "lineage.joint_world" not in sys.modules
    emit = driver_sink(q)
    emit("e16_schema", q_sha=Q_SHA, p_sha=P_SHA, d_sha=D_SHA, prefix_sha=PREFIX_SHA,
         old_consumer_sha=OLD_CONSUMER_SHA, old_evaluator_sha=OLD_EVALUATOR_SHA,
         old_manifest_sha=OLD_MANIFEST_SHA, verified_q=121, verified_p=119, old_available_entries=123,
         own=q.Own._fields, proposal=q.Proposal._fields, restore=q.Restore._fields, ledger=q.Ledger._fields,
         row_fields=("source", "menu", "selected", "basis", "target", "fresh", "current_only_prediction"),
         coordinate=1, new_ticks=(2, 3, 4), archived_suffix="NOT_MOUNTED_OR_RUN")
    interfaces = q.Own, q.Proposal, q.Restore, q.check_own, q.allowed_commands
    owners = {i: Owner(i, *interfaces) for i in ("A", "B")}
    ready, changed = goal_intervention(owners, emit)
    result = q.run_suffix(prefix, owners["A"].select, owners["B"].select, label="E16",
                          on_restore={i: x.restore for i, x in owners.items()}, on_ready=ready,
                          on_accepted={i: x.bind for i, x in owners.items()},
                          on_commit={i: x.receive for i, x in owners.items()})
    # All lawful suffix paths have now run. Operational checks separate from witness.
    assert result["completed"] and result["world_trace_bytes"] == q.Q_BYTES and len(changed) == 1
    old, event = changed[0]
    matches = multi = 0
    for i, owner in owners.items():
        rows, matched, alternatives = inspect_owner(owner, result, old[i], event)
        matches += matched
        multi += alternatives
        emit("e16_owner", id=i, identity_verified=True, reconstructed_history=old[i],
             historical_basis_source_derived=True, restored_alias_verified=True, rows=rows,
             actual_reports=owner.reports, target_change=owner.target_change,
             new_calls=owner.calls-1, new_binds=owner.binds-1, new_receives=owner.receives-1,
             current_only_matches=matched, multi_option=alternatives)
    witness = assess_witness(result)
    counts = result["counts"]
    emit("e16_summary", result="E16_Q_COMPLETE_PENDING_EXTERNAL_AUDIT", witness="MATCH" if witness else "MISMATCH",
         counts=counts, source_ledger=result["source_ledger"], final_ledger=result["ledger"],
         current_only_matches=matches, new_choices=counts["proposal"], multi_option=multi,
         old_target_history=(3, 3), future_targets=(owners["A"].target, owners["B"].target),
         old_cut_reconstruction_not_observation=True, source_derived_history=True,
         new_physical_appearances=counts["physical_appearance"]-counts["restored_physical"],
         new_ledger_appearances=counts["ledger_appearance"]-counts["restored_ledger"],
         archived_baseline="EXTERNAL_AUDIT_ONLY", outside_horizon="UNKNOWN", unselected="NOT_RUN",
         world_bytes=q.Q_BYTES, driver_bytes_before_summary=q.D.LOG_BYTES-q.Q_BYTES)
