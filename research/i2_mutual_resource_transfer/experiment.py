"""Bounded simulator-only exchange source: two private proposals, one physics step, one ledger."""
import json
import sys
from collections import Counter

import numpy as np
from encounter import DT, HALF, ZERO as ZERO3, q64
from genesis_lite.world.autonomy import AgentState
from genesis_lite.world.contracts import Definition, Environment, Keyframe, Object, Part, World
from genesis_lite.world.geometry import ReferenceGeometry
from genesis_lite.world.physics import ReferencePhysics
from genesis_lite.world.render import ReferenceRenderer
from ledger import Ledger, ZERO
from policy import Own, propose, forecast


PANEL = (
    ("near-complement", 22, ((5, 0), (0, 5)), (3, 0), False),
    ("near-refusal", 22, ((5, 0), (3, 2)), (0, 3), False),
    ("far-forced", 30, ((5, 0), (0, 5)), (3, 0), True),
)


def emit(**r):
    print(json.dumps(r, sort_keys=True, separators=(",", ":")), flush=True)


def world_for(bx):
    return World(definitions={"box": Definition(parts=[Part(id="body", primitive="box", half=HALF)])},
                 objects=[Object(id=tag, kind="box", position=(x/64, 0., 1.), mass=1,
                                 restitution=0, drive_acceleration=64, agent=AgentState(mode="idle"))
                          for tag, x in (("A", 0), ("B", bx))],
                 dt=DT, environment=Environment(gravity=ZERO3, ground_enabled=False))


def physical(w):
    """Evaluator-only family admission and real world-space facing-surface separation."""
    assert w.version == 2 and w.dt == DT and w.environment.gravity == ZERO3 and not w.environment.ground_enabled
    assert tuple(w.definitions) == ("box",) and tuple(o.id for o in w.objects) == ("A", "B")
    definition = w.definitions["box"]
    assert len(definition.parts) == 1 and not definition.joints and not definition.emotion_motors
    p = definition.parts[0]
    assert p.id == "body" and p.primitive == "box" and p.visible and p.collision and p.half == HALF
    assert p.offset == p.rotation == ZERO3 and p.joint is None and p.mesh is None and p.sdf is None
    poses, velocities, bounds = [], [], []
    for obj in w.objects:
        assert obj.kind == "box" and obj.dynamic and obj.mass == 1 and obj.restitution == 0
        assert obj.rotation == obj.angular_velocity == ZERO3 and obj.scale == (1.,)*3
        assert obj.position[1:] == (0., 1.) and obj.velocity[1:] == (0., 0.)
        assert obj.agent is not None and obj.agent.mode == "idle" and obj.drive_acceleration == 64
        assert not obj.motion_loop and not obj.motors and not obj.part_materials and not obj.morph_weights
        s, = ReferenceGeometry().surfaces(obj, definition)
        assert s.visible and s.collision and s.primitive == "box"
        lo, hi = s.bounds()
        poses.append(tuple(map(q64, obj.position)))
        velocities.append(tuple(map(q64, obj.velocity)))
        bounds.append((q64(lo[0]), q64(hi[0])))
    gap = bounds[1][0] - bounds[0][1]
    assert gap >= 0
    return {"poses_q": tuple(poses), "v_q": tuple(velocities), "bounds_x_q": tuple(bounds), "face_gap_q": gap}


def ray(w, i, s, counts):
    """One actual, anonymous, opponent-facing local ray from the actor center."""
    obj, target = w.objects[i], w.objects[1-i]
    surf, = ReferenceGeometry().surfaces(target, w.definitions[target.kind])
    origin = np.asarray(obj.position, float)
    assert not (np.abs((origin - surf.center) @ surf.rotation) <= surf.half+1e-5).all()
    raw, _, _ = ReferenceRenderer.hit(surf, origin, np.array([[1. if i == 0 else -1., 0., 0.]]))
    distance = float(raw[0])
    assert 1e-5 < distance <= 1
    r = q64(distance)
    assert r - 8 == s["face_gap_q"]
    counts["actual_rays"] += 1
    return r


def own(t, i, s, observed, ledger, intent, receipt):
    return Own(t, 2-t, s["poses_q"][i], s["v_q"][i], observed, ledger.reserve[i], ledger.alive(i),
               intent, *receipt)


def physical_step(w, t, intents):
    before = w.model_dump_json()
    target = w.model_copy(deep=True)
    for obj, intent in zip(target.objects, intents):
        if intent is None:
            # Dead participant has no command; its inert collision geometry is retained.
            obj.motion = []
        else:
            obj.motion_start = (t-1)*DT
            obj.motion = [Keyframe(time=0, velocity=ZERO3)]
    result = ReferencePhysics().step(target, (t-1)*DT)
    assert w.model_dump_json() == before
    return result


def run():
    counts = Counter()
    first = {}
    paths = {}
    for root, bx, reserves, spent, forced in PANEL:
        w, ledger = world_for(bx), Ledger(reserves, spent)
        s = physical(w)
        packets = [own(0, i, s, ray(w, i, s, counts), ledger, "INIT", ("INIT", ZERO, ZERO))
                   for i in (0, 1)]
        counts["mounts"] += len(packets)
        emit(kind="mount", root=root, own_packets=[p._asdict() for p in packets],
             evaluator_state=s, ledger=ledger.snapshot(), forced_diagnostic=forced)
        path = []
        for t in (1, 2):
            live = tuple(ledger.alive(i) for i in (0, 1))
            bids = []
            for i, packet in enumerate(packets):
                if not live[i]:
                    assert packet is None
                    bids.append(None)
                    continue
                assert packet.alive and packet.tick == t-1 and packet.reserve_xy == ledger.reserve[i]
                natural = propose(packet)
                # For control only: externally forced reciprocal bids. Never send root/forcing to the policy.
                bid = ("X_FOR_Y", "Y_FOR_X")[i] if forced else natural
                prediction = forecast(packet, bid)
                bids.append(bid)
                emit(kind="precommit", root=root, tick=t, actor=i, own_packet=packet._asdict(),
                     natural_intent=natural, selected_intent=bid, forecast=prediction,
                     physical_intent="HOLD", forced=forced)
                counts["precommits"] += 1
                if t == 1 and i == 0:
                    first[root] = (packet, bid, prediction)
            bids = tuple(bids)
            state_before = ledger.snapshot()
            candidate = physical_step(w, t, bids)
            counts["world_steps"] += 1
            post = physical(candidate)
            observed = [ray(candidate, i, post, counts) if live[i] else None for i in (0, 1)]
            old_rays = tuple(p.ray_q if p is not None else None for p in packets)
            at_rest = (s["poses_q"] == post["poses_q"] and
                       all(v == (0, 0, 0) for v in (*s["v_q"], *post["v_q"])))
            in_range = (all(d is not None and 0 <= d-8 <= 8 for d in (*old_rays, *observed))
                        and max(s["face_gap_q"], post["face_gap_q"]) <= 8)
            gate = "NOT_AT_REST" if not at_rest else ("ELIGIBLE" if in_range else "RANGE")
            emit(kind="solver_return", root=root, tick=t, state_before=s, state_return=post,
                 raw_pose_velocity_hex=[[float(z).hex() for z in (*o.position, *o.velocity)]
                                        for o in candidate.objects], pre_rays_q=old_rays,
                 return_rays_q=observed, both_active=all(live), rest=at_rest,
                 physical_gate=gate if all(live) else "NO_LIVE_PAIR")
            after, events, reports = ledger.tick(t, bids, gate)
            assert ledger.snapshot() == state_before
            # Single commit of validated candidates; only now deliver own projections.
            w, ledger, s = candidate, after, post
            delivered = [own(t, i, s, observed[i], ledger, bids[i], reports[i]) if live[i] else None
                         for i in (0, 1)]
            counts["fresh_receipts"] += sum(p is not None for p in delivered)
            counts["events"] += len(events)
            outcomes = [e["outcome"] for e in events if e["kind"] == "exchange"]
            assert len(outcomes) == 1
            outcome = outcomes[0]
            counts[outcome] += 1
            snap = ledger.snapshot()
            emit(kind="committed_tick", root=root, tick=t, exchange_outcome=outcome,
                 fresh_own_receipts=[p._asdict() if p is not None else None for p in delivered],
                 ledger_before=state_before, events=events, committed_ledger=snap)
            path.append((tuple(ledger.reserve), ledger.spent, tuple(ledger.corpse), snap["alive"], outcome))
            packets = [p if p is not None and p.alive and t < 2 else None for p in delivered]
        paths[root] = tuple(path)
    # Compare against preregistered controls only once every actual trajectory is retained.
    assert first["near-complement"] == first["near-refusal"] and first["near-complement"][1:] == (
        "X_FOR_Y", "UNKNOWN_IF_RECIPROCATED")
    assert paths == {
        "near-complement": ((((3, 0), (0, 3)), (5, 2), (ZERO, ZERO), (True, True), "MATCH"),
                            (((1, 0), (0, 1)), (7, 4), (ZERO, ZERO), (True, True), "MATCH")),
        "near-refusal": (((ZERO, (2, 1)), (1, 4), ((6, 1), ZERO), (False, True), "UNMATCHED"),
                         ((ZERO, (1, 0)), (2, 5), ((6, 1), ZERO), (False, True), "NO_OFFERS")),
        "far-forced": (((ZERO, ZERO), (3, 0), ((6, 1), (1, 6)), (False, False), "RANGE"),
                       ((ZERO, ZERO), (3, 0), ((6, 1), (1, 6)), (False, False), "NO_OFFERS")),
    }
    for k, expected in (("world_steps", 6), ("mounts", 6), ("actual_rays", 15), ("precommits", 9),
                        ("fresh_receipts", 9), ("MATCH", 2), ("UNMATCHED", 1), ("RANGE", 1), ("NO_OFFERS", 2)):
        assert counts[k] == expected, (k, counts[k], expected)
    assert "torch" not in sys.modules
    emit(kind="summary", counters=dict(counts), results=paths,
         identical_first_legal_A_near=True, fixed_type_totals_xy=[10, 7],
         family="two private hand-specified policies; forced far control is not a natural choice")
