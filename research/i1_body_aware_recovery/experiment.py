"""Actual recovery task using an independent waypoint-driven peer."""
import json
import sys
import numpy as np
from encounter import DT,HALF,ZERO,q64
from planner import Individual,WaypointPeer,H,R,M,velocity
from genesis_lite.world.contracts import World,Definition,Part,Object,Environment,Keyframe
from genesis_lite.world.autonomy import AgentState
from genesis_lite.world.geometry import ReferenceGeometry
from genesis_lite.world.render import ReferenceRenderer
from genesis_lite.world.physics import ReferencePhysics

ROOTS={"stop":(2,-2,-2),"recede":(2,-2,2)}

def emit(row):
    print(json.dumps(row,sort_keys=True,separators=(",",":")),flush=True)
def make_world():
    return World(definitions={"box":Definition(parts=[Part(id="body",primitive="box",half=HALF)])},
        objects=[Object(id=n,kind="box",position=(x/64,0.,1.),mass=1,restitution=0,
                        drive_acceleration=64,agent=AgentState(mode="idle"))
                 for n,x in (("A",0),("B",22))],
        dt=DT,environment=Environment(gravity=ZERO,ground_enabled=False))
def state(w):
    return tuple((q64(o.position[0]),q64(o.velocity[0])) for o in w.objects)
def admit(w):
    assert w.version==2 and w.dt==DT and not w.environment.ground_enabled and w.environment.gravity==ZERO
    assert tuple(w.definitions)==("box",) and tuple(o.id for o in w.objects)==("A","B")
    d=w.definitions["box"]; assert len(d.parts)==1 and not d.joints and not d.emotion_motors
    p=d.parts[0]
    assert p.primitive=="box" and p.visible and p.collision and p.half==HALF
    assert p.offset==p.rotation==ZERO and p.mesh is None and p.sdf is None and p.joint is None
    s=state(w)
    assert 16<=s[1][0]-s[0][0]<=40
    for i,o in enumerate(w.objects):
        assert o.kind=="box" and o.dynamic and o.mass==1 and o.restitution==0
        assert o.rotation==o.angular_velocity==ZERO and o.scale==(1.,)*3
        assert o.position[1:]==(0.,1.) and o.velocity[1:]==(0.,0.) and not o.motion_loop and not o.motors
        assert o.drive_acceleration==64 and o.agent is not None and o.agent.mode=="idle"
        assert not o.part_materials and not o.morph_weights
        assert 0<=s[i][0]<=40 and abs(s[i][1])<=128
    return s
def observe(w,t,previous):
    before=w.model_dump_json()
    s=admit(w); out=[]; geo=ReferenceGeometry()
    for i,(origin_x,dir_x) in enumerate(((0,1),(22,-1))):
        origin=np.asarray(w.objects[i].position,float)
        surface,=geo.surfaces(w.objects[1-i],w.definitions["box"])
        assert np.isfinite(surface.center).all() and surface.primitive=="box"
        assert not (np.abs((origin-surface.center)@surface.rotation)<=surface.half+1e-5).all()
        d,_,_=ReferenceRenderer.hit(surface,origin,np.array([[float(dir_x),0.,0.]]))
        distance=float(d[0]); assert 1e-5<distance<=1
        r=q64(distance); assert r==s[1][0]-s[0][0]-8
        out.append((t,s[i][0]-origin_x,s[i][1],r,previous[i]))
    assert before==w.model_dump_json()
    return tuple(out)
def advance(w,t,actions):
    before=w.model_dump_json(); old=admit(w)
    a,b=actions; assert a in (H,R,M) and b in (-1,0,1)
    target=w.model_copy(deep=True)
    for obj,speed in zip(target.objects,actions):
        obj.motion_start=t*DT
        obj.motion=[Keyframe(time=0,velocity=(speed,0.,0.))]
    result=ReferencePhysics().step(target,t*DT)
    assert before==w.model_dump_json()
    try:
        actual=admit(result)
        av=old[0][1]//64
        newv=av+max(-2,min(2,a-av))
        assert actual==((old[0][0]+2*newv,64*newv),(old[1][0]+2*b,64*b))
    except AssertionError:
        emit({"kind":"invalid_actual","tick":t+1,"actions":actions,
              "raw":[[float(v).hex() for v in (*o.position,*o.velocity)] for o in result.objects]})
        raise
    return result

def run():
    results={}; histories={}; steps=0
    for root,goals in ROOTS.items():
        for diagnostic in (False,True):
            key=(root,"no-retreat" if diagnostic else "recovery")
            w=make_world(); a=Individual(diagnostic); b=WaypointPeer(goals)
            packet=observe(w,0,("INIT","INIT"))
            emit({"kind":"mount","key":key,"own_packets":packet,"state_q64":state(w),
                  "evaluator_peer_goals":goals})
            path=[22]; commands=[]; history=[]; travel=0
            for t in range(5):
                before=w.model_dump_json()
                ac,event,decision=a.propose(packet[0])
                bc=b.propose(packet[1])
                actions=(ac,bc); commands.append(ac)
                history.append((packet[0],ac,event,decision))
                emit({"kind":"precommit","key":key,"tick":t,"own_packets":packet,
                      "actions":actions,"A_feedback":event,"A_decision":decision})
                assert w.model_dump_json()==before
                old=state(w)
                w=advance(w,t,actions)
                actual=state(w); travel+=abs(actual[0][0]-old[0][0])
                path.append(actual[1][0]-actual[0][0])
                try:
                    fresh=observe(w,t+1,actions)
                except AssertionError:
                    emit({"kind":"invalid_projection","key":key,"tick":t+1,"state_q64":actual})
                    raise
                emit({"kind":"actual_tick","key":key,"tick":t+1,"actions":actions,
                      "fresh_own_packets":fresh,"state_q64":actual,
                      "raw_hex":[[float(o.position[0]).hex(),float(o.velocity[0]).hex()] for o in w.objects]})
                packet=fresh; steps+=1
            goal,event=a.finish(packet[0]); peer_at_waypoint=b.finish(packet[1])
            histories[key]=history
            results[key]=(tuple(commands),tuple(path),goal,travel)
            emit({"kind":"terminal","key":key,"own_packets":packet,"A_goal":goal,
                  "A_feedback":event,"evaluator_peer_waypoint":peer_at_waypoint,
                  "A_travel_q64":travel,"gaps":path})
    expected={
        ("stop","recovery"):((H,M,H,R,H),(22,24,18,16,20,20),True,8),
        ("recede","recovery"):((H,M,H,R,H),(22,24,18,16,22,24),False,8),
        ("stop","no-retreat"):((H,M,H,H,H),(22,24,18,16,16,16),False,4),
        ("recede","no-retreat"):((H,M,H,H,H),(22,24,18,16,18,20),True,4),
    }
    assert results==expected and steps==20
    for mode in ("recovery","no-retreat"):
        assert histories[("stop",mode)][:4]==histories[("recede",mode)][:4]
    assert "torch" not in sys.modules
    emit({"kind":"summary","trajectories":4,"actual_world_steps":steps,"actor_precommits":steps*2,
          "fresh_own_receipts":steps*2,"mounts":8,"actual_rays":48,"same_prefix":True,
          "results":[[k,v] for k,v in results.items()]})
