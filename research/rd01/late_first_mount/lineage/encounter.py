"""Small isolated local-observation encounter, not production authority."""
import json
import math
import struct
import sys

WIRE = struct.Struct(">BBHhhb")
assert WIRE.size == 9
HIT, NO_RETURN = 1, 2
HOLD, MOVE = 0, 2
DT = 1/32
HALF = (1/8,)*3
ZERO = (0., 0., 0.)
ROOTS = {"A": (11/32, -1, -1), "R": (9/32, 1, 1), "X": (9/32, 1, -1)}
MODES = ("C", "M", "H")

def decode(data):
    assert type(data) is bytes and len(data) == WIRE.size
    tick, status, distance, x, vx, previous = WIRE.unpack(data)
    assert tick in (0, 1, 2) and status in (HIT, NO_RETURN)
    assert (status == HIT and 0 < distance <= 64) or (status == NO_RETURN and distance == 65535)
    assert (previous == -1 if tick == 0 else previous in (HOLD, MOVE))
    assert 0 <= x <= 4 and 0 <= vx <= 128
    return tick, status, distance, x, vx, previous

def choose(mode, previous, current):
    """Only a prior own observation and current own observation; no scene access."""
    t, status, r, x, vx, prior_action = decode(current)
    assert mode in MODES and t in (0,1)
    if t == 0:
        assert previous is None
        return HOLD, "UNKNOWN"
    old_t, old_status, old_r, _, _, _ = decode(previous)
    assert old_t == 0 and prior_action == HOLD
    if mode == "M":
        return MOVE, "UNKNOWN"
    if mode == "H":
        return HOLD, "UNKNOWN"
    return (MOVE if status == old_status == HIT and r > old_r else HOLD), "UNKNOWN"

def q64(x):
    assert math.isfinite(x)
    q = round(x*64)
    assert abs(x*64-q) <= 1e-9
    return q

def project(world, tick, previous_action):
    from passive_range import inspect_range
    result = inspect_range(world, "self")
    assert result.status in ("HIT", "NO_RETURN"), "out-of-scope observation: close entire run"
    status = HIT if result.status == "HIT" else NO_RETURN
    assert status == HIT or result.distance_m is None
    distance = q64(result.distance_m) if status == HIT else 65535
    own = world.objects[0]
    packet = WIRE.pack(tick, status, distance, q64(own.position[0]),
                       q64(own.velocity[0]), previous_action)
    decode(packet)
    return packet

def admit(world):
    """Whole fixed evaluator family only; never return a rejection as actor data."""
    assert world.version == 2 and world.dt == DT and not world.environment.ground_enabled and world.environment.gravity == ZERO
    assert tuple(world.definitions) == ("box",) and len(world.objects) == 2
    definition = world.definitions["box"]
    assert not definition.joints and not definition.emotion_motors and len(definition.parts) == 1
    p = definition.parts[0]
    assert p.primitive == "box" and p.visible and p.collision and p.half == HALF
    assert p.offset == p.rotation == ZERO and p.joint is None and p.mesh is None and p.sdf is None
    assert [o.id for o in world.objects] == ["self", "other"]
    for o in world.objects:
        assert o.kind == "box" and o.dynamic and o.mass == 1 and o.restitution == 0
        assert o.drive_acceleration == 64 and o.rotation == o.angular_velocity == ZERO and o.scale == (1.,)*3
        assert o.position[1:] == (0.,1.) and o.velocity[1:] == (0.,0.) and not o.motion_loop
        assert -1 <= o.position[0] <= 1 and -2 <= o.velocity[0] <= 2
        assert not o.motors and not o.part_materials and not o.morph_weights
    a, b = world.objects
    assert a.agent is not None and a.agent.mode == "idle" and b.agent is None
    assert b.position[0]-a.position[0] >= 1/4-1e-12, "unsupported post-step overlap"
    assert len(b.motion) == 2 and [k.time for k in b.motion] == [0.,DT]
    assert all(k.velocity in ((-1.,0.,0.), (1.,0.,0.)) and not k.targets for k in b.motion)
    assert b.motion_start == 0

def admit_initial(world):
    admit(world)
    a,b = world.objects
    assert a.position[0] == a.velocity[0] == 0 and not a.motion and a.motion_start == 0
    assert b.velocity == b.motion[0].velocity
    assert (b.position[0], b.velocity[0], b.motion[1].velocity[0]) in ROOTS.values()


def make_world(spec):
    from genesis_lite.world.contracts import World, Definition, Part, Object, Environment, Keyframe
    from genesis_lite.world.autonomy import AgentState
    x, v0, v1 = spec
    definition = Definition(parts=[Part(id="body", primitive="box", half=HALF)])
    a = Object(id="self", kind="box", position=(0.,0.,1.), mass=1, restitution=0,
               drive_acceleration=64, agent=AgentState(mode="idle"))
    b = Object(id="other", kind="box", position=(x,0.,1.), velocity=(v0,0.,0.),
               mass=1, restitution=0, drive_acceleration=64,
               motion=[Keyframe(time=0,velocity=(v0,0.,0.)),Keyframe(time=DT,velocity=(v1,0.,0.))])
    return World(definitions={"box":definition}, objects=[a,b],
                 environment=Environment(gravity=ZERO,ground_enabled=False),dt=DT)

class LocalEncounter:
    """Trusted evaluator: one admitted in-memory world and its actual own receipts."""
    def __init__(self, world):
        from genesis_lite.world.physics import ReferencePhysics
        admit_initial(world)
        self.world = world.model_copy(deep=True)
        self.physics = ReferencePhysics()
        self.tick = 0
        self.packet = project(self.world, 0, -1)

    def advance(self, action):
        from genesis_lite.world.contracts import Keyframe
        assert self.tick in (0,1) and action in (HOLD,MOVE)
        assert self.tick != 0 or action == HOLD
        source = self.world
        unchanged = source.model_dump_json()
        request = source.model_copy(deep=True)
        self_time = self.tick * DT
        request.objects[0].motion_start = self_time
        request.objects[0].motion = [Keyframe(time=0,velocity=(action,0.,0.))]
        # Only selected own motion target changes; ReferencePhysics returns the consequence.
        returned = self.physics.step(request, self_time)
        assert source.model_dump_json() == unchanged
        assert returned.objects[1].motion == source.objects[1].motion
        admit(returned)
        self.world = returned
        self.tick += 1
        self.packet = project(returned, self.tick, action)
        return self.packet

    def state(self):
        """Evaluator-only state, never passed to choose()."""
        a,b = self.world.objects
        gap = b.position[0]-a.position[0]-1/4
        return (q64(a.position[0]),q64(b.position[0]),q64(a.velocity[0]),
                q64(b.velocity[0]),q64(gap),decode(self.packet)[2])

# Expected independent hand-trace table, units of 1/64m and 1/64m/s.
EXPECTED = {
    ("A",HOLD):(0,18,0,-64,2,10), ("A",MOVE):(3,19,32,32,0,8),
    ("R",HOLD):(0,22,0,64,6,14), ("R",MOVE):(4,22,128,64,2,10),
    ("X",HOLD):(0,18,0,-64,2,10), ("X",MOVE):(3,19,32,32,0,8),
}

def emit(obj):
    print(json.dumps(obj,sort_keys=True,separators=(",",":")),flush=True)

def run():
    initial = {r:make_world(spec) for r,spec in ROOTS.items()}
    for world in initial.values():
        admit_initial(world)
    rows = []
    receipts = {}
    for root, world in initial.items():
        for mode in MODES:
            ef = LocalEncounter(world)
            initial_packet = ef.packet
            assert decode(initial_packet) == (0,HIT,14 if root=="A" else 10,0,0,-1)
            previous = None
            for tick in range(2):
                current = ef.packet
                selected, forecast = choose(mode,previous,current)
                assert forecast == "UNKNOWN"
                emit({"kind":"precommit","root":root,"mode":mode,"tick":tick,
                      "previous":previous.hex() if previous is not None else None,
                      "own_packet":current.hex(),"action":selected,"clearance":forecast})
                fresh = ef.advance(selected)
                state = ef.state()
                a,b = ef.world.objects
                raw = [float(v).hex() for v in (a.position[0],b.position[0],a.velocity[0],b.velocity[0])]
                emit({"kind":"actual_receipt","root":root,"mode":mode,"tick":tick+1,
                      "own_packet":fresh.hex(),"state_q64":state,"raw_x_v_hex":raw})
                if tick == 0:
                    assert state == (0,20,0,-64 if root=="A" else 64,4,12)
                    assert decode(fresh) == (1,HIT,12,0,0,HOLD)
                    receipts[root,mode] = (initial_packet,fresh)
                else:
                    expected_action = HOLD if mode=="H" or (mode=="C" and root=="A") else MOVE
                    assert selected == expected_action
                    assert state == EXPECTED[root,selected]
                    # The hidden evaluator comparison is never an actor contact sensor.
                    corrected = state[0] != 4 if selected==MOVE else state[0]!=0
                    rows.append({"root":root,"mode":mode,"action":selected,"state_q64":state,
                                 "overlap_correction":corrected,"clearance":"UNKNOWN"})
                previous = current
            assert ef.tick==2
    assert len(rows)==9
    for mode in MODES:
        a,r,x = (receipts[k,mode] for k in ("A","R","X"))
        assert a[1]==r[1]==x[1] and a[0]!=r[0] and r==x
    totals={m:{"paid_steps":6,"advance_q64":sum(r["state_q64"][0] for r in rows if r["mode"]==m),
               "overlap_corrections":sum(r["overlap_correction"] for r in rows if r["mode"]==m)} for m in MODES}
    assert totals == {"C":{"paid_steps":6,"advance_q64":7,"overlap_corrections":1},
                      "M":{"paid_steps":6,"advance_q64":10,"overlap_corrections":2},
                      "H":{"paid_steps":6,"advance_q64":0,"overlap_corrections":0}}
    assert "torch" not in sys.modules
    emit({"kind":"summary","steps":18,"rows":rows,"totals":totals,
          "same_current_all_roots":True,"same_complete_history_R_X":True,"torch_imported":False})
