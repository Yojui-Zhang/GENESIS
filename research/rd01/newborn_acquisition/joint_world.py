"""Evaluator for one E10/L joint batch; no output or previous logs enter private policy."""
from collections import Counter
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import sys

from consumer import Owner

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[2]
SOURCE = HERE / "world_source"
L_DIR = SOURCE / "W02-L"
L_SHA = "ec0a38302c4b95de4a7f74ec701a1050c629c48aad9451a76c78030c231ae9b0"
D_SHA = "ec40464ded952d7f5b9361d508395110ff9e7908bc20c3af0e061b2387dbde1e"
MANIFEST_SHA = "408cc0ed8bf157b21d4cbd3eb8cfcc03a2f75bf1b206b622c3dce82089ad5b8f"
FREEZE_SHA = "5e29651dc8de667dacb9c2b9b324fe5f2a54634120be0ea5c8667bae33b1ca4a"


def load_provider():
    manifest = (L_DIR / "SOURCE_SHA256.txt").read_bytes()
    assert sha256(manifest).hexdigest() == MANIFEST_SHA
    assert sha256((L_DIR / "FREEZE.md").read_bytes()).hexdigest() == FREEZE_SHA
    moved = {f"research/rd02/{tail}": SOURCE / tail for tail in
             ("W02-D/experiment.py", "W02-L/PREREG.md", "W02-L/experiment.py")}
    names = set()
    for line in manifest.decode("ascii").splitlines():
        digest, name = line.split("  ")
        assert not Path(name).is_absolute() and ".." not in Path(name).parts and name not in names
        assert (name in moved or (name.startswith("genesis_lite/") and name.endswith(".py"))
                or name == "research/i1_cloud_integration_review/run_passive_check.py")
        assert sha256(moved.get(name, PROJECT / name).read_bytes()).hexdigest() == digest
        names.add(name)
    assert len(names) == 119 and set(moved) <= names and sum(n.startswith("genesis_lite/") for n in names) == 115
    path = L_DIR / "experiment.py"
    assert sha256(path.read_bytes()).hexdigest() == L_SHA
    spec = spec_from_file_location("_rd01_e10_exact_l", path)
    assert spec is not None and spec.loader is not None and spec.name not in sys.modules
    provider = module_from_spec(spec)
    sys.modules[spec.name] = provider
    spec.loader.exec_module(provider)
    assert provider.D_SHA == D_SHA and provider.Own is not provider.D.Own and provider.Proposal is not provider.D.Proposal
    assert provider.D.CAP == 128*1024 and provider.D.LOG_BYTES == 0
    return provider


def child_factory(interfaces, emit):
    # Scope holds *only* packet interfaces, sink for this root's sole child, and log emitter.
    # No child/private state exists before mount_c; no parent observations flow into this scope.
    children = []

    def mount_c(own):
        assert not children
        c = Owner("C", *interfaces)
        c.mount(own)  # validates freshly constructed empty session and exact INIT
        children.append(c)
        emit("child_session_opened", source_tick=own.tick, empty_history=not c.history,
             prior_receives=c.receives, exact_initial=c.initial is c.current is own)
        return (c.propose, c.bind, c.receive)

    return children, mount_c


def current_only(p):
    """Analytical comparator on each actual C source; no counterfactual outcomes."""
    assert p.id == "C"
    if any(s is not None and s > 0 for s in p.local_stock) and p.velocity == (0,0,0):
        return "COLLECT"
    if p.pose[0] == 11 and p.velocity == (0,0,0) and p.reserve >= 4 and 4-p.tick >= 3:
        return "MOVE+"
    return "H"


def verify_session(o, result):
    initial = result["init"][o.principal]
    rows = [(p, f) for ps, fs in result["history"] for p, f in zip(ps, fs, strict=True) if p.id == o.principal]
    assert o.initial is initial and o.closed and o.current is rows[-1][1] and o.current.tick == 4 and o.current.alive
    assert o.calls == o.binds == o.receives == len(o.history) == len(rows) == 4-initial.tick
    assert o.selected is o.pending is None
    previous = initial
    for n, ((p,f,menu), (actual_p, actual_f)) in enumerate(zip(o.history, rows, strict=True)):
        assert p is actual_p and f is actual_f and p.source is previous and f is not previous
        assert p.tick == initial.tick+n and f.tick == p.tick+1 and p.command in menu
        previous = f


def run():
    l = load_provider()
    l.emit("schema", version="RD01-E10-L", frozen_L_sha256=L_SHA, frozen_D_sha256=D_SHA,
           ids=l.IDS, dt=l.DT, own_fields=l.Own._fields, proposal_fields=l.Proposal._fields,
           ledger_fields=l.Ledger._fields, local_stock_order=l.REGION_IDS, root_fields=("scenario","label"))
    interfaces = (l.Own, l.Proposal, l.check_own, l.allowed_commands)
    results, sessions, reports = [], [], []
    totals = Counter()
    for scenario in ("local", "remote"):
        parents = {i: Owner(i, *interfaces) for i in l.PARENTS}
        children, mount_c = child_factory(interfaces, l.emit)
        r = l.run_world(scenario, parents["A"].propose, parents["B"].propose, label=scenario,
                        on_init={i:o.mount for i,o in parents.items()},
                        on_accepted={i:o.bind for i,o in parents.items()},
                        on_commit={i:o.receive for i,o in parents.items()}, mount_c=mount_c)
        report = l.assess_arm(scenario, r)
        l.emit("assessed", **report)
        assert report["predicted_match"], "actual arm mismatch; stop with prefix, no retry"
        c, = children
        owners = (*parents.values(), c)
        for owner in owners:
            verify_session(owner, r)
        menus = [menu for _,_,menu in c.history]
        matched = sum(current_only(p.source) == p.command for p,_,_ in c.history)
        assert matched == c.calls
        l.emit("session_verified", arm=scenario, counts={o.principal:(o.calls,o.binds,o.receives) for o in owners},
               mount_tick=[(o.principal,o.initial.tick) for o in owners],
               terminal=[(o.principal,o.current.tick,o.current.alive) for o in owners],
               exact_source_proposal_fresh=True, pending=False, child_menus=menus,
               child_multi_option=sum(len(menu)>1 for menu in menus), current_only_matches=matched)
        results.append(r)
        sessions.append(owners)
        reports.append(report)
        totals.update(r["counts"])

    assert len({id(o) for group in sessions for o in group}) == 6 and l.assess_pair(*results)
    assert all(sessions[0][i].initial is not sessions[1][i].initial for i in range(3))
    expected = Counter(callback=22,callback_A=8,callback_B=8,callback_C=6,proposal=22,bind=22,fresh=22,
                       receive=22,commit=8,world_commit=8,precommit=8,solver=8,solver_call=8,init=6,
                       init_source=6,continuity=16,terminal_receive=6,object_step=22,physical_appearance=72,
                       ledger_appearance=45,upkeep=22,birth=2,collection=3,birth_add=2,
                       BIRTH=4,CREATED=4,H=14,HELD=13,BRAKED=1,MOVED=1,COLLECT=3,COLLECT_GRANTED=3)
    expected["MOVE+"] = 1
    assert totals == expected and 0 < l.D.LOG_BYTES < l.D.CAP
    l.emit("summary", result="E10_L_NEWBORN_ACQUISITION_PENDING_EXTERNAL_AUDIT",
           totals=totals, distinct_sessions=6, true_child_mounts=len(sessions),
           actual_child_commands=[m["commands"] for m in reports], actual_child_grants=[m["grant"] for m in reports],
           actual_child_travel_q=[m["travel_q"] for m in reports], final_ledgers=[r["ledger"] for r in results],
           child_current_only_matches=sum(current_only(p.source)==p.command for group in sessions for p,_,_ in group[-1].history),
           unchosen_branches="NOT_MEASURED", prior_trace_bytes=l.D.LOG_BYTES, cap_bytes=l.D.CAP, next="UNKNOWN")
