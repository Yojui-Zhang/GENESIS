"""Offline, finite cargo manipulation task using own earlier physical rays."""
import json
import sys
import numpy as np
from encounter import DT, HALF, ZERO, q64
from genesis_lite.world.contracts import World, Definition, Part, Object, Environment, Keyframe
from genesis_lite.world.autonomy import AgentState
from genesis_lite.world.geometry import ReferenceGeometry
from genesis_lite.world.render import ReferenceRenderer
from genesis_lite.world.physics import ReferencePhysics

MISS=65535
INITIAL="INIT"
HOLD="H"
COMMANDS={HOLD:(0,0), "X-2":(-2,0), "Y+2":(0,2),
          "X+2":(2,0), "X-1":(-1,0), "Y-1":(0,-1)}

def emit(record):
    print(json.dumps(record,sort_keys=True,separators=(",",":")),flush=True)

def world_for(root,scan):
    assert root in ("X","Y")
    points=((32,-16) if scan else (0,0),(18,0),(0,18),(35,0) if root=="X" else (0,35))
    return World(definitions={"box":Definition(parts=[Part(id="body",primitive="box",half=HALF)])},
        objects=[Object(id=name,kind="box",position=(x/64,y/64,1.), mass=1,
                        restitution=0, dynamic=name!="W", drive_acceleration=64,
                        agent=AgentState(mode="idle") if name=="A" else None)
                 for name,(x,y) in zip(("A","X","Y","W"),points)],
        dt=DT,environment=Environment(gravity=ZERO,ground_enabled=False))

def state(world):
    return tuple(tuple(q64(v) for v in (*o.position[:2],*o.velocity[:2])) for o in world.objects)

def admit(world):
    assert world.version==2 and world.dt==DT and not world.environment.ground_enabled and world.environment.gravity==ZERO
    assert tuple(world.definitions)==("box",) and tuple(o.id for o in world.objects)==("A","X","Y","W")
    d=world.definitions["box"]
    assert len(d.parts)==1 and not d.joints and not d.emotion_motors
    p=d.parts[0]
    assert p.primitive=="box" and p.visible and p.collision and p.half==HALF
    assert p.offset==p.rotation==ZERO and p.mesh is None and p.sdf is None and p.joint is None
    s=state(world)
    for i,o in enumerate(world.objects):
        assert o.kind=="box" and o.dynamic==(i!=3) and o.mass==1 and o.restitution==0
        assert o.position[2]==1 and o.velocity[2]==0 and o.scale==(1.,)*3
        assert o.rotation==o.angular_velocity==ZERO and not o.motion_loop and not o.motors
        assert o.drive_acceleration==64 and not o.part_materials and not o.morph_weights
        assert (o.agent is not None and o.agent.mode=="idle") if i==0 else (o.agent is None and not o.motion)
        x,y,vx,vy=s[i]
        assert -16<=x<=35 and -16<=y<=35 and abs(vx)<=128 and abs(vy)<=128
        if i==3: assert (x,y) in ((35,0),(0,35)) and vx==vy==0
        for j in range(i):
            assert abs(x-s[j][0])>=16 or abs(y-s[j][1])>=16
    return s

def observation(world,tick,previous):
    before=world.model_dump_json()
    own=admit(world)[0]
    origin=np.asarray(world.objects[0].position,dtype=float)
    geometry=ReferenceGeometry()
    rays=[]
    # Existing actual geometry/intersection, two fixed directions, no mutable world or actor inputs.
    for direction in (np.array([[1.,0.,0.]]),np.array([[0.,1.,0.]])):
        nearest=np.inf
        for obj in world.objects[1:]:
            for surface in geometry.surfaces(obj,world.definitions[obj.kind]):
                assert surface.primitive=="box" and np.isfinite(surface.center).all()
                assert np.isfinite(surface.half).all() and (surface.half>0).all()
                assert not (np.abs((origin-surface.center)@surface.rotation)<=surface.half+1e-5).all()
                t,_,_=ReferenceRenderer.hit(surface,origin,direction)
                distance=float(t[0])
                assert not np.isnan(distance) and distance>1e-5
                nearest=min(nearest,distance)
        rays.append(q64(nearest) if nearest<=1 else MISS)
    assert world.model_dump_json()==before
    packet=(tick,*own,*rays,previous)
    check_packet(packet)
    return packet

def check_packet(p):
    assert type(p) is tuple and len(p)==8
    t,x,y,vx,vy,rx,ry,previous=p
    assert all(type(i) is int for i in p[:-1]) and 0<=t<=16
    assert -16<=x<=35 and -16<=y<=35 and abs(vx)<=128 and abs(vy)<=128
    assert all(0<r<=64 or r==MISS for r in (rx,ry))
    assert previous==INITIAL if t==0 else previous in COMMANDS

class Individual:
    """Only own received tuple, public phase/horizon/family and task goal."""
    def __init__(self,scan):
        self.scan=scan
        self.last=None
        self.previous=INITIAL
        self.evidence=None
        self.axis=None
        self.start_surface=None
        self.prediction="UNKNOWN"
    def consume(self,packet):
        check_packet(packet)
        assert packet[0]==(0 if self.last is None else self.last[0]+1)
        assert packet[-1]==self.previous
        self.last=packet
    def propose(self,packet):
        self.consume(packet)
        t,x,y,vx,vy,rx,ry,_=packet
        assert t<16
        if t==0 and self.scan:
            self.evidence=ry
        if t<14:
            action=( "X-2" if t<8 else HOLD if t==8 else "Y+2" if t<13 else HOLD) if self.scan else HOLD
        elif t==14:
            assert (x,y,vx,vy,rx,ry)==(0,0,0,0,10,10)
            if self.scan:
                self.axis="Y" if self.evidence==8 else "X" if self.evidence==MISS else None
                self.prediction="DISPLACEMENT_3_IN_ADMITTED_FAMILY" if self.axis else "UNKNOWN"
            else:
                self.axis="X" # forced fixed control, not an inference
            if self.axis is not None:
                self.start_surface=x+rx if self.axis=="X" else y+ry
            action=self.axis+"+2" if self.axis else HOLD
        else:
            action=self.axis+"-1" if self.axis else HOLD
        self.previous=action
        return action,self.prediction
    def finish(self,packet):
        self.consume(packet)
        assert packet[0]==16
        if self.axis is None:
            return None,False
        i=0 if self.axis=="X" else 1
        if packet[5+i]==MISS:
            return None,False  # no selected-axis receipt, no goal credit
        measured=packet[1+i]+packet[5+i]-self.start_surface
        return measured,measured>=3

def run():
    physics=ReferencePhysics()
    histories={}
    results={}
    for root in ("X","Y"):
        for scan in (True,False):
            key=(root,"scan" if scan else "fixed")
            world=world_for(root,scan)
            actor=Individual(scan)
            packet=observation(world,0,INITIAL)
            evidence=[]
            emit({"kind":"mount","root":key,"own":packet,"state_q64":state(world)})
            movement=0
            for t in range(16):
                before=world.model_dump_json()
                prior=actor.last
                action,prediction=actor.propose(packet)
                evidence.append(packet)
                emit({"kind":"precommit","root":key,"tick":t,"own":packet,"prior":prior,
                      "action":action,"prediction":prediction,
                      "retained_mount_y":actor.evidence,"chosen_axis":actor.axis})
                assert world.model_dump_json()==before
                target=world.model_copy(deep=True)
                dx,dy=COMMANDS[action]
                target.objects[0].motion_start=t*DT
                target.objects[0].motion=[Keyframe(time=0,velocity=(dx,dy,0))]
                old=state(world)
                result=physics.step(target,t*DT)
                assert world.model_dump_json()==before
                actual=admit(result)
                fresh=observation(result,t+1,action)
                movement+=abs(actual[0][0]-old[0][0])+abs(actual[0][1]-old[0][1])
                emit({"kind":"actual_tick","root":key,"tick":t+1,"action":action,"fresh":fresh,
                      "state_q64":actual,"raw_hex":[[float(v).hex() for v in (*o.position[:2],*o.velocity[:2])] for o in result.objects]})
                # Evaluator-only hand table, never consumed by actor.
                n=t+1
                backing=(35,0,0,0) if root=="X" else (0,35,0,0)
                cargo=[(18,0,0,0),(0,18,0,0)]
                if n<=14:
                    if not scan:
                        own=(0,0,0,0)
                    elif n<=8:
                        own=(32-4*n,-16,-128,0)
                    elif n==9:
                        own=(0,-16,0,0)
                    elif n<=13:
                        own=(0,-16+4*(n-9),0,128)
                    else:
                        own=(0,0,0,0)
                else:
                    assert actor.axis in ("X","Y")
                    j=0 if actor.axis=="X" else 1
                    av=(3,64) if n==15 else (1,-64)
                    cv=(19,64) if n==15 else (19,0) if actor.axis==root else (21,64)
                    own=(av[0],0,av[1],0) if j==0 else (0,av[0],0,av[1])
                    cargo[j]=(cv[0],0,cv[1],0) if j==0 else (0,cv[0],0,cv[1])
                assert actual==(own,*cargo,backing)
                world=result
                packet=fresh
            measured,success=actor.finish(packet)
            histories[key]=evidence
            actual=state(world)
            delta=None
            if actor.axis is not None:
                i=1 if actor.axis=="X" else 2
                a=0 if actor.axis=="X" else 1
                delta=actual[i][a]-18
            results[key]=(actor.axis,measured,success,movement)
            emit({"kind":"terminal","root":key,"own":packet,"selected_axis":actor.axis,
                  "observed_displacement":measured,"actual_selected_displacement":delta,
                  "goal":success,"paid_steps":16,"own_manhattan_travel_q64":movement})
            assert actor.axis is not None and measured==delta
            assert actual[3]==((35,0,0,0) if root=="X" else (0,35,0,0))
            assert actual[0][a]==1 and actual[0][1-a]==0
            expected=3 if actor.axis!=root else 1
            assert delta==expected and success==(expected==3)
    assert histories[("X","scan")][14]==histories[("Y","scan")][14]==histories[("X","fixed")][14]
    assert histories[("X","fixed")][:15]==histories[("Y","fixed")][:15]
    assert results[("X","scan")][:3]==("Y",3,True) and results[("Y","scan")][:3]==("X",3,True)
    assert results[("X","fixed")][:3]==("X",1,False) and results[("Y","fixed")][:3]==("X",3,True)
    assert "torch" not in sys.modules
    emit({"kind":"summary","actual_steps":64,"precommits":64,"fresh":64,"mounts":4,
          "terminal_deliveries":4,"same_current":True,"same_fixed_prefix":True,
          "results":[[k,v] for k,v in results.items()]})
