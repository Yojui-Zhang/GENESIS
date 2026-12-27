"""Evaluator for one E15/P joint batch; no output or previous logs enter private policy."""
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
P_DIR = SOURCE / "W02-P"
P_SHA = "8899373c1b63e96de55e5d8f505cdc203082eeac7aeb7a14d5428cfad8f14e86"
D_SHA = "ec40464ded952d7f5b9361d508395110ff9e7908bc20c3af0e061b2387dbde1e"
MANIFEST_SHA = "c653751ff94ae67cdaeb61ae6002ce0a70fb8144e1eddb37d93dc3f358b5631e"
FREEZE_SHA = "197f0642de02aee9e10979842c1f77222416796094035fd9dce0855b5505c6cc"


def load_provider():
    manifest = (P_DIR / "SOURCE_SHA256.txt").read_bytes()
    assert sha256(manifest).hexdigest() == MANIFEST_SHA
    assert sha256((P_DIR / "FREEZE.md").read_bytes()).hexdigest() == FREEZE_SHA
    moved = {f"research/rd02/{tail}": SOURCE / tail for tail in
             ("W02-D/experiment.py", "W02-P/PREREG.md", "W02-P/experiment.py")}
    names = set()
    for line in manifest.decode("ascii").splitlines():
        digest, name = line.split("  ")
        assert not Path(name).is_absolute() and ".." not in Path(name).parts and name not in names
        assert (name in moved or (name.startswith("genesis_lite/") and name.endswith(".py"))
                or name == "research/i1_cloud_integration_review/run_passive_check.py")
        assert sha256(moved.get(name, PROJECT / name).read_bytes()).hexdigest() == digest
        names.add(name)
    assert len(names) == 119 and set(moved) <= names and sum(n.startswith("genesis_lite/") for n in names) == 115
    path = P_DIR / "experiment.py"
    assert sha256(path.read_bytes()).hexdigest() == P_SHA
    spec = spec_from_file_location("_rd01_e15_exact_p", path)
    assert spec is not None and spec.loader is not None and spec.name not in sys.modules
    provider = module_from_spec(spec)
    sys.modules[spec.name] = provider
    spec.loader.exec_module(provider)
    assert provider.D_SHA == D_SHA and provider.Own is not provider.D.Own and provider.Proposal is not provider.D.Proposal
    assert provider.D.CAP == 128*1024 and provider.D.LOG_BYTES == 0
    return provider


def driver_sink(world):
    """All driver records use the real cumulative provider writer. Per-kind ceilings include LF."""
    limits = {"e15_schema": 1024, "e15_owner": 2048, "e15_summary": 3072}
    count = 0

    def emit(kind, **data):
        nonlocal count
        assert world.D.LOG_BYTES == world.P_BYTES + count
        line = json.dumps(dict(kind=kind, **data), sort_keys=True, separators=(",", ":"), allow_nan=False)
        size = len(line.encode("ascii")) + 1
        # Reserve 256 bytes of the independent 32 KiB for the boundary and metrics banners.
        assert size <= limits[kind] and count + size <= 32768 - 256
        world.D.emit(kind, **data)
        count += size
        assert world.D.LOG_BYTES == world.P_BYTES + count <= 131072 - 256
    return emit


def analytical(p):
    """Post-batch current-only comparator. Threshold form, not the selector or world menu."""
    # Under H only, horizon stock equals current reserve less one per remaining cut.
    end = p.reserve + p.tick - 4
    rest = p.velocity == (0, 0, 0)
    known_supply = rest and any(v is not None and v > 0 for v in p.local_stock)
    if known_supply and p.reserve > 1 and end < 3:
        return "REQUEST1" if end == 2 else "REQUEST2"
    if (p.id == "A" and end < 3 and not known_supply and rest and p.pose == (0, 0, 64)
            and p.reserve >= 4 and p.tick <= 1):
        return "MOVE+"
    if (p.id == "B" and end >= 3 and p.tick == 0 and p.reserve >= 3
            and rest and p.local_stock[1] is not None):
        return "REPORT"
    return "H"


def inspect_owner(owner, result):
    """After ALL roots. Verify actual object custody; comparator differences are data, not errors."""
    channel = owner.id
    k = ("A", "B").index(channel)
    assert owner.initial is result["init"][channel] and owner.current is result["current"][channel]
    assert owner.closed and owner.selected is owner.pending is None
    assert owner.calls == owner.binds == owner.receives == len(owner.history) == 4
    assert result["last_ack"][channel] == owner.current.tick == 4
    delivery = result["report_delivery"] if channel == "A" else None
    if delivery is None:
        assert len(owner.reports) == 0
    else:
        assert len(owner.reports) == 1 and owner.reports[0] is delivery is result["report"]
        # Verify provenance only here in the evaluator; never furnish B's source to A.
        sent = result["report_source"]
        assert sent is result["history"][0][0][1] and sent.source is result["init"]["B"]
        assert sent.command == "REPORT" and sent.report_value == delivery.value == sent.source.local_stock[1]

    rows, matches, multi, prev = [], 0, 0, owner.initial
    for (choice, proposal, fresh), (ps, fs) in zip(owner.history, result["history"], strict=True):
        assert choice.source is proposal.source is prev and proposal is ps[k] and fresh is fs[k]
        assert fresh is not prev and fresh.tick == prev.tick + 1 and proposal.tick == prev.tick
        assert choice.command == proposal.command == fresh.previous and choice.command in choice.menu
        guess = analytical(prev)
        matches += int(guess == choice.command)
        multi += int(len(choice.menu) > 1)
        rows.append((prev, choice.menu, choice.command, choice.basis, fresh, guess))
        prev = fresh
    assert prev is owner.current
    return rows, matches, multi


def own_history(owner):
    # Within roots identity is checked above; between independent roots compare
    # actual values and the actual optional delivery history (packet includes its tick).
    return owner.initial, owner.history, owner.reports


def run():
    p = load_provider()
    assert p.P_BYTES == p.D.LOG_BYTES == 0 and p.P_CAP == 96 * 1024
    emit = driver_sink(p)
    roots = ("twin2", "twin1", "moving")
    assert tuple(p.SCENARIOS) == roots
    emit("e15_schema", p_sha=P_SHA, d_sha=D_SHA, own=p.Own._fields, proposal=p.Proposal._fields,
         report=p.Report._fields, ledger=p.Ledger._fields, roots=roots, terminal_target=3,
         row_fields=("source", "menu", "selected", "basis", "fresh", "current_only_prediction"))
    interfaces = p.Own, p.Proposal, p.Report, p.check_own, p.allowed_commands
    results, sessions = [], []
    for scenario in roots:
        owners = {i: Owner(i, *interfaces) for i in ("A", "B")}
        result = p.run_world(scenario, owners["A"].select, owners["B"].select, label="E15",
                             on_init={i: x.mount for i, x in owners.items()},
                             on_accepted={i: x.bind for i, x in owners.items()},
                             on_commit={i: x.receive for i, x in owners.items()},
                             on_report=owners["A"].receive_report)
        # Operational only; NO witness, comparator, optional-delivery count or twin
        # comparison here. Continue lawful alternatives for the entire batch.
        assert result["completed"] and result["world_trace_bytes"] == p.P_BYTES
        results.append(result)
        sessions.append(owners)

    assert len({id(x) for pair in sessions for x in pair.values()}) == 6
    totals, matches, multi = Counter(), 0, 0
    for scenario, result, owners in zip(roots, results, sessions, strict=True):
        totals.update(result["counts"])
        for i, owner in owners.items():
            rows, matched, alternatives = inspect_owner(owner, result)
            matches += matched
            multi += alternatives
            emit("e15_owner", scenario=scenario, id=i, identity_verified=True, rows=rows,
                 actual_reports=owner.reports, current_only_matches=matched, multi_option=alternatives)
    arms = [p.assess_arm(s, r) for s, r in zip(roots, results, strict=True)]
    provider_match = p.assess_batch(*results)
    twin_same = {i: own_history(sessions[0][i]) == own_history(sessions[1][i]) for i in ("A", "B")}
    witness = provider_match and all(arms) and twin_same["A"] and not twin_same["B"]
    # Mismatch is still a successfully completed world batch; preserve exit and all traces.
    emit("e15_summary", result="E15_P_COMPLETE_PENDING_EXTERNAL_AUDIT", witness="MATCH" if witness else "MISMATCH",
         provider_match=provider_match, arm_matches=arms, observed_twins_same=twin_same, totals=totals,
         final_ledgers=[r["ledger"] for r in results], delivered_packets=[r["report_delivery"] for r in results],
         current_only_matches=matches, actual_choices=totals["proposal"], multi_option=multi,
         outside_horizon="UNKNOWN", unselected="NOT_RUN", world_bytes=p.P_BYTES,
         driver_bytes_before_summary=p.D.LOG_BYTES-p.P_BYTES)
