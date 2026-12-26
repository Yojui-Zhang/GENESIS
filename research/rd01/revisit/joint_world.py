"""E07 evaluator-only assembly and audit of the sole joint actual."""
from collections import Counter
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import sys

from consumer import Owner

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[2]
SOURCE = HERE / "world_source"
H_DIR = SOURCE / "W02-H"
H_SHA = "caf895178c83efbadf49bf49e292da1d2bbfc1cb4640451ab5951a5c7c9f63ee"
D_SHA = "ec40464ded952d7f5b9361d508395110ff9e7908bc20c3af0e061b2387dbde1e"
MANIFEST_SHA = "51dd0fee80ae492a1d18c4407582976413aa7d34df96f595904708296d7faf4a"
FREEZE_SHA = "c2bb181b520ba410c414d6071b14d5911831ea8ab0db587cecfada00b8a3d113"


def load_h():
    manifest = (H_DIR / "SOURCE_SHA256").read_bytes()
    assert sha256(manifest).hexdigest() == MANIFEST_SHA
    assert sha256((H_DIR / "FREEZE.md").read_bytes()).hexdigest() == FREEZE_SHA
    relocated = {f"research/rd02/{tail}": SOURCE / tail for tail in
                 ("W02-D/experiment.py", "W02-H/PREREG.md", "W02-H/experiment.py")}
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
    path = H_DIR / "experiment.py"
    assert sha256(path.read_bytes()).hexdigest() == H_SHA
    spec = spec_from_file_location("_rd01_e07_exact_h", path)
    assert spec is not None and spec.loader is not None and spec.name not in sys.modules
    h = module_from_spec(spec)
    sys.modules[spec.name] = h
    spec.loader.exec_module(h)  # H itself pins, loads and reuses the exact D helper.
    assert h.D_SHA == D_SHA and h.Own is h.D.Own and h.Proposal is h.D.Proposal
    assert h.D.CAP == 128*1024 and h.D.LOG_BYTES == 0
    return h


def current_only(p):
    """Known law and assignment, only the current actual B packet; no replay."""
    if p.tick == 3:
        return "MOVE-" if p.local_stock == (None, 0) and p.reserve > 3 else "H"
    if p.tick == 5:
        return "COLLECT" if any(v is not None and v > 0 for v in p.local_stock) else "H"
    return {0: "MOVE+", 1: "H", 2: "COLLECT", 4: "H"}[p.tick]


def check_closed(owner, history, pos):
    assert owner.calls == owner.binds == owner.receives == len(owner.history) == len(history) == 6
    assert owner.pending is owner.selected is None and owner.current is history[-1][1][pos]
    assert owner.current.tick == 6
    for k, ((p, f), (accepted, delivered)) in enumerate(zip(owner.history, history, strict=True)):
        assert p is accepted[pos] and f is delivered[pos] and p.tick == k and f.tick == k+1
        if k:
            assert p.source is owner.history[k-1][1]


def run():
    h = load_h()
    h.emit("schema", version="RD01-E07-H", frozen_H_sha256=H_SHA, frozen_D_sha256=D_SHA,
           ids=h.IDS, dt=h.DT, own_fields=h.Own._fields, proposal_fields=h.Proposal._fields,
           ledger_fields=h.Ledger._fields, local_stock_order=h.REGION_IDS, root_fields=("scenario","label"),
           event_shapes=[("upkeep","id","amount","ledger_after"),
                         ("collection","id","actual_region","outcome","amount","ledger_after")],
           scope="A fixed COLLECT; B assigned prefix then two real choices from Own; one session per root")
    owners, reports = [], []
    totals = Counter()
    for scenario in ("near", "far"):
        a, b = (Owner(i, h.Own, h.Proposal, h.check_own, h.allowed_commands) for i in h.IDS)

        def choose_b(own):
            # Evaluator annotates only B's already selected proposal; nothing sent back in.
            cmd = b.propose(own)
            source, selected, why, legal = b.selected
            assert source is own and cmd == selected
            h.emit("owner_choice", arm=scenario, source_tick=own.tick, command=cmd, legal=legal,
                   reason=why, local_stock=own.local_stock, last_observed_L=b.last_l,
                   prior_actual_receives=b.receives, unchosen_outcome="UNKNOWN")
            return cmd

        r = h.run_world(scenario, choose_b, label=scenario, actor_a=a.propose,
                        on_accepted={"A": a.bind, "B": b.bind}, on_commit={"A": a.receive, "B": b.receive})
        m = h.assess_arm(scenario, r)
        h.emit("assessed", **m)
        assert m["predicted_match"], "actual arm mismatch; stop, no retry"
        check_closed(a, r["history"], 0)
        check_closed(b, r["history"], 1)
        assert b.history[0][0].source is r["init_b"]
        matches = sum(current_only(p.source) == p.command for p, _ in b.history)
        assert matches == b.calls
        h.emit("session_verified", arm=scenario, actor_counts=[(x.calls,x.binds,x.receives) for x in (a,b)],
               closed_terminal_count=2, pending=False, within_root_packet_identity=True,
               measured_current_only_agreement=matches, source_matched_own_only=True)
        owners.append(b)
        reports.append(m)
        totals.update(r["counts"])

    near, far = owners
    assert near is not far
    for t, ((np, nf), (fp, ff)) in enumerate(zip(near.history, far.history, strict=True), 1):
        assert np is not fp and nf is not ff
        if t <= 5:
            assert np == fp  # same actual proposals incl source-t4 H signed-return brake
        if t <= 4:
            assert nf == ff
        if t == 5:
            changed = [k for k in h.Own._fields if getattr(nf,k) != getattr(ff,k)]
            assert changed == ["local_stock"] and (nf.local_stock, ff.local_stock) == ((0,None), (1,None))
        if t == 6:
            assert (np.command, fp.command) == ("H", "COLLECT")
    expected = Counter(init=4, callback=24, callback_A=12, callback_B=12, proposal=24,
                       init_source=4, continuity=20, bind=24, precommit=12, solver_call=12,
                       solver=12, object_step=24, commit=12, fresh=24, receive=24,
                       terminal_receive=4, MOVED=4, H=5, BRAKED=4, HELD=1, COLLECT=15,
                       COLLECT_GRANTED=4, NO_STOCK=5, NOT_ELIGIBLE=6, upkeep=24, collection=15)
    expected.update({"MOVE+": 2, "MOVE-": 2})
    assert totals == expected
    physical = totals["init"]+2*(totals["precommit"]+totals["solver"])
    ledger = len(owners)+totals["precommit"]+totals["upkeep"]+totals["collection"]+totals["commit"]
    assert (physical, ledger) == (52, 65) and 0 < h.D.LOG_BYTES < h.D.CAP
    h.emit("summary", result="E07_H_RESOURCE_REVISIT_PENDING_EXTERNAL_AUDIT", totals=totals,
           actual_policy={k: sum(getattr(o,k) for o in owners) for k in ("calls","binds","receives")},
           full_B_histories_equal_through_t4=True, proposal_equal_through_t5=True,
           first_observed_B_difference="t5 committed local_stock", physical_appearances=physical,
           ledger_appearances_excluding_close=ledger, actual_B_grants=[r["B_actual_grant"] for r in reports],
           terminal_reserve=[r["terminal_reserve"] for r in reports], B_travel_q=[r["B_travel_q"] for r in reports],
           unchosen_stay="NOT_MEASURED", unchosen_near_collect="NOT_MEASURED", cap_bytes=h.D.CAP,
           prior_trace_bytes=h.D.LOG_BYTES, next="UNKNOWN")
