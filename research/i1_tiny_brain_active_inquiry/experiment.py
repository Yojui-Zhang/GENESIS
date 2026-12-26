"""Independent evaluator, real two-tick shared virtual interactions."""
import json
import sys
import numpy as np
from encounter import DT, HALF, ZERO, q64
from brain import Brain,Peer,MISS
from genesis_lite.world.contracts import World,Definition,Part,Object,Environment,Keyframe
from genesis_lite.world.autonomy import AgentState
from genesis_lite.world.geometry import ReferenceGeometry
from genesis_lite.world.render import ReferenceRenderer
from genesis_lite.world.physics import ReferencePhysics

ROOTS={"R1":(22,32,1,-1,-1,1),"R2":(32,22,-1,1,1,1),
       "N1":(22,22,-1,-1,-1,1),"N2":(22,22,-1,1,1,-1)}
MODES=("model","fixedX","fixedY","noquery")
A_COMMANDS={"H":(0,0),"X+2":(2,0),"Y+2":(0,2)}

def emit(record):
    print(json.dumps(record,sort_keys=True,separators=(",",":")),flush=True)

def make_world(gx,gy):
    return World(definitions={"box":Definition(parts=[Part(id="body",primitive="box",half=HALF)])},
        objects=[Object(id=name,kind="box",position=(x/64,y/64,1.), mass=1,
                        restitution=0,drive_acceleration=64,agent=AgentState(mode="idle"))
                 for name,(x,y) in zip(("A","B","C"),((0,0),(gx,0),(0,gy)))],
        dt=DT,environment=Environment(gravity=ZERO,ground_enabled=False))

def state(world):
    return tuple(tuple(q64(v) for v in (*o.position[:2],*o.velocity[:2])) for o in world.objects)

def admit(world):
    assert world.version==2 and world.dt==DT and not world.environment.ground_enabled and world.environment.gravity==ZERO
    assert tuple(world.definitions)==("box",) and tuple(o.id for o in world.objects)==("A","B","C")
    d=world.definitions["box"]
    assert len(d.parts)==1 and not d.joints and not d.emotion_motors
    p=d.parts[0]
    assert p.primitive=="box" and p.visible and p.collision and p.half==HALF
    assert p.offset==p.rotation==ZERO and p.mesh is None and p.sdf is None and p.joint is None
    s=state(world)
    for i,o in enumerate(world.objects):
        assert o.kind=="box" and o.dynamic and o.mass==1 and o.restitution==0
        assert o.rotation==o.angular_velocity==ZERO and o.scale==(1.,)*3
        assert o.position[2]==1 and o.velocity[2]==0 and not o.motion_loop and not o.motors
        assert o.drive_acceleration==64 and o.agent is not None and o.agent.mode=="idle"
        assert not o.part_materials and not o.morph_weights
        x,y,vx,vy=s[i]
        assert 0<=x<=36 and 0<=y<=36 and abs(vx)<=128 and abs(vy)<=128
        for j in range(i):
            assert abs(x-s[j][0])>=16 or abs(y-s[j][1])>=16
    assert s[1][1]==s[1][3]==s[2][0]==s[2][2]==0
    return s

def ray(world,axis):
    assert axis in ("X","Y")
    before=world.model_dump_json()
    admit(world)
    origin=np.asarray(world.objects[0].position,float)
    direction=np.array([[1.,0.,0.]]) if axis=="X" else np.array([[0.,1.,0.]])
    nearest=np.inf
    geometry=ReferenceGeometry()
    for obj in world.objects[1:]:
        for surface in geometry.surfaces(obj,world.definitions[obj.kind]):
            assert surface.primitive=="box" and np.isfinite(surface.center).all()
            assert not (np.abs((origin-surface.center)@surface.rotation)<=surface.half+1e-5).all()
            d,_,_=ReferenceRenderer.hit(surface,origin,direction)
            value=float(d[0])
            assert not np.isnan(value) and value>1e-5
            nearest=min(nearest,value)
    assert before==world.model_dump_json()
    return (axis,q64(nearest) if nearest<=1 else MISS)

def poses(world,tick,previous,gx,gy):
    a,b,c=admit(world)
    return ((tick,*a,previous[0]),(tick,b[0]-gx,b[2],previous[1]),
            (tick,c[1]-gy,c[3],previous[2]))

def step(world,tick,actions):
    # One shared solver call only after all proposals. A cannot edit world.
    old=world.model_dump_json()
    ac,b,c=actions
    assert ac in A_COMMANDS and b in (-1,0,1) and c in (-1,0,1)
    target=world.model_copy(deep=True)
    speeds=(A_COMMANDS[ac],(b,0),(0,c))
    for obj,(x,y) in zip(target.objects,speeds):
        obj.motion_start=tick*DT
        obj.motion=[Keyframe(time=0,velocity=(x,y,0))]
    result=ReferencePhysics().step(target,tick*DT)
    assert world.model_dump_json()==old
    admit(result)
    return result

def physical_check(actual,gx,gy,first,actions,tick):
    ac,b,c=actions
    ax,ay=A_COMMANDS[ac]
    x=2*ax; y=2*ay
    bx=gx+2*b+(2*first[0] if tick==2 else 0)
    cy=gy+2*c+(2*first[1] if tick==2 else 0)
    avx,avy=64*ax,64*ay
    bv,cv=64*b,64*c
    if bx-x<16:
        correction=(16-(bx-x))//2
        x-=correction; bx+=correction
        avx=bv=(avx+bv)//2
    if cy-y<16:
        correction=(16-(cy-y))//2
        y-=correction; cy+=correction
        avy=cv=(avy+cv)//2
    assert actual==((x,y,avx,avy),(bx,0,bv,0),(0,cy,0,cv))

def actual_record(key,tick,actions,world,p):
    emit({"kind":"actual_tick","key":key,"tick":tick,"actions":actions,"state_q64":state(world),
          "own_pose_packets":p,"raw_hex":[[float(v).hex() for v in (*o.position[:2],*o.velocity[:2])] for o in world.objects]})

def run():
    results={}
    histories={}
    count=0; paid=0
    for root,(gx,gy,b1,b2,c1,c2) in ROOTS.items():
        for mode in MODES+(("forcedX",) if root.startswith("N") else ()):
            key=(root,mode)
            world=make_world(gx,gy)
            actors=(Brain(mode),Peer((2*b1,2*(b1+b2))),Peer((2*c1,2*(c1+c2))))
            p0=poses(world,0,("INIT","INIT","INIT"),gx,gy)
            mount=tuple(ray(world,a)[1] for a in ("X","Y"))
            emit({"kind":"mount","key":key,"A_pose":p0[0],"A_rays":mount,
                  "peer_own_poses":p0[1:],"evaluator_peer_plans":[a.goals for a in actors[1:]],
                  "state_q64":state(world)})
            first=(actors[0].mount(p0[0],mount),actors[1].choose(p0[1]),actors[2].choose(p0[2]))
            emit({"kind":"precommit","key":key,"tick":0,"own_poses":p0,"actions":first})
            assert first==("H",b1,c1)
            world=step(world,0,first)
            p1=poses(world,1,first,gx,gy)
            actual_record(key,1,first,world,p1)
            physical_check(state(world),gx,gy,(b1,c1),first,1)
            request,plan=actors[0].plan_query(p1[0])
            emit({"kind":"query_precommit","key":key,"A_pose":p1[0],"plan":plan})
            middle=ray(world,request) if request is not None else None
            paid+=int(middle is not None)
            emit({"kind":"query_receipt","key":key,"receipt":middle})
            command,decision=actors[0].decide(middle)
            second=(command,actors[1].choose(p1[1]),actors[2].choose(p1[2]))
            emit({"kind":"precommit","key":key,"tick":1,"own_poses":p1,"actions":second,"A_decision":decision})
            assert second[1:]==(b2,c2)
            histories[key]=(p0[0],mount,p1[0],plan,middle,decision)
            world=step(world,1,second)
            p2=poses(world,2,second,gx,gy)
            actual_record(key,2,second,world,p2)
            physical_check(state(world),gx,gy,(b1,c1),second,2)
            terminal=ray(world,actors[0].axis)
            final=actors[0].finish(p2[0],terminal)
            peers=[a.finish(p) for a,p in zip(actors[1:],p2[1:])]
            axis=actors[0].axis
            intended=4 if command!="H" else 0
            intended_goal=18<=terminal[1]+8<=22 and final["advance"]==intended
            assert final["goal"]==intended_goal and final["terminal_support"]
            results[key]=(request,command,decision["forecast"],final["goal"],final["gap"],final["advance"])
            emit({"kind":"terminal","key":key,"A_pose":p2[0],"A_ray":terminal,"A_result":final,
                  "peer_own_poses":p2[1:],"peer_position_goals":peers})
            count+=1
    assert histories[("N1","model")]==histories[("N2","model")]
    assert histories[("N1","forcedX")]==histories[("N2","forcedX")]
    assert results[("N1","forcedX")][2:]==("UNKNOWN",False,16,3)
    assert results[("N2","forcedX")][2:]==("UNKNOWN",True,18,4)
    assert results[("R1","model")][0:2]==("X","X+2") and results[("R2","model")][0:2]==("Y","Y+2")
    for root in ("N1","N2"):
        assert results[(root,"model")][0:3]==("X","H","CERTIFIED")
    assert count==18 and paid==14
    totals={mode:sum(v[3] for k,v in results.items() if k[1]==mode) for mode in MODES+("forcedX",)}
    assert totals=={"model":4,"fixedX":3,"fixedY":4,"noquery":3,"forcedX":1}
    assert "torch" not in sys.modules
    emit({"kind":"summary","trajectories":count,"world_steps":2*count,"actor_precommits":6*count,
          "query_decisions":count,"paid_middle_rays":paid,"mount_rays":2*count,"terminal_rays":count,
          "goal_successes":totals,"matched_negative_history":True,"results":[[k,v] for k,v in results.items()]})
