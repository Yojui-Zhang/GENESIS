"""Conserved budget, addressed sensor and actual independent-world motion."""
import json
import sys
from encounter import DT,HALF,ZERO,q64
from brain import Individual
from ledger import Ledger
from genesis_lite.world.contracts import World,Definition,Part,Object,Environment,Keyframe
from genesis_lite.world.autonomy import AgentState
from genesis_lite.world.physics import ReferencePhysics

ROOTS=((5,"X","candidate"),(5,"Y","candidate"),(6,"X","candidate"),(6,"Y","candidate"),
       (6,"X","noquery"),(6,"Y","noquery"),(5,"X","forced_paid"))
CMDS={"H":(0,0),"MX":(2,0),"MY":(0,2),"C":(0,0)}
def emit(row):
    print(json.dumps(row,sort_keys=True,separators=(",",":")),flush=True)
def world_for():
    return World(definitions={"box":Definition(parts=[Part(id="body",primitive="box",half=HALF)])},
        objects=[Object(id="A",kind="box",position=(0.,0.,1.),mass=1,restitution=0,
                        drive_acceleration=64,agent=AgentState(mode="idle"))],
        dt=DT,environment=Environment(gravity=ZERO,ground_enabled=False))
def state(w):
    assert w.version==2 and w.dt==DT and not w.environment.ground_enabled and w.environment.gravity==ZERO
    assert tuple(w.definitions)==("box",) and tuple(o.id for o in w.objects)==("A",)
    d=w.definitions["box"];assert len(d.parts)==1 and not d.joints and not d.emotion_motors
    p=d.parts[0]
    assert p.primitive=="box" and p.visible and p.collision and p.half==HALF
    assert p.offset==p.rotation==ZERO and p.mesh is None and p.sdf is None and p.joint is None
    a=w.objects[0]
    assert a.dynamic and a.mass==1 and a.restitution==0 and a.kind=="box"
    assert a.rotation==a.angular_velocity==ZERO and a.position[2]==1 and a.velocity[2]==0 and a.scale==(1.,)*3
    assert a.agent is not None and a.agent.mode=="idle" and a.drive_acceleration==64
    assert not a.motion_loop and not a.motors and not a.part_materials and not a.morph_weights
    x,y,vx,vy=tuple(q64(z) for z in (*a.position[:2],*a.velocity[:2]))
    assert (x,y) in ((0,0),(4,0),(0,4)) and (vx,vy) in ((0,0),(128,0),(0,128))
    return x,y,vx//64,vy//64
def own_receipt(w,ledger,t,previous):
    x,y,vx,vy=state(w)
    site="X" if x==4 else "Y" if y==4 else None
    # No free remote stock reading, only actual local location.
    local=ledger.stock[site] if site is not None else None
    return (t,x,y,vx,vy,previous,ledger.reserve,ledger.alive,site,local)
def advance(w,ledger,t,command,key):
    old=state(w); before=w.model_dump_json(); old_ledger=ledger.snapshot()
    target=w.model_copy(deep=True)
    if ledger.alive:
        assert command in CMDS
        speed=CMDS[command]
        # Only reachable axis action transitions in this admitted one-trip task.
        assert sum((s-v)**2 for s,v in zip(speed,old[2:]))<=4
        predicted=(old[0]+2*speed[0],old[1]+2*speed[1],*speed)
        assert ledger.reserve>=1+int(speed!=(0,0))
        target.objects[0].motion_start=(t-1)*DT
        target.objects[0].motion=[Keyframe(time=0,velocity=(*speed,0))]
    else:
        assert command is None and old[2:]==(0,0)
        target.objects[0].motion=[]
        predicted=old
    result=ReferencePhysics().step(target,(t-1)*DT)
    try:
        actual=state(result)
        assert actual==predicted
        candidate,events=ledger.tick(t,command,old,actual)
        assert before==w.model_dump_json() and ledger.snapshot()==old_ledger
    except AssertionError:
        emit({"kind":"invalid_candidate","key":key,"tick":t,
              "raw":[[float(v).hex() for v in (*o.position,*o.velocity)] for o in result.objects],
              "prior_ledger":old_ledger})
        raise
    return result,candidate,events
def run():
    totals={}; prefixes={}; decisions=0; fresh=0; steps=0; paid=0
    for initial,full,mode in ROOTS:
        key=(initial,full,mode)
        w=world_for(); ledger=Ledger(initial,full); brain=Individual(mode)
        mount=own_receipt(w,ledger,0,"INIT")
        emit({"kind":"mount","key":key,"A_own":mount,"evaluator_ledger":ledger.snapshot()})
        request,plan=brain.mount_query(mount)
        emit({"kind":"query_precommit","key":key,"own_mount":mount,"requested_axis":request,"plan":plan})
        if request is None:
            response=None; qevents=[]
        else:
            before=w.model_dump_json()
            prior=ledger.snapshot()
            candidate,qevents,response=ledger.query(request,state(w)==(0,0,0,0))
            assert w.model_dump_json()==before and ledger.snapshot()==prior
            ledger=candidate;paid+=1
        emit({"kind":"query_commit","key":key,"receipt":response,"events":qevents,"ledger":ledger.snapshot()})
        brain.query_receipt(response)
        commands=[]; records=[]; movement=0; requests=0; grants=0; lived=0; packet=None
        for t in range(1,7):
            was_alive=ledger.alive
            if was_alive:
                command,decision=brain.propose(packet)
                emit({"kind":"precommit","key":key,"tick":t,"own_pose_packet":brain.last,
                      "command":command,"decision":decision})
                if t==1:prefixes[key]=(mount,request,response,command,decision)
                decisions+=1;requests+=int(command=="C")
            else:
                assert brain.phase=="retired" and packet is None
                command=None
                emit({"kind":"world_tick_without_live_actor","key":key,"tick":t})
            old=state(w);commands.append(command)
            w,ledger,events=advance(w,ledger,t,command,key)
            actual=state(w);movement+=abs(actual[0]-old[0])+abs(actual[1]-old[1])
            grants+=sum(e["kind"]=="collection_granted" for e in events)
            lived+=int(ledger.alive);steps+=1
            out=own_receipt(w,ledger,t,command) if was_alive else None
            emit({"kind":"committed_tick","key":key,"tick":t,"actual_pose":actual,"events":events,
                  "raw":[[float(v).hex() for v in (*o.position,*o.velocity)] for o in w.objects],
                  "evaluator_ledger":ledger.snapshot(),"A_fresh":out})
            if was_alive:
                fresh+=1
                if not ledger.alive or t==6:
                    goal=brain.finish(out);packet=None
                    emit({"kind":"terminal","key":key,"tick":t,"A_own":out,"survived":goal})
                else:packet=out
            records.append(ledger.reserve)
        assert brain.phase=="retired"
        totals[key]=(request is not None,ledger.alive,lived,movement,requests,grants,ledger.reserve,ledger.spent,
                     tuple(ledger.stock[a] for a in ("X","Y")),ledger.corpse,ledger.death_tick)
        emit({"kind":"world_close","key":key,"commands":commands,"reserve_path":records,"result":totals[key],"ledger":ledger.snapshot()})
    expected={
       (5,"X","candidate"):(False,True,6,4,3,3,1,9,(1,0),0,None),
       (5,"Y","candidate"):(False,False,3,4,0,0,0,7,(0,4),2,4),
       (6,"X","candidate"):(True,True,6,4,3,3,1,9,(1,0),0,None),
       (6,"Y","candidate"):(True,True,6,4,3,3,1,9,(0,1),0,None),
       (6,"X","noquery"):(False,True,6,4,2,2,1,8,(2,0),0,None),
       (6,"Y","noquery"):(False,False,4,4,0,0,0,7,(0,4),2,5),
       (5,"X","forced_paid"):(True,False,2,4,1,0,0,7,(4,0),2,3)}
    assert totals==expected
    assert prefixes[(5,"X","candidate")]==prefixes[(5,"Y","candidate")]
    assert prefixes[(6,"X","noquery")]==prefixes[(6,"Y","noquery")]
    assert steps==42 and decisions==fresh==36 and paid==3 and "torch" not in sys.modules
    emit({"kind":"summary","trajectories":7,"world_steps":steps,"decisions":decisions,"fresh":fresh,
          "mounts":7,"paid_queries":paid,"skips":7-paid,"same_unqueried_prefixes":True,
          "results":[[k,v] for k,v in totals.items()]})
