"""Two private, persistent in-memory goal consumers sharing one virtual tick."""
import json
import struct
import sys

from encounter import DT, HALF, ZERO, q64
from passive_range import inspect_range

WIRE=struct.Struct(">BBHhhb")
HIT, NO_RETURN, INITIAL=1,2,-128
assert WIRE.size==9
PORTS=("A","B")
ORIGINS=(0.,9*DT)

def decode(raw):
    assert type(raw) is bytes and len(raw)==9
    t,s,r,x,v,p=WIRE.unpack(raw)
    assert 0<=t<=6 and s in (HIT,NO_RETURN)
    assert (0<r<=64 if s==HIT else r==65535)
    assert (p==INITIAL if t==0 else p in (-1,0,1,2))
    assert -16<=x<=16 and -128<=v<=128
    return t,s,r,x,v,p

class Individual:
    """Private logical memory and goal. W9 is own observation, not auth token."""
    def __init__(self, kind, goals):
        assert kind in ("follow","waypoint")
        self.kind=kind
        self.goals=tuple(goals)
        assert (len(self.goals)==1 if kind=="follow" else len(self.goals)==2)
        self.cursor=0
        self.last=None
        self.last_action=INITIAL
    def propose(self, raw):
        t,s,r,x,v,p=decode(raw)
        assert t<6 and p==self.last_action
        old=self.last
        assert (old is None if t==0 else decode(old)[0]==t-1)
        if self.kind=="follow":
            action=2 if (x<self.goals[0] and old is not None and
                decode(old)[1]==s==HIT and r>decode(old)[2]) else 0
        else:
            assert self.cursor in (0,1)
            if self.cursor==0 and x==self.goals[0]:
                self.cursor=1
            goal=self.goals[self.cursor]
            action=(goal>x)-(goal<x)
        self.last=raw
        self.last_action=action
        return action,"UNKNOWN"
    def finish(self,raw):
        t,s,r,x,v,p=decode(raw)
        assert t==6 and self.last is not None and decode(self.last)[0]==5
        assert p==self.last_action
        self.last=raw
        return x==self.goals[-1] and v==0

def make_world():
    from genesis_lite.world.contracts import World, Definition, Part, Object, Environment
    from genesis_lite.world.autonomy import AgentState
    body=Definition(parts=[Part(id="body",primitive="box",half=HALF)])
    return World(definitions={"box":body},objects=[
        Object(id=name,kind="box",position=(x,0.,1.),mass=1,restitution=0,
               drive_acceleration=64,agent=AgentState(mode="idle"))
        for name,x in zip(PORTS,ORIGINS)],dt=DT,
        environment=Environment(ground_enabled=False,gravity=ZERO))

def admit(world, initial=False):
    assert world.version==2 and world.dt==DT and not world.environment.ground_enabled and world.environment.gravity==ZERO
    assert tuple(world.definitions)==("box",) and tuple(o.id for o in world.objects)==PORTS
    definition=world.definitions["box"]
    assert not definition.joints and not definition.emotion_motors and len(definition.parts)==1
    part=definition.parts[0]
    assert part.primitive=="box" and part.half==HALF and part.visible and part.collision
    assert part.offset==part.rotation==ZERO and part.mesh is None and part.sdf is None and part.joint is None
    for o,origin in zip(world.objects,ORIGINS):
        assert o.dynamic and o.mass==1 and o.restitution==0 and o.drive_acceleration==64 and o.kind=="box"
        assert o.position[1:]==(0.,1.) and o.velocity[1:]==(0.,0.)
        assert o.rotation==o.angular_velocity==ZERO and o.scale==(1.,)*3 and not o.motion_loop
        assert -1<=o.position[0]<=1 and -2<=o.velocity[0]<=2
        assert o.agent is not None and o.agent.mode=="idle" and not o.motors
        assert not o.part_materials and not o.morph_weights
        if initial:
            assert o.position[0]==origin and o.velocity==ZERO and not o.motion
    a,b=world.objects
    assert b.position[0]-a.position[0]>=1/4-1e-12

def observe(world, tick, previous):
    """Both private projections from same unchanged world; evaluator-only routing."""
    before=world.model_dump_json()
    packets=[]
    for o,origin,action in zip(world.objects,ORIGINS,previous):
        observed=inspect_range(world,o.id)
        # UNKNOWN from out-of-family geometry is not provided to either actor.
        assert observed.status in ("HIT","NO_RETURN")
        s=HIT if observed.status=="HIT" else NO_RETURN
        assert s==HIT or observed.distance_m is None
        r=q64(observed.distance_m) if s==HIT else 65535
        raw=WIRE.pack(tick,s,r,q64(o.position[0]-origin),q64(o.velocity[0]),action)
        decode(raw)
        packets.append(raw)
    assert world.model_dump_json()==before
    return tuple(packets)

class SharedLoop:
    def __init__(self,world):
        from genesis_lite.world.physics import ReferencePhysics
        admit(world,initial=True)
        self.world=world.model_copy(deep=True)
        self.solver=ReferencePhysics()
        self.tick=0
        self.packets=observe(self.world,0,(INITIAL,INITIAL))
    def advance(self,actions):
        from genesis_lite.world.contracts import Keyframe
        assert self.tick<6 and type(actions) is tuple and len(actions)==2
        assert actions[0] in (0,2) and actions[1] in (-1,0,1)
        source=self.world
        before=source.model_dump_json()
        target=source.model_copy(deep=True)
        for o,speed in zip(target.objects,actions):
            o.motion_start=self.tick*DT
            o.motion=[Keyframe(time=0,velocity=(speed,0.,0.))]
        result=self.solver.step(target,self.tick*DT)
        assert source.model_dump_json()==before
        admit(result)
        # No next delivery until both fresh packets have passed validation.
        packets=observe(result,self.tick+1,actions)
        self.world=result
        self.tick+=1
        self.packets=packets
        return packets

def state(world):
    a,b=world.objects
    return tuple(q64(v) for v in (a.position[0],b.position[0],a.velocity[0],b.velocity[0]))

# Frozen independent hand trace on q64 scale, not fed to actors.
EXPECTED={
    "+": [((0,1),(0,20,0,64)),((2,1),(4,22,128,64)),((0,1),(4,24,0,64)),
          ((2,1),(8,26,128,64)),((0,1),(8,28,0,64)),((0,0),(8,28,0,0))],
    "-": [((0,1),(0,20,0,64)),((2,-1),(3,19,32,32)),((0,-1),(2,18,-32,-32)),
          ((0,-1),(1,17,-32,-32)),((0,-1),(0,16,-32,-32)),((0,0),(0,16,0,0))]
}

def emit(frame):
    print(json.dumps(frame,separators=(",",":"),sort_keys=True),flush=True)

def run():
    roots={r:make_world() for r in EXPECTED}
    for w in roots.values():
        admit(w,initial=True)
    assert roots["+"].model_dump_json()==roots["-"].model_dump_json()
    histories={}
    final={}
    for root,world in roots.items():
        loop=SharedLoop(world)
        actors=(Individual("follow",(8,)),Individual("waypoint",(2,10 if root=="+" else -2)))
        assert actors[0] is not actors[1]
        emit({"kind":"mount","root":root,"own_packets":[p.hex() for p in loop.packets],
              "evaluator_private_goals":[a.goals for a in actors]})
        traces=[[],[]]
        corrections=0
        for tick in range(6):
            before=loop.world.model_dump_json()
            cut=loop.packets # captured simultaneously before either proposes
            assert all(decode(p)[0]==tick for p in cut)
            proposals=[]
            for port,actor,packet,trace in zip(PORTS,actors,cut,traces):
                prior=actor.last
                action,clearance=actor.propose(packet)
                assert clearance=="UNKNOWN"
                trace.append((prior,packet,action))
                proposals.append(action)
                emit({"kind":"precommit","root":root,"port":port,"tick":tick,
                      "own_prior":prior.hex() if prior is not None else None,"own_packet":packet.hex(),
                      "action":action,"clearance":clearance,"evaluator_cursor":actor.cursor})
            # Both precommits recorded, same snapshot. Evaluator owns one solver call.
            assert loop.world.model_dump_json()==before
            actions=tuple(proposals)
            old=state(loop.world)
            fresh=loop.advance(actions)
            actual=state(loop.world)
            a,b=loop.world.objects
            raw=[float(v).hex() for v in (a.position[0],b.position[0],a.velocity[0],b.velocity[0])]
            # Known fixture acceleration permits both chosen speeds each tick.
            ideal=(old[0]+2*actions[0],old[1]+2*actions[1])
            corrections+=actual[:2]!=ideal
            emit({"kind":"actual_tick","root":root,"tick":tick+1,"actions":actions,
                  "fresh_own_packets":[p.hex() for p in fresh],"state_q64":actual,
                  "raw_x_v_hex":raw,"unconstrained_x_q64":ideal})
            assert (actions,actual)==EXPECTED[root][tick]
            for i,p in enumerate(fresh):
                t,s,r,x,v,prev=decode(p)
                assert t==tick+1 and prev==actions[i] and x==actual[i]-q64(ORIGINS[i]) and v==actual[2+i]
            assert decode(fresh[0])[1:3]==(HIT,actual[1]-actual[0]-8)
            assert decode(fresh[1])[1:3]==(NO_RETURN,65535)
        histories[root]=traces
        complete=[actor.finish(packet) for actor,packet in zip(actors,loop.packets)]
        emit({"kind":"terminal_delivery","root":root,"own_packets":[p.hex() for p in loop.packets],"goal_at_rest":complete})
        assert actors[1].cursor==1
        final[root]={"goal_at_rest":complete,"corrected_ticks":corrections,"final_q64":state(loop.world)}
    a,b=histories["+"],histories["-"]
    assert a[0][:2]==b[0][:2] # A same legal two-decision history AND choices
    assert a[1][1][:2]==b[1][1][:2] and a[1][1][2]==1 and b[1][1][2]==-1
    assert a[0][2][1]!=b[0][2][1] and a[0][3][2]==2 and b[0][3][2]==0
    assert final["+"]["goal_at_rest"]==[True,True] and final["-"]["goal_at_rest"]==[False,True]
    assert final["+"]["corrected_ticks"]==0 and final["-"]["corrected_ticks"]==4
    assert "torch" not in sys.modules
    emit({"kind":"summary","world_steps":12,"precommits":24,"fresh_receipts":24,"mount_packets":4,
          "identical_A_prefix_d2":True,"B_private_goal_only_branch":True,"final":final,"torch_imported":False})
