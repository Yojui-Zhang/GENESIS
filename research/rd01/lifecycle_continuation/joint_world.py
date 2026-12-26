"""E08 evaluator-only assembly and audit of the sole joint actual."""
from collections import Counter
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import sys

from consumer import Owner

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[2]
SOURCE = HERE / "world_source"
K_DIR = SOURCE / "W02-K"
K_SHA = "9546fcb74ee80f0b7fab1afdcb16a6d6a7bd3b0bfac0c98792342d945b5bb3f7"
D_SHA = "ec40464ded952d7f5b9361d508395110ff9e7908bc20c3af0e061b2387dbde1e"
MANIFEST_SHA = "2e11dd5c75252e11d4a37c52295eb7629291b55e6c39db68b9c48ebea9a7ae5f"
FREEZE_SHA = "23e44101bea16a11445cc5bbd5007884f3aa544dbfba2187ad67e26177a0ef19"


def load_k():
    manifest = (K_DIR / "SOURCE_SHA256").read_bytes()
    assert sha256(manifest).hexdigest() == MANIFEST_SHA
    assert sha256((K_DIR / "FREEZE.md").read_bytes()).hexdigest() == FREEZE_SHA
    relocated = {f"research/rd02/{tail}": SOURCE / tail for tail in
                 ("W02-D/experiment.py", "W02-K/PREREG.md", "W02-K/experiment.py")}
    names = set()
    for line in manifest.decode("ascii").splitlines():
        digest, name = line.split("  ")
        assert not Path(name).is_absolute() and ".." not in Path(name).parts and name not in names
        assert (name in relocated or (name.startswith("genesis_lite/") and name.endswith(".py"))
                or name == "research/i1_cloud_integration_review/run_passive_check.py")
        assert sha256(relocated.get(name, PROJECT / name).read_bytes()).hexdigest() == digest
        names.add(name)
    assert len(names) == 119 and set(relocated) <= names
    assert sum(n.startswith("genesis_lite/") for n in names) == 115
    path = K_DIR / "experiment.py"
    assert sha256(path.read_bytes()).hexdigest() == K_SHA
    spec = spec_from_file_location("_rd01_e08_exact_k", path)
    assert spec is not None and spec.loader is not None and spec.name not in sys.modules
    k = module_from_spec(spec)
    sys.modules[spec.name] = k
    spec.loader.exec_module(k)  # K itself pins, loads and reuses the exact D helper.
    assert k.D_SHA == D_SHA and k.Own is not k.D.Own and k.Proposal is not k.D.Proposal
    assert k.D.CAP == 128*1024 and k.D.LOG_BYTES == 0
    return k


def current_only(p):
    """Same-information simple rule, no private history, replay, or unchosen outcome."""
    if p.velocity == (0,0,0):
        if p.pose[0] == 2 and p.local_stock[1] is not None and p.local_stock[1] > 0:
            return "COLLECT"
        if p.pose[0] == 0 and p.reserve >= 4 and p.ray == ("CLEAR_TO_RANGE",64):
            return "MOVE+"
    return "H"


def check_closed(o, r):
    b = o.principal == "B"
    rows = [(p, f) for accepted, delivered in r["history"]
            for p, f in zip(accepted, delivered, strict=True) if p.id == o.principal]
    assert o.calls == o.binds == o.receives == len(o.history) == len(rows) == (7 if b else 1)
    assert o.closed and o.selected is o.pending is None and o.current is rows[-1][1]
    prev = r["init_b" if b else "init_d"]
    for t, ((p, f), (actual_p, actual_f)) in enumerate(zip(o.history, rows, strict=True), 1):
        assert p is actual_p and f is actual_f and p.source is prev and p.tick == t-1 and f.tick == t
        prev = f
    assert o.current.alive is b and o.current.tick == (7 if b else 1)


def run():
    k = load_k()
    k.emit("schema", version="RD01-E08-K", frozen_K_sha256=K_SHA, frozen_D_sha256=D_SHA,
           ids=k.IDS, dt=k.DT, own_fields=k.Own._fields, proposal_fields=k.Proposal._fields,
           ledger_fields=k.Ledger._fields, local_stock_order=k.REGION_IDS, root_fields=("scenario","label"),
           scope="one continuous B up to t7 and D until expiry; centerline range64 only")
    results, reports, survivors = [], [], []
    totals = Counter()
    for scenario in ("early", "late"):
        b, d = (Owner(i, k.Own, k.Proposal, k.check_own, k.allowed_commands) for i in k.IDS)

        def choose_b(own):
            cmd = b.propose(own)
            s, choice, reason, legal = b.selected
            assert own is s and cmd == choice
            k.emit("owner_choice", arm=scenario, source_tick=own.tick, command=cmd, legal=legal,
                   reason=reason, ray=own.ray, local_stock=own.local_stock, reserve=own.reserve,
                   prior_actual_receives=b.receives, unchosen_outcome="UNKNOWN")
            return cmd

        r = k.run_world(scenario, choose_b, label=scenario, actor_d=d.propose,
                        on_accepted={"B":b.bind, "D":d.bind}, on_commit={"B":b.receive, "D":d.receive})
        m = k.assess_arm(scenario, r)
        k.emit("assessed", **m)
        assert m["predicted_match"], "actual arm mismatch; stop with prefix, no retry"
        check_closed(b, r)
        check_closed(d, r)
        matches = sum(current_only(p.source) == p.command for p, _ in b.history)
        assert matches == b.calls
        k.emit("session_verified", arm=scenario, actor_counts={x.principal:(x.calls,x.binds,x.receives)
               for x in (b,d)}, terminal=[(x.principal,x.current.tick,x.current.alive) for x in (b,d)],
               pending=False, within_root_packet_identity=True, current_only_matches=matches)
        results.append(r)
        reports.append(m)
        survivors.append(b)
        totals.update(r["counts"])

    assert survivors[0] is not survivors[1] and k.assess_pair(*results)
    early, late = survivors
    assert early.history[3][0].command == "MOVE+" and late.history[3][0].command == "H"
    assert late.current.ray == ("CLEAR_TO_RANGE",64) and late.current.alive
    expected = Counter(init=4, physical_appearance=74, ledger_appearance=54, ray_scan=16, box_call=10,
                       ray_hit=10, ray_clear=6, callback=16, callback_B=14, callback_D=2, proposal=16,
                       init_source=4, continuity=12, bind=16, precommit=14, solver_call=14, solver=14,
                       object_step=24, inert_step=8, world_commit=14, commit=14, fresh=16, receive=16,
                       terminal_receive=4, upkeep=16, expiry=2, collection=2, release=4, convert=2, remove=2,
                       H=13, HELD=10, BRAKED=1, EXPIRED=2, MOVED=1, COLLECT=2, COLLECT_GRANTED=2)
    expected["MOVE+"] = 1
    assert expected == totals and 0 < k.D.LOG_BYTES < k.D.CAP
    k.emit("summary", result="E08_K_LIFECYCLE_CONTINUATION_PENDING_EXTERNAL_AUDIT", totals=totals,
           actual_B_policy={name:sum(getattr(o,name) for o in survivors) for name in ("calls","binds","receives")},
           current_only_matches=sum(current_only(p.source)==p.command for o in survivors for p,_ in o.history),
           B_prefix_equal_through_t2=True, B_proposals_equal_through_t3=True,
           first_B_difference="t3 committed ray only", actual_B_grants=[m["grant"] for m in reports],
           actual_B_travel_q=[m["travel_q"] for m in reports], final_ledgers=[r["ledger"] for r in results],
           late_post_t7_action="NOT_MEASURED", unchosen_branches="NOT_MEASURED",
           prior_trace_bytes=k.D.LOG_BYTES, cap_bytes=k.D.CAP, next="UNKNOWN")
