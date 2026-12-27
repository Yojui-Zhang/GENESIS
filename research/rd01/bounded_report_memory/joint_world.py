"""E21 evaluator of projected actual owner receipts only; no solver or old owner execution."""
from collections import Counter
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import sys

from consumer import Choice, Owner

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SRC = HERE / "world_source"
O_DIR = SRC / "W02-O"
OLD = HERE / "lineage"
O_SHA = "f6153f1c28573883cc1b50398064fe342925ac248d6cc384e16bb4f8c42a3b24"
D_SHA = "ec40464ded952d7f5b9361d508395110ff9e7908bc20c3af0e061b2387dbde1e"
FIXTURE_SHA = "88f98e362cb2dbe4c3118838c9092b3a12cd6da0944ae4c1afcae732ca1fdbbc"
ORIGINAL_SHA = "a73ccc0bd99105b573cf43a121fbf3a1fcb48abb53d1b17114310fd3fe2bac30"
GUARD = "research/i1_cloud_integration_review/run_passive_check.py"
IDS = ("A","B")
ROOTS = ("positive","negative","stale")
SLOTS = ("id","Own","Proposal","Report","validate","legal","current","selected","pending",
         "report","calls","binds","receives","closed")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def manifest(path, expected, count):
    data = path.read_bytes()
    assert sha256(data).hexdigest() == expected
    rows = {}
    for line in data.decode("ascii").splitlines():
        h, name = line.split("  ")
        assert len(h) == 64 and all(c in "0123456789abcdef" for c in h)
        assert not Path(name).is_absolute() and ".." not in Path(name).parts and name not in rows
        rows[name] = h
    assert len(rows) == count
    return rows


def sources():
    om = manifest(O_DIR/"SOURCE_SHA256.txt", "a2b92ca5b64b3431138978382bdc0ade0214926111fd0dd19012580e540162ef", 119)
    old = manifest(OLD/"E14_SOURCE_SHA256", "eb0c65eebfb4882f2d96accad139c2625e2fd02754ed985618de370c4d4d52c6", 127)
    core = {n for n in om if n.startswith("genesis_lite/") and n.endswith(".py")}
    assert len(core) == 115
    common = core | {GUARD}
    tails = ("W02-D/experiment.py","W02-O/experiment.py","W02-O/PREREG.md")
    assert set(om) == common | {"research/rd02/" + n for n in tails}
    for n in common:
        assert digest(ROOT/n) == om[n] == old[n]
    orig = "research/rd01/direct_report/"
    for n in (*tails,"W02-O/FREEZE.md","W02-O/SOURCE_SHA256.txt"):
        h = digest(SRC/n)
        assert h == old[orig+"world_source/"+n]
        if n in tails:
            assert h == om["research/rd02/"+n]
    for file in ("consumer.py","joint_world.py"):
        assert digest(OLD/("E14_"+file)) == old[orig+file]
    assert digest(O_DIR/"experiment.py") == O_SHA
    assert digest(SRC/"W02-D"/"experiment.py") == D_SHA
    assert digest(O_DIR/"FREEZE.md") == "21cf3e288fe53903653e485c92452ece7bd843611fdcd0730b74778c3ca97055"
    with (HERE/"E14_PRIVATE.json").open("rb") as f:
        fixture = f.read(8541)
    assert len(fixture) == 8540 and sha256(fixture).hexdigest() == FIXTURE_SHA
    records = json.loads(fixture)
    assert set(records) == {"original_sha","roots"} and records["original_sha"] == ORIGINAL_SHA
    assert tuple(r["label"] for r in records["roots"]) == ROOTS
    return records["roots"]


def provider():
    spec = spec_from_file_location("_rd01_e21_frozen_o_validators", O_DIR/"experiment.py")
    assert spec is not None and spec.loader is not None and spec.name not in sys.modules
    o = module_from_spec(spec)
    sys.modules[spec.name] = o
    spec.loader.exec_module(o)
    assert o.D_SHA == D_SHA and o.O_BYTES == o.D.LOG_BYTES == 0
    return o


def own(o,row):
    assert type(row) is list and len(row) == 12
    value = o.Own(*row[:4],tuple(row[4]),tuple(row[5]),tuple(row[6]),*row[7:])
    assert o.check_own(value) is value and canonical(value) == canonical(row)
    return value


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",",":"), allow_nan=False)


def reach(owner,o):
    """Count distinct packet objects via logical data slots, not definitions/globals."""
    assert type(owner) is Owner and Owner.__slots__ == SLOTS and not hasattr(owner,"__dict__")
    assert owner.id in IDS and (owner.Own,owner.Proposal,owner.Report) == (o.Own,o.Proposal,o.Report)
    assert owner.validate is o.check_own and owner.legal is o.allowed_commands
    assert all(type(n) is int and 0<=n<=4 for n in (owner.calls,owner.binds,owner.receives))
    assert type(owner.closed) is bool
    types = (o.Own,Choice,o.Proposal,o.Report)
    found = {t.__name__:set() for t in types}
    visited = set()
    def walk(v):
        t = type(v)
        if t is type(None) or t in (int,str,bool):
            return
        assert t is tuple or t in types  # no lists/dicts/audit references
        if id(v) in visited:
            return
        visited.add(id(v))
        if t in types:
            found[t.__name__].add(id(v))
        for x in v:
            walk(x)
    for name in ("current","selected","pending","report"):
        walk(getattr(owner,name))
    return found


def snapshot(owner,o,current,phase,report=None,choice=None,proposal=None):
    # Evaluator receives only slot data outward; never stores pointers into Owner.
    assert owner.current is current and owner.report is report
    counts = reach(owner,o)
    expected = {
        "ready": (1,0,0,int(report is not None)),
        "selected": (1,1,0,int(report is not None)),
        "bound": (1,1,1,int(report is not None)),
    }[phase]
    assert tuple(len(counts[k]) for k in ("Own","Choice","Proposal","Report")) == expected
    assert counts["Own"] == {id(current)} and counts["Report"] == (set() if report is None else {id(report)})
    t = current.tick
    assert owner.closed is (t==4)
    if phase == "ready":
        assert owner.selected is owner.pending is None
        assert (owner.calls,owner.binds,owner.receives)==(t,t,t)
    elif phase == "selected":
        assert owner.selected is choice and owner.pending is None
        assert choice.source is current and choice.consulted is report
        assert counts["Choice"] == {id(choice)} and (owner.calls,owner.binds,owner.receives)==(t+1,t,t)
    else:
        assert owner.selected is None and type(owner.pending) is tuple
        assert owner.pending[0] is choice and owner.pending[1] is proposal
        assert choice.source is proposal.source is current
        assert counts["Choice"] == {id(choice)} and counts["Proposal"] == {id(proposal)}
        assert (owner.calls,owner.binds,owner.receives)==(t+1,t+1,t)
    return {k:len(v) for k,v in counts.items()}


def basis_for(p, archived, report):
    if p.id == "A" and p.tick == 1 and report is not None:
        return "report_move" if archived == "MOVE+" else "report_then_local"
    if archived == "REPORT":
        return "own_R_to_report"
    if p.velocity != (0,0,0):
        return "moving"
    return "direct_stock"


def emitter(o):
    rows, used = 0,0
    def emit(kind, **fields):
        nonlocal rows, used
        assert o.O_BYTES == 0 and o.D.LOG_BYTES == used
        size = len(canonical(dict(kind=kind,**fields)).encode("ascii"))+1
        assert size<=8192 and used+size<=131072-256 and rows+1<=50
        o.D.emit(kind,**fields)
        rows += 1
        used += size
        assert o.O_BYTES == 0 and o.D.LOG_BYTES == used
    return emit


def reject_report(owner,o,report,reason,label,expected,emit):
    # Snapshot of immutable slot roots by identity before attempted duplicate/late ingress.
    old = tuple(getattr(owner,k) for k in SLOTS)
    before = snapshot(owner,o,owner.current,"ready",expected)
    rejected = False
    try:
        owner.receive_report(report)
    except AssertionError:
        rejected = True
    unchanged = all(getattr(owner,k) is v for k,v in zip(SLOTS,old,strict=True))
    emit("e21_negative",root=label,actor=owner.id,tick=owner.current.tick,case=reason,
         rejected=rejected,unchanged=unchanged,synthetic_ingress=True,report=report,before=before)
    assert rejected and unchanged
    assert snapshot(owner,o,owner.current,"ready",expected) == before


def session(o,record,emit,total):
    assert set(record)=={"label","mount","steps"} and tuple(s["tick"] for s in record["steps"])==(1,2,3,4)
    label = record["label"]
    assert set(record["mount"]) == set(IDS)
    owners = {i:Owner(i,o.Own,o.Proposal,o.Report,o.check_own,o.allowed_commands) for i in IDS}
    # Evaluator—not Owner—retains typed source aliases for conformance.
    current = {i:own(o,record["mount"][i]) for i in IDS}
    report = None
    prior = 0
    mounted = {}
    for i in IDS:
        owners[i].mount(current[i])
        mounted[i] = snapshot(owners[i],o,current[i],"ready")
        total["mount"] += 1
    emit("e21_mount",root=label,counts=mounted)

    for step in record["steps"]:
        assert set(step)=={"tick","owners","report","report_lines"} and set(step["owners"])==set(IDS)
        t = step["tick"]
        a,b = (step["owners"][i]["lines"] for i in IDS)
        assert prior<a[0]<a[1]<a[2]<b[0]<b[1]<b[2]<a[3]==b[3]<a[4]<b[4]
        prior = b[4]
        in_flight = {}
        # Preserve ordering of actual ingress: both select/bind before either fresh ACK.
        for i in IDS:
            owner, p, row = owners[i],current[i],step["owners"][i]
            assert set(row)=={"source","menu","accepted","fresh","lines"}
            assert canonical(p)==canonical(row["source"]) and p.tick==t-1 and p.id==i
            available = report if i=="A" and t==2 else None
            before = snapshot(owner,o,p,"ready",available)
            cmd = owner.select(p)  # archived selected command is not examined until return
            choice = owner.selected
            selected = snapshot(owner,o,p,"selected",available,choice)
            raw = row["accepted"]
            assert type(raw) is list and len(raw)==6 and canonical(raw[5])==canonical(p)
            if cmd != raw[2]:
                emit("e21_mismatch",root=label,actor=i,tick=t,lines=row["lines"],
                     candidate=cmd,archived=raw[2],phase="select")
                raise AssertionError("command mismatch; no retry")
            assert cmd==choice.command and choice.menu==o.allowed_commands(p)==tuple(row["menu"])
            assert choice.basis==basis_for(p,raw[2],available) and choice.consulted is available
            proposal = o.Proposal(*raw[:5],p)  # exact archive value with new local source identity
            assert canonical(proposal)==canonical(raw)
            owner.bind(proposal)
            bound = snapshot(owner,o,p,"bound",available,choice,proposal)
            total["choice"]+=1
            total["bind"]+=1
            in_flight[i] = p,choice,proposal,available,before,selected,bound

        for i in IDS:
            owner, row = owners[i],step["owners"][i]
            p,choice,proposal,available,before,selected,bound = in_flight[i]
            fresh = own(o,row["fresh"])
            assert fresh.id==i and fresh.tick==t and fresh is not p
            owner.receive(fresh)
            current[i]=fresh
            acked = snapshot(owner,o,fresh,"ready")
            reachable = reach(owner,o)
            assert id(p) not in reachable["Own"] and id(choice) not in reachable["Choice"]
            assert id(proposal) not in reachable["Proposal"]
            if available is not None:
                assert id(available) not in reachable["Report"] and t==2 and i=="A"
                total["report_eviction"]+=1
            total["receive"]+=1
            emit("e21_step",root=label,actor=i,tick=t,lines=row["lines"],source=p,menu=choice.menu,
                 accepted=proposal,fresh=fresh,selected_command=choice.command,basis=choice.basis,
                 consulted=choice.consulted,phases=dict(before=before,selected=selected,bound=bound,acked=acked),
                 local_source_alias=True,retired_aliases_absent=True,report_evicted=available is not None,
                 match=True)

        if t==1:
            # Actual report commit predates both ACKs; only delivery after both is eligible.
            x,y,z = step["report_lines"]
            assert b[2]<x<a[3]<a[4]<b[4]<y<z
            prior = z
            report = o.Report(*step["report"])
            bp,bchoice,bprop,_,_,_,_ = in_flight["B"]
            assert report.sender=="B" and report.recipient=="A" and report.value==bprop.report_value==bp.local_stock[1]
            assert bchoice.command=="REPORT" and all(owners[i].receives==1 for i in IDS)
            owners["A"].receive_report(report)
            phases = snapshot(owners["A"],o,current["A"],"ready",report)
            assert owners["B"].report is None and current["A"].local_stock[1] is None
            emit("e21_report",root=label,lines=step["report_lines"],actor="A",packet=report,
                 phases=phases,after_both_acks=True,direct_R=current["A"].local_stock[1])
            total["report"]+=1
            if label=="positive":
                reject_report(owners["A"],o,report,"duplicate",label,report,emit)
                total["ingress_negative"]+=1
        else:
            assert step["report"] is None and step["report_lines"]==[]
            if t==2 and label=="positive":
                reject_report(owners["A"],o,report,"late_after_ack",label,None,emit)
                total["ingress_negative"]+=1
        # Evaluator's report object remains outside Owner for the two negatives and audit.
        assert all(owners[i].receives==t for i in IDS)
    assert all(owners[i].closed and snapshot(owners[i],o,current[i],"ready") ==
               {"Own":1,"Choice":0,"Proposal":0,"Report":0} for i in IDS)


def run():
    records = sources()
    o = provider()
    emit = emitter(o)
    total = Counter()
    try:
        emit("e21_schema",fixture_sha=FIXTURE_SHA,original_sha=ORIGINAL_SHA,source_sha=O_SHA,
             roots=ROOTS,phase_count_types=("Own","Choice","Proposal","Report"),
             scope="LOGICAL_DATA_SLOTS_ONLY",new_world_solver_calls=0)
        for record in records:
            session(o,record,emit,total)
        expected = dict(mount=6,choice=24,bind=24,receive=24,report=3,report_eviction=3,ingress_negative=2)
        assert total == Counter(expected)
        emit("e21_summary",result="E21_CONFORMANCE_COMPLETE_PENDING_EXTERNAL_AUDIT",counts=total,
             matched=24,denominator=24,solver_calls=0,new_world_commits=0,
             actor_history=False,archived_full_raw_mounted=False,old_actor_run=False,
             source_identity="NEW_LOCAL_ALIAS",reachability="COOPERATIVE_DATA_SLOTS_ONLY",
             beyond_horizon="UNKNOWN",witness="MATCH")
    except Exception as e:
        try:
            emit("e21_incomplete",counts=total,error_type=type(e).__name__,next="UNKNOWN")
        except Exception:
            pass
        raise
