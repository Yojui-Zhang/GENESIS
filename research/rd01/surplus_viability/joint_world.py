"""Single E09 world, one actual per cut. Own inputs never include this ledger."""
from collections import Counter
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from time import monotonic_ns
from typing import NamedTuple
import sys

from consumer import Own, Owner, Proposal, REST, allowed, validate

D_SHA = "ec40464ded952d7f5b9361d508395110ff9e7908bc20c3af0e061b2387dbde1e"
path = Path(__file__).resolve().parent / "world_source/W02-D/experiment.py"
assert sha256(path.read_bytes()).hexdigest() == D_SHA
spec = spec_from_file_location("_e09_geometry_types_and_emit", path)
assert spec and spec.loader and spec.name not in sys.modules
D = module_from_spec(spec)
sys.modules[spec.name] = D
spec.loader.exec_module(D)
assert D.LOG_BYTES == 0 and D.CAP == 131072 and D.DT == 1/32
emit = D.emit


class Ledger(NamedTuple):
    reserve: int
    body: int
    left: int
    right: int
    locked: int
    spent: int


def valid(l):
    assert type(l) is Ledger and all(type(v) is int and v >= 0 for v in l) and sum(l) == 12
    assert (l.body, l.locked) == ((2, 0) if l.reserve > 0 else (0, 2))
    return l


def world_for():
    obj = D.Object(id="B", kind="box", position=(0., 0., 1.), velocity=D.ZERO, angular_velocity=D.ZERO,
                   mass=1, restitution=0, drive_acceleration=64, agent=D.AgentState(mode="idle", memory=()))
    return D.World(definitions={"box": D.Definition(parts=[D.Part(id="body", primitive="box", half=D.HALF)])},
                   objects=[obj], dt=D.DT, environment=D.Environment(gravity=D.ZERO, ground_enabled=False))


def geometry_cut(w, g):
    assert w.version == 2 and w.dt == D.DT and w.environment.gravity == D.ZERO and not w.environment.ground_enabled
    o, = w.objects
    assert o.id == "B" and o.kind == "box" and tuple(w.definitions) == ("box",)
    definition = w.definitions[o.kind]
    part, = definition.parts
    assert not definition.joints and not definition.emotion_motors and part.id == "body" and part.primitive == "box"
    assert part.visible and part.collision and part.half == D.HALF and part.offset == part.rotation == D.ZERO
    assert part.joint is None and part.mesh is None and part.sdf is None and o.scale == (1.,)*3
    assert o.rotation == o.angular_velocity == D.ZERO and o.mass == 1 and o.restitution == 0 and o.drive_acceleration == 64
    assert not o.motion_loop and not o.motors and not o.part_materials and not o.morph_weights
    if o.dynamic:
        assert o.agent is not None and o.agent.mode == "idle" and not o.agent.memory and o.agent.decisions == 0
    else:
        assert o.agent is None and not o.motion
    pose, vel = (tuple(map(D.q64, v)) for v in (o.position, o.velocity))
    assert pose[1:] == (0, 64) and vel[1:] == (0, 0)
    surface, = g.surfaces(o, definition)
    assert surface.visible and surface.collision and surface.primitive == "box"
    lo, hi = (tuple(map(D.q64, v)) for v in surface.bounds())
    assert (lo, hi) == tuple(tuple(q+n for q in pose) for n in (-8, 8))
    margins = tuple((min(hi[0], b[0])-max(lo[0], a[0]), min(hi[2], b[2])-max(lo[2], a[2]),
                     lo[1]-b[1]) for a, b in D.REGIONS)
    reach = tuple(x > 0 and z > 0 and 0 <= gap <= 8 and vel == REST for x, z, gap in margins)
    assert sum(reach) <= 1
    return dict(id=o.id, dynamic=o.dynamic, pose=pose, vel=vel, hex=tuple(float(v).hex() for v in
                (*o.position, *o.velocity)), aabb=(lo, hi), margins=margins, reach=reach)


def own(t, c, l, cmd, report):
    alive = valid(l).reserve > 0
    assert c["dynamic"] == alive
    stocks = tuple(n if alive and measured else None for n, measured in
                   zip((l.left, l.right), c["reach"], strict=True))
    return validate(Own(c["id"], t, l.reserve, alive, c["pose"], c["vel"], stocks, cmd, *report))


class Gate:
    def __init__(self, source):
        assert validate(source).alive
        self.source, self.accepted = source, None
        self.sealed = self.committed = False

    def submit(self, p):
        assert self.accepted is None and not self.sealed and not self.committed
        assert type(p) is Proposal and p.source is self.source and p.id == self.source.id
        assert type(p.tick) is int and p.tick == self.source.tick and p.command in allowed(self.source)
        self.accepted = p
        return self.accepted

    def seal(self):
        assert self.accepted is not None and not self.sealed and not self.committed
        self.sealed = True
        return self.accepted

    def finish(self, fresh):
        p = self.accepted
        assert self.sealed and not self.committed and validate(fresh).id == p.id
        assert fresh.tick == p.tick+1 and fresh.previous == p.command
        assert fresh.reserve == p.source.reserve-1+fresh.amount
        self.committed = True
        return fresh


def classify(a, b, cmd):
    """Only classify actual returned transport. A zero-valued stock is not an absent target."""
    assert a["dynamic"] and b["dynamic"] and a["id"] == b["id"] == "B"
    if cmd == "COLLECT":
        assert a["pose"] == b["pose"] and a["vel"] == b["vel"] == REST
        targets = [r for r, before, after in zip(D.REGION_IDS, a["reach"], b["reach"], strict=True)
                   if before and after]
        assert len(targets) == 1
        return targets[0], None
    if cmd == "H":
        assert b["pose"] == a["pose"] and b["vel"] == REST
        return None, ("HELD" if a["vel"] == REST else "BRAKED")
    assert cmd in ("MOVE+", "MOVE-") and a["vel"] == REST
    sign = 1 if cmd == "MOVE+" else -1
    assert a["pose"][0] == (0 if sign == 1 else 2) and b["pose"][0] == a["pose"][0]+2*sign
    assert a["pose"][1:] == b["pose"][1:] and b["vel"] == (64*sign, 0, 0) and not any(b["reach"])
    return None, "MOVED"


def settle(l, p, target, motion):
    """Conserving, real post-upkeep inventory debit; expiry absorbs any pending command."""
    assert valid(l).reserve == p.source.reserve and l.reserve > 0
    debit = l.reserve-1
    staged = valid(l._replace(reserve=debit, spent=l.spent+1,
                              body=l.body if debit else 0, locked=l.locked if debit else l.locked+l.body))
    events = [("upkeep", None, 1, staged)]
    if debit == 0:
        events.append(("expiry", None, l.body, staged))  # same fully valid atomic snapshot
        report = ("EXPIRED", 0)
    elif p.command == "COLLECT":
        field = {"L": "left", "R": "right"}[target]
        available = getattr(staged, field)
        amount = min(2, available)
        staged = valid(staged._replace(reserve=debit+amount, **{field:available-amount}))
        events.append(("collection", target, amount, staged))
        report = ("COLLECT_GRANTED" if amount else "NO_STOCK", amount)
    else:
        assert target is None and motion in ("MOVED", "HELD", "BRAKED")
        report = (motion, 0)
    assert l.left+l.right-staged.left-staged.right == report[1]
    assert staged.reserve == l.reserve-1+report[1]
    return staged, events, report


def commit_world(returned, l):
    if l.reserve:
        return returned
    original = returned.model_dump_json()
    payload = returned.model_dump()
    marker, = payload["objects"]
    assert marker["id"] == "B" and marker["dynamic"] and marker["agent"] is not None
    assert tuple(marker["velocity"]) == D.ZERO
    marker.update(dynamic=False, agent=None, motion=[])
    committed = D.World.model_validate(payload)
    assert returned.model_dump_json() == original and committed.model_dump() == payload
    return committed


def comparator(p):
    """Evaluator-only same-info, zero-memory baseline; no step/chooser invoked on alternatives."""
    if p.velocity == REST and p.reserve >= 2:
        left, right = p.local_stock
        if (left is not None and left >= 1) or (right is not None and right >= 1):
            return "COLLECT"
        if left == 0 and right is None and p.pose[0] == 0 and p.reserve >= 4:
            return "MOVE+"
    return "H"


def run():
    counts, history = Counter(), []
    emit("schema", version="RD01-E09", routes=("B",), own_fields=Own._fields,
         proposal_fields=Proposal._fields, ledger_fields=Ledger._fields, helper=D_SHA,
         stock_order=D.REGION_IDS, regions_q=D.REGIONS, dt=D.DT, harvest_cap=2,
         unchosen="NOT_MEASURED", analytic_old_cap="NOT_RUN")
    w, geom = world_for(), D.ReferenceGeometry()
    physics = D.ReferencePhysics(geom)
    ledger = valid(Ledger(2, 2, 4, 4, 0, 0))
    cut = geometry_cut(w, geom)
    initial = own(0, cut, ledger, "INIT", ("NONE", 0))
    owner = Owner(initial)
    cur = initial
    counts.update(init=1, physical_appearance=1, ledger_appearance=1)
    emit("init", tick=0, physical=cut, ledger=ledger, own=initial)
    for t in range(1, 11):  # evaluator budget, not an actor input
        if not cur.alive:
            break
        try:
            assert cur is (initial if t == 1 else history[-1][1]) and cur is owner.current
            src_dump = w.model_dump_json()
            src = geometry_cut(w, geom)
            assert src == cut and cur == own(t-1, src, ledger, cur.previous, (cur.outcome, cur.amount))
            gate = Gate(cur)
            cmd = owner.propose(gate.source)
            assert owner.selected[:2] == (cur, cmd) and owner.selected[0] is cur and gate.accepted is None
            counts["callback"] += 1
            emit("choice", tick=t, source=cur, cmd=cmd, reason=owner.selected[2], legal=allowed(cur),
                 unchosen="UNKNOWN")
            proposed = Proposal(cur.id, cur.tick, cmd, cur)
            accepted = gate.submit(proposed)
            counts["proposal"] += 1
            counts["init_source" if t == 1 else "continuity"] += 1
            emit("accepted", tick=t, proposal=accepted)
            assert accepted is proposed is gate.accepted and accepted.source is cur
            owner.bind(accepted)
            assert owner.pending is gate.seal() is accepted
            counts["bind"] += 1
            emit("bind", tick=t, proposal=accepted, bind_count=owner.binds)
            counts.update(precommit=1, physical_appearance=1, ledger_appearance=1)
            emit("precommit", tick=t, proposal=accepted, physical=src, ledger=ledger)
            driven = w.model_copy(deep=True)
            obj, = driven.objects
            assert obj.id == accepted.id and obj.dynamic
            obj.motion_start = (t-1)*D.DT
            vx = {"MOVE+":1., "MOVE-":-1., "H":0., "COLLECT":0.}[accepted.command]
            obj.motion = [D.Keyframe(time=0, velocity=(vx, 0., 0.))]
            driven_dump = driven.model_dump_json()
            counts["solver_call"] += 1
            emit("solver_start", tick=t, cmd=accepted.command, drive_vx=vx.hex(), call=counts["solver_call"])
            start = monotonic_ns()
            returned = physics.step(driven, (t-1)*D.DT)
            elapsed = monotonic_ns()-start
            counts["solver"] += 1
            assert w.model_dump_json() == src_dump and driven.model_dump_json() == driven_dump
            try:
                after = geometry_cut(returned, geom)
            except Exception:
                emit("invalid_return", tick=t, raw=D.raw_hex(returned), next="UNKNOWN")
                raise
            counts["physical_appearance"] += 1
            emit("solver_return", tick=t, physical=after, solver_ns=elapsed)
            target, movement = classify(src, after, accepted.command)
            staged, events, report = settle(ledger, accepted, target, movement)
            for kind, region, amount, snapshot in events:
                counts[kind] += 1
                counts["ledger_appearance"] += 1
                emit("event", tick=t, route=accepted.id, event=kind, region=region, amount=amount, ledger=snapshot)
            w = commit_world(returned, staged)
            cut = geometry_cut(w, geom)
            assert all(cut[k] == after[k] for k in cut if k != "dynamic")
            assert cut["dynamic"] == (staged.reserve > 0)
            ledger = staged
            counts.update(world_commit=1, physical_appearance=1, ledger_appearance=1)
            emit("world_commit", tick=t, physical=cut, ledger=ledger, marker=not cut["dynamic"])
            f = own(t, cut, ledger, accepted.command, report)
            delivered = gate.finish(f)
            assert gate.committed and delivered is f and owner.pending is accepted
            counts["fresh"] += 1
            emit("commit", tick=t, fresh=f, active_next=(f.id,) if f.alive else ())
            owner.receive(delivered)
            assert owner.current is f and owner.pending is owner.selected is None and owner.closed == (not f.alive)
            counts["receive"] += 1
            counts["terminal_receive"] += int(not f.alive)
            counts[accepted.command] += 1
            counts[f.outcome] += 1
            emit("receive", tick=t, route=f.id, fresh=delivered, receive_count=owner.receives, closed=owner.closed)
            history.append((accepted, f))
            cur = f
        except Exception:
            emit("incomplete", tick=t, counts=counts, next="UNKNOWN")
            raise
    assess(initial, owner, history, ledger, counts)


def assess(initial, owner, rows, l, c):
    prev, travel, matched = initial, 0, 0
    for p, f in rows:
        assert p.source is prev and f.tick == p.tick+1 and f.previous == p.command
        travel += abs(f.pose[0]-prev.pose[0])
        matched += int(comparator(prev) == p.command)
        prev = f
    assert prev is owner.current and owner.pending is owner.selected is None
    obs = dict(commands=tuple(p.command for p,_ in rows), reserve=tuple(f.reserve for _,f in rows),
               outcome=tuple(f.outcome for _,f in rows), stock=(initial.local_stock, *(f.local_stock for _,f in rows)),
               grants=tuple(f.amount for _,f in rows if f.outcome == "COLLECT_GRANTED"),
               living_ticks=sum(f.alive for _,f in rows), travel_q=travel, same_info_matches=matched,
               terminal_tick=prev.tick if not prev.alive else None)
    expected_counts = Counter(init=1, callback=10, proposal=10, bind=10, receive=10, fresh=10, init_source=1,
                              continuity=9, terminal_receive=1, precommit=10, solver_call=10, solver=10, world_commit=10,
                              physical_appearance=31, ledger_appearance=36, upkeep=10, collection=4, expiry=1,
                              COLLECT=4, H=5, COLLECT_GRANTED=4, MOVED=1, BRAKED=1, HELD=3, EXPIRED=1)
    expected_counts["MOVE+"] = 1
    match = (c == expected_counts and owner.calls == owner.binds == owner.receives == 10 and owner.closed
             and obs["commands"] == ("COLLECT","COLLECT","MOVE+","H","COLLECT","COLLECT","H","H","H","H")
             and obs["reserve"] == (3,4,3,2,3,4,3,2,1,0)
             and obs["outcome"] == ("COLLECT_GRANTED","COLLECT_GRANTED","MOVED","BRAKED","COLLECT_GRANTED",
                                    "COLLECT_GRANTED","HELD","HELD","HELD","EXPIRED")
             and obs["stock"] == ((4,None),(2,None),(0,None),(None,None),(None,4),(None,2),
                                  (None,0),(None,0),(None,0),(None,0),(None,None))
             and obs["grants"] == (2,2,2,2) and (obs["living_ticks"],travel,matched,obs["terminal_tick"]) == (9,2,10,10)
             and valid(l) == Ledger(0,0,0,0,2,10))
    emit("close", counts=c, final=l, measured=obs, predicted_match=match, prior_trace_bytes=D.LOG_BYTES,
         no_alternatives_run=True, next="UNKNOWN")
    assert match, "preregistered mismatch; preserve actual, no retry"
    emit("summary", result="E09_SURPLUS_VIABILITY_PENDING_EXTERNAL_AUDIT", prior_trace_bytes=D.LOG_BYTES,
         cap_bytes=D.CAP, next="UNKNOWN")
