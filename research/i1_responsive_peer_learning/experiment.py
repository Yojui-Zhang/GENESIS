"""Actual two-actor solver and independent record/evidence evaluator."""
import json
import sys
import numpy as np
from fractions import Fraction as F
from encounter import DT,HALF,ZERO,q64
from learning import PredictiveIndividual,ResponsivePeer,H,M,packet_check
from genesis_lite.world.contracts import World,Definition,Part,Object,Environment,Keyframe
from genesis_lite.world.autonomy import AgentState
from genesis_lite.world.geometry import ReferenceGeometry
from genesis_lite.world.render import ReferenceRenderer
from genesis_lite.world.physics import ReferencePhysics

ROOTS={"U":(30,(-1,1),False),"V":(26,(1,-1),False),"Vshift":(26,(1,-1),True)}
MODES=("learned","reset","pooled")
def emit(row):
    print(json.dumps(row,sort_keys=True,separators=(",",":")),flush=True)
def world_for(g):
    return World(definitions={"box":Definition(parts=[Part(id="body",primitive="box",half=HALF)])},
        objects=[Object(id=n,kind="box",position=(x/64,0.,1.),mass=1,restitution=0,
                        drive_acceleration=64,agent=AgentState(mode="idle"))
                 for n,x in (("A",0),("B",g))],
        dt=DT,environment=Environment(gravity=ZERO,ground_enabled=False))
def state(world):
    return tuple((q64(o.position[0]),q64(o.velocity[0])) for o in world.objects)
def admit(world):
    assert world.version==2 and world.dt==DT and not world.environment.ground_enabled and world.environment.gravity==ZERO
    assert tuple(world.definitions)==("box",) and tuple(o.id for o in world.objects)==("A","B")
    d=world.definitions["box"]; assert len(d.parts)==1 and not d.joints and not d.emotion_motors
    p=d.parts[0]
    assert p.primitive=="box" and p.visible and p.collision and p.half==HALF
    assert p.offset==p.rotation==ZERO and p.mesh is None and p.sdf is None and p.joint is None
    s=state(world)
    assert 16<=s[1][0]-s[0][0]<=40
    for i,o in enumerate(world.objects):
        assert o.kind=="box" and o.dynamic and o.mass==1 and o.restitution==0
        assert o.rotation==o.angular_velocity==ZERO and o.scale==(1.,)*3
        assert o.position[1:]==(0.,1.) and o.velocity[1:]==(0.,0.) and not o.motion_loop and not o.motors
        assert o.drive_acceleration==64 and o.agent is not None and o.agent.mode=="idle"
        assert not o.part_materials and not o.morph_weights
        assert 0<=s[i][0]<=40 and abs(s[i][1])<=128
    return s
def observe(world,tick,previous,g0):
    before=world.model_dump_json()
    s=admit(world); out=[]
    geometry=ReferenceGeometry()
    for i,(origin_x,dir_x) in enumerate(((0,1),(g0,-1))):
        origin=np.asarray(world.objects[i].position,float)
        direction=np.array([[float(dir_x),0.,0.]])
        other=world.objects[1-i]
        surface,=geometry.surfaces(other,world.definitions[other.kind])
        assert np.isfinite(surface.center).all() and surface.primitive=="box"
        assert not (np.abs((origin-surface.center)@surface.rotation)<=surface.half+1e-5).all()
        raw,_,_=ReferenceRenderer.hit(surface,origin,direction)
        distance=float(raw[0])
        assert 1e-5<distance<=1
        r=q64(distance)
        assert r==s[1][0]-s[0][0]-8
        own=(tick,s[i][0]-origin_x,s[i][1],r,previous[i])
        packet_check(own,peer=i==1)
        out.append(own)
    assert world.model_dump_json()==before
    return tuple(out)
def advance(world,tick,actions):
    before=world.model_dump_json(); old=admit(world)
    a,b=actions
    assert a in (H,M) and b in (-1,0,1)
    target=world.model_copy(deep=True)
    for obj,speed in zip(target.objects,(2*a,b)):
        obj.motion_start=tick*DT
        obj.motion=[Keyframe(time=0,velocity=(speed,0.,0.))]
    result=ReferencePhysics().step(target,tick*DT)
    assert before==world.model_dump_json()
    try:
        actual=admit(result)
        assert actual==((old[0][0]+4*a,128*a),(old[1][0]+2*b,64*b))
    except AssertionError:
        emit({"kind":"invalid_actual_return","tick":tick+1,"actions":actions,
              "raw_pose_velocity":[[float(v).hex() for v in (*o.position,*o.velocity)] for o in result.objects]})
        raise
    return result

def recency_choice(n,g,context,memory):
    """Independent simple deterministic last-by-context comparator on actual trace."""
    assert context in memory
    vals={}
    for a in (H,M):
        if g-2-4*a<16: continue
        newgap=g+memory[context]-4*a
        value=F(int(20<=newgap<=22)) if n==1 else max(recency_choice(n-1,newgap,a,memory)[1].values())
        vals[a]=value-F(a,10)
    return max(vals,key=vals.get),vals

def run():
    histories={}; results={}; decisions=0; receipts=0
    for root,(g0,policy,switchable) in ROOTS.items():
        for mode in MODES:
            key=(root,mode)
            world=world_for(g0)
            a=PredictiveIndividual(mode); b=ResponsivePeer(policy,switchable)
            packet=observe(world,0,("INIT","INIT"),g0)
            emit({"kind":"mount","key":key,"own_packets":packet,"state_q64":state(world),
                  "evaluator_peer_policy":policy,"evaluator_peer_switchable":switchable})
            records=[]; chosen=[]; gaps=[g0]; memory={}; recency_matches=[]
            travel=[0,0]
            for tick in range(6):
                before=world.model_dump_json()
                ax,update,prediction=a.propose(packet[0])
                bx,b_event=b.propose(packet[1])
                if update is not None and update["lag_context"] is not None:
                    memory[update["lag_context"]]=update["actual_dx_B_inferred"]
                comparator=None
                if mode=="learned" and tick>=4:
                    ra,rv=recency_choice(6-tick,packet[0][3]+8,a.context,memory)
                    comparator={"action":ra,"values":{str(k):str(v) for k,v in rv.items()}}
                    recency_matches.append(ra==ax)
                actions=(ax,bx); chosen.append(actions)
                emit({"kind":"precommit","key":key,"tick":tick,"own_packets":packet,"actions":actions,
                      "A_update":update,"A_prediction":prediction,"B_private_event":b_event,
                      "evaluator_recency_comparator":comparator})
                records.append((packet[0],update,prediction,ax))
                assert before==world.model_dump_json()
                old=state(world)
                world=advance(world,tick,actions)
                actual=state(world)
                try:
                    fresh=observe(world,tick+1,actions,g0)
                except AssertionError:
                    emit({"kind":"invalid_projection","key":key,"tick":tick+1,"state_q64":actual,
                          "raw_pose_velocity":[[float(v).hex() for v in (*o.position,*o.velocity)] for o in world.objects]})
                    raise
                travel[0]+=abs(actual[0][0]-old[0][0]); travel[1]+=abs(actual[1][0]-old[1][0])
                gaps.append(actual[1][0]-actual[0][0])
                emit({"kind":"actual_tick","key":key,"tick":tick+1,"actions":actions,"state_q64":actual,
                      "fresh_own_packets":fresh,"raw_hex":[[float(o.position[0]).hex(),float(o.velocity[0]).hex()] for o in world.objects]})
                packet=fresh; decisions+=2; receipts+=2
            goal,update=a.finish(packet[0]); b_event=b.finish(packet[1])
            emit({"kind":"terminal","key":key,"own_packets":packet,"goal":goal,"gaps":gaps,
                  "A_update":update,"B_private_event":b_event,"travel_q64":travel,
                  "recency_matches":recency_matches})
            histories[key]=records
            results[key]=(tuple(x[0] for x in chosen[4:]),tuple(gaps),goal,tuple(travel))
            if mode=="learned":assert recency_matches==[True,True]
    expected={
        ("U","learned"):((H,H),(30,30,28,22,24,22,20),True),
        ("U","reset"):((H,H),(30,30,28,22,24,22,20),True),
        ("U","pooled"):((H,H),(30,30,28,22,24,22,20),True),
        ("V","learned"):((M,H),(26,26,28,26,24,22,20),True),
        ("V","reset"):((H,M),(26,26,28,26,24,26,24),False),
        ("V","pooled"):((M,M),(26,26,28,26,24,22,16),False),
        ("Vshift","learned"):((M,H),(26,26,28,26,24,18,16),False),
        ("Vshift","reset"):((H,H),(26,26,28,26,24,22,20),True),
        ("Vshift","pooled"):((M,H),(26,26,28,26,24,18,16),False)}
    for key,value in results.items(): assert value[:3]==expected[key]
    for mode in MODES:
        assert histories[("V",mode)][:5]==histories[("Vshift",mode)][:5]
    assert histories[("U","learned")][4][0]==histories[("V","learned")][4][0]
    for root in ROOTS:
        assert histories[(root,"learned")][:4]==histories[(root,"reset")][:4]
        assert histories[(root,"learned")][4][0]==histories[(root,"reset")][4][0]
    assert decisions==receipts==108 and "torch" not in sys.modules
    emit({"kind":"summary","trajectories":9,"world_steps":54,"actor_precommits":decisions,"fresh_receipts":receipts,
          "mounts":18,"selected_actual_rays":126,"same_V_shift_prefix":True,"same_current_U_V":True,
          "results":[[k,v] for k,v in results.items()]})
