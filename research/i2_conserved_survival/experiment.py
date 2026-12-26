"""Single composite research evaluator for actual motion and fixed abstract resource stock."""
import json
import sys
from encounter import DT,HALF,ZERO,q64
from brain import Individual
from ledger import Ledger
from genesis_lite.world.contracts import World,Definition,Part,Object,Environment,Keyframe
from genesis_lite.world.autonomy import AgentState
from genesis_lite.world.physics import ReferencePhysics

ROOTS=(("low-normal",6,2,False),("high-normal",8,2,False),
       ("low-delayed",6,3,False),("forced-delayed",6,3,True))
def emit(record):
    print(json.dumps(record,sort_keys=True,separators=(",",":")),flush=True)
def world_for():
    return World(definitions={"box":Definition(parts=[Part(id="body",primitive="box",half=HALF)])},
        objects=[Object(id="A",kind="box",position=(0.,0.,1.),mass=1,restitution=0,
                        drive_acceleration=64,agent=AgentState(mode="idle")),
                 Object(id="B",kind="box",position=(0.,32/64,1.),mass=1,restitution=0,dynamic=False)],
        dt=DT,environment=Environment(gravity=ZERO,ground_enabled=False))
def state(w):
    assert w.version==2 and w.dt==DT and not w.environment.ground_enabled and w.environment.gravity==ZERO
    assert tuple(w.definitions)==("box",) and tuple(o.id for o in w.objects)==("A","B")
    d=w.definitions["box"]; assert len(d.parts)==1 and not d.joints and not d.emotion_motors
    p=d.parts[0]
    assert p.primitive=="box" and p.visible and p.collision and p.half==HALF
    assert p.offset==p.rotation==ZERO and p.mesh is None and p.sdf is None and p.joint is None
    a,b=w.objects
    assert a.dynamic and not b.dynamic and a.agent is not None and a.agent.mode=="idle" and b.agent is None
    for o in (a,b):
        assert o.kind=="box" and o.mass==1 and o.restitution==0 and o.scale==(1.,)*3
        assert o.rotation==o.angular_velocity==ZERO and o.position[2]==1 and o.velocity[2]==0
        assert not o.motion_loop and not o.motors and not o.part_materials and not o.morph_weights
    assert b.position==(0.,.5,1.) and b.velocity==ZERO and not b.motion
    assert a.position[1:]==(0.,1.) and a.velocity[1:]==(0.,0.) and a.drive_acceleration==64
    x=q64(a.position[0]); v=q64(a.velocity[0])
    assert x in (0,4) and v in (0,128)
    return x,v//64
def actor_receipt(w,ledger,t,previous):
    x,v=state(w)
    stock,pending=ledger.sensor(t)
    return (t,x,v,previous,ledger.reserve["A"],ledger.alive["A"],stock,pending,ledger.delay)
def advance(w,ledger,t,action,key):
    old=state(w)
    before=w.model_dump_json()
    old_ledger=ledger.snapshot()
    target=w.model_copy(deep=True)
    if ledger.alive["A"]:
        assert action in ("H","M","C")
        command=2 if action=="M" else 0
        speed=old[1]+max(-2,min(2,command-old[1]))
        assert ledger.reserve["A"]>=1+int(speed!=0)
        target.objects[0].motion_start=(t-1)*DT
        target.objects[0].motion=[Keyframe(time=0,velocity=(command,0.,0.))]
    else:
        assert action is None and old[1]==0
        command=0; speed=0
        # No post-expiry actuator/intent. Corpse marker remains physical, inert.
        target.objects[0].motion=[]
    result=ReferencePhysics().step(target,(t-1)*DT)
    assert before==w.model_dump_json()
    try:
        actual=state(result)
        assert actual==(old[0]+2*speed,speed)
        new_ledger,events=ledger.candidate(t,action,old,actual)
        assert ledger.snapshot()==old_ledger
    except AssertionError:
        emit({"kind":"invalid_candidate","key":key,"tick":t,
              "physical_candidate":[[float(z).hex() for z in (*o.position,*o.velocity)] for o in result.objects],
              "prior_ledger":old_ledger})
        raise
    # Both validated, return composite candidate for replacement once.
    return result,new_ledger,events

def run():
    totals={}; paths={}; decisions=0; receipts=0; steps=0
    records={}
    for key,initial,delay,forced in ROOTS:
        w=world_for(); ledger=Ledger(initial,delay); brain=Individual(forced)
        packet=actor_receipt(w,ledger,0,"INIT")
        emit({"kind":"mount","key":key,"A_own":packet,"world_pose":state(w),"evaluator_ledger":ledger.snapshot()})
        travel=0; requests=0; grants=0; lived=0; res=[]; stock=[]; spent=[]; deaths=[]; history=[]
        for tick in range(1,7):
            was_alive=ledger.alive["A"]
            if was_alive:
                assert packet is not None
                action,decision=brain.choose(packet)
                emit({"kind":"precommit","key":key,"tick":tick,"own_packet":packet,"action":action,"decision":decision})
                history.append((packet,action,decision)); decisions+=1
                requests+=int(action=="C")
            else:
                assert brain.retired and packet is None
                action=None
                emit({"kind":"world_tick_without_live_actor","key":key,"tick":tick})
            old=state(w)
            w,ledger,events=advance(w,ledger,tick,action,key)
            actual=state(w); travel+=abs(actual[0]-old[0])
            grants+=sum(e["kind"]=="collection_granted" for e in events)
            for e in events:
                if e["kind"]=="expiry":deaths.append((e["entity"],tick))
            lived+=int(ledger.alive["A"])
            res.append(ledger.reserve["A"]); stock.append(ledger.available); spent.append(ledger.spent)
            fresh=actor_receipt(w,ledger,tick,action) if was_alive else None
            emit({"kind":"committed_tick","key":key,"tick":tick,"actual_pose":actual,
                  "physical_raw_hex":[[float(z).hex() for z in (*o.position,*o.velocity)] for o in w.objects],
                  "events":events,"committed_ledger":ledger.snapshot(),"fresh_A":fresh})
            if was_alive:
                receipts+=1
                if not ledger.alive["A"] or tick==6:
                    survival=brain.finish(fresh)
                    emit({"kind":"A_terminal","key":key,"tick":tick,"own":fresh,
                          "goal_survived_horizon":survival,"expired":not ledger.alive["A"]})
                    packet=None
                else:
                    packet=fresh
            steps+=1
        assert brain.retired and packet is None
        totals[key]=(ledger.alive["A"],lived,travel,requests,grants,tuple(deaths))
        paths[key]=(tuple(res),tuple(stock),tuple(spent))
        records[key]=history
        emit({"kind":"world_close","key":key,"ledger":ledger.snapshot(),"A_result":totals[key],
              "reserve_path":res,"stock_path":stock,"spent_path":spent})
    expected={
      "low-normal":(True,6,4,2,2,(("B",1),)),
      "high-normal":(True,6,0,0,0,(("B",1),)),
      "low-delayed":(False,5,0,0,0,(("B",1),("A",6))),
      "forced-delayed":(False,4,4,2,0,(("B",1),("A",5)))}
    assert totals==expected
    assert paths=={
      "low-normal":((5,3,2,2,2,1),(0,0,1,1,0,0),(4,6,7,8,9,10)),
      "high-normal":((7,6,5,4,3,2),(0,0,1,2,2,2),(2,3,4,5,6,7)),
      "low-delayed":((5,4,3,2,1,0),(0,0,0,1,2,2),(4,5,6,7,8,9)),
      "forced-delayed":((5,3,2,1,0,0),(0,0,0,1,2,2),(4,6,7,8,9,9))}
    low=records["low-normal"][1][0]; high=records["high-normal"][1][0]
    assert low[:4]==high[:4] and low[5:]==high[5:] and low[4]!=high[4]
    assert records["low-normal"][1][1]=="M" and records["high-normal"][1][1]=="H"
    assert steps==24 and decisions==receipts==23 and "torch" not in sys.modules
    emit({"kind":"summary","world_steps":steps,"A_decisions":decisions,"fresh_A_receipts":receipts,
          "mounts":4,"same_environment_different_reserve":True,"results":totals})
