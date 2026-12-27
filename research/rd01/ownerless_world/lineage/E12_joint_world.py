"""Evaluator for one E12/N joint batch; no output or previous logs enter private policy."""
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
N_DIR = SOURCE / "W02-N"
N_SHA = "8ecdcee0ef5be8e450d37634bce1ed77cbd3a0306e1e2a433aa68d306054705d"
D_SHA = "ec40464ded952d7f5b9361d508395110ff9e7908bc20c3af0e061b2387dbde1e"
MANIFEST_SHA = "5564bc7db8ccd8857cf8415549aabe923c7a98e2ab09707ea6b05168fada17fa"
FREEZE_SHA = "d66cf94a24d5b86be11c02ac9e08ab712deb4fecef996278e10af0852bfc5aa5"


def load_provider():
    manifest = (N_DIR / "SOURCE_SHA256.txt").read_bytes()
    assert sha256(manifest).hexdigest() == MANIFEST_SHA
    assert sha256((N_DIR / "FREEZE.md").read_bytes()).hexdigest() == FREEZE_SHA
    moved = {f"research/rd02/{tail}": SOURCE / tail for tail in
             ("W02-D/experiment.py", "W02-N/PREREG.md", "W02-N/experiment.py")}
    names = set()
    for line in manifest.decode("ascii").splitlines():
        digest, name = line.split("  ")
        assert not Path(name).is_absolute() and ".." not in Path(name).parts and name not in names
        assert (name in moved or (name.startswith("genesis_lite/") and name.endswith(".py"))
                or name == "research/i1_cloud_integration_review/run_passive_check.py")
        assert sha256(moved.get(name, PROJECT / name).read_bytes()).hexdigest() == digest
        names.add(name)
    assert len(names) == 119 and set(moved) <= names and sum(n.startswith("genesis_lite/") for n in names) == 115
    path = N_DIR / "experiment.py"
    assert sha256(path.read_bytes()).hexdigest() == N_SHA
    spec = spec_from_file_location("_rd01_e12_exact_n", path)
    assert spec is not None and spec.loader is not None and spec.name not in sys.modules
    provider = module_from_spec(spec)
    sys.modules[spec.name] = provider
    spec.loader.exec_module(provider)
    assert provider.D_SHA == D_SHA and provider.Own is not provider.D.Own and provider.Proposal is not provider.D.Proposal
    assert provider.D.CAP == 128*1024 and provider.D.LOG_BYTES == 0
    return provider


def driver_sink(n):
    """Share the actual D writer across both arms; N and 01 have separate ceilings."""
    count = 0

    def emit(kind, **data):
        nonlocal count
        assert n.D.LOG_BYTES == n.N_BYTES + count
        line = json.dumps(dict(kind=kind, **data), sort_keys=True, separators=(",", ":"), allow_nan=False)
        size = len(line.encode("ascii")) + 1
        assert size <= 8192 and count + size <= 32*1024
        n.D.emit(kind, **data)
        count += size
        assert n.D.LOG_BYTES == n.N_BYTES + count <= 128*1024
    return emit


def child_factory(interfaces):
    children = []
    def mount(own):
        assert not children
        c = Owner("C", *interfaces)
        c.mount(own)
        children.append(c)
        return c.select, c.bind, c.receive
    return children, mount


def current_only(p):
    """Separate analytical rule on each actually consumed source; no menu/history or alternative outcome."""
    assert p.alive and p.tick < 7
    if p.tick == 1:
        return "BIRTH" if p.id in ("A", "B") and p.reserve >= 6 else "H"
    if p.reserve <= 1 or p.local_stock == 0:
        return "H"
    goal = 4 if p.id == "C" else 6
    if p.reserve > goal:
        return "H"
    return "REQUEST1" if p.reserve == goal else "REQUEST2"


def verify_owner(o, r):
    assert o.initial is r["init"][o.id] and o.closed and o.pending is o.selected is None
    rows = [(p, f) for ps, fs in r["history"] for p, f in zip(ps, fs, strict=True) if p.id == o.id]
    assert rows and o.calls == o.binds == o.receives == len(o.history) == len(rows)
    prev = o.initial
    matched = multi = 0
    for (p, f, menu), (actual_p, actual_f) in zip(o.history, rows, strict=True):
        assert p is actual_p and f is actual_f and p.source is prev and f is not prev
        assert p.tick + 1 == f.tick and p.command in menu and f.requested == p.requested
        assert f.alive or f is o.current
        multi += len(menu) > 1
        matched += current_only(p.source) == p.command
        prev = f
    assert prev is o.current and prev.tick == r["last_ack"][o.id]
    assert prev is (r["current"] if prev.alive else r["retired"])[o.id]
    assert matched == len(rows)
    return matched, multi


def run():
    n = load_provider()
    assert n.N_BYTES == n.D.LOG_BYTES == 0 and n.N_CAP == 96*1024
    emit = driver_sink(n)
    emit("e12_schema", n_sha=N_SHA, d_sha=D_SHA, own=n.Own._fields, proposal=n.Proposal._fields,
         ledger=n.Ledger._fields, expected_arms=("small", "id"), actor_assigned_targets=(6, 6, 4))
    interfaces = n.Own, n.Proposal, n.check_own, n.allowed_commands
    results, sessions = [], []
    totals = Counter()
    matched = multi = 0
    for rule in ("small", "id"):
        parents = {i:Owner(i, *interfaces) for i in ("A", "B")}
        children, mount_c = child_factory(interfaces)
        r = n.run_world(rule, parents["A"].select, parents["B"].select, label="E12",
                        on_init={i:o.mount for i,o in parents.items()},
                        on_accepted={i:o.bind for i,o in parents.items()},
                        on_commit={i:o.receive for i,o in parents.items()}, mount_c=mount_c)
        assert r["world_trace_bytes"] == n.N_BYTES
        if not r["predicted_match"]:
            emit("e12_stop", rule=rule, completed_cuts=len(r["history"]), received=r["last_ack"],
                 ledger=r["ledger"], new_mount=bool(children), next="UNKNOWN")
            raise RuntimeError("actual mismatch after full cut: stop, no retry")
        assert n.assess_arm(rule, r)
        child, = children
        owners = (*parents.values(), child)
        checked = [verify_owner(o, r) for o in owners]
        matched += sum(t[0] for t in checked)
        multi += sum(t[1] for t in checked)
        emit("e12_private_verified", rule=rule, source_proposal_fresh_identity=True,
             owner_checks={o.id:dict(init=o.initial.tick, calls=o.calls, binds=o.binds, receives=o.receives,
                                     final=o.current.tick, alive=o.current.alive, multi=check[1],
                                     current_only=check[0]) for o, check in zip(owners, checked, strict=True)},
             pending=False, closed=True)
        results.append(r); sessions.append(owners); totals.update(r["counts"])
    assert len({id(o) for owners in sessions for o in owners}) == 6
    assert n.assess_pair(*results)
    expected = dict(solver=13, solver_call=13, precommit=13, commit=13, world_commit=13,
                    callback=28, callback_A=11, callback_B=8, callback_C=9, proposal=28,
                    bind=28, fresh=28, receive=28, init=6, init_source=6, continuity=22, terminal_receive=6,
                    object_step=34, inert_step=6, physical_appearance=105, ledger_appearance=81,
                    upkeep=28, birth=2, expiry=5, release=6, request=12,
                    birth_add=2, marker_convert=5, marker_remove=3, requested_units=20,
                    granted_units=13, contributions=12, FULL=7, PARTIAL=2, NO_STOCK=3,
                    CREATED=4, HELD=7, EXPIRED=5, H=12, BIRTH=4, REQUEST1=4, REQUEST2=8)
    assert totals == Counter(expected) and matched == totals["callback"]
    first, second = results
    # Values only from already delivered selected-arm receipts; no hypothetical next cut.
    c6 = first["history"][5][1][0]
    emit("e12_summary", result="E12_N_SHARED_DEMAND_PENDING_EXTERNAL_AUDIT", totals=totals,
         t3_grants=[[f.granted for f in r["history"][2][1]] for r in results],
         t6_small_c=[c6.id, c6.alive, c6.reserve, c6.granted, c6.local_stock],
         t6_fixed_id_terminal=[(f.id, f.outcome) for f in second["history"][5][1]],
         t7_small_c_reserve=first["current"]["C"].reserve, t7_fixed_id="NOT_RUN",
         current_only_matches=matched, multi_option_sources=multi, final_ledgers=[r["ledger"] for r in results],
         world_bytes=n.N_BYTES, driver_bytes_before_summary=n.D.LOG_BYTES-n.N_BYTES,
         unchosen_and_beyond_horizon="UNKNOWN")
