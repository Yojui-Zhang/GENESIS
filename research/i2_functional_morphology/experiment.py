"""Actual reference solver and projected tip source/return geometry, not formal authority."""
import json
import sys
from collections import Counter

import numpy as np
from encounter import DT, ZERO, q64
from genesis_lite.world.autonomy import AgentState
from genesis_lite.world.contracts import Definition, Environment, Keyframe, Object, Part, World
from genesis_lite.world.geometry import ReferenceGeometry
from genesis_lite.world.physics import ReferencePhysics
from ledger import Ledger
from policy import Own, calibrate, choose, comparator


ROLES = ("core", "shaft", "collector_tip")
STATION = np.array((9/64, 0., 1.))
PANEL = (
    ("long-stock2", 8, 2, False),
    ("long-stock1", 8, 1, False),
    ("short-stock2", 4, 2, False),
    ("short-stock1", 4, 1, False),
    ("short-stock2-forced", 4, 2, True),
)


def emit(**r):
    print(json.dumps(r, sort_keys=True, separators=(",", ":")), flush=True)


def qvec(v):
    return tuple(map(q64, v))


def world_for(length):
    def part(role, x, half):
        return Part(id=role, primitive="box", offset=(x/64, 0., 0.), half=tuple(z/64 for z in half))
    definition = Definition(parts=[
        part("core", 0, (4,4,4)),
        part("shaft", (length+2)/2, ((length-2)/2,1,1)),
        part("collector_tip", length, (2,2,2)),
    ])
    return World(definitions={"body": definition},
                 objects=[Object(id="A", kind="body", position=(0.,0.,1.), mass=1,
                                 restitution=0, drive_acceleration=64, agent=AgentState(mode="idle"))],
                 environment=Environment(gravity=ZERO, ground_enabled=False), dt=DT)


def physical(w, count, length):
    """Actual ordered geometry projection, role tagging and overlap admission."""
    assert w.version==2 and w.dt==DT and not w.environment.ground_enabled and w.environment.gravity==ZERO
    assert tuple(w.definitions)==("body",) and len(w.objects)==1
    o, = w.objects
    assert o.id=="A" and o.kind=="body" and o.dynamic and o.mass==1 and o.restitution==0
    assert o.rotation==o.angular_velocity==ZERO and o.scale==(1.,)*3
    assert o.position[1:]==(0.,1.) and o.velocity[1:]==(0.,0.)
    assert o.agent is not None and o.agent.mode=="idle" and o.drive_acceleration==64
    assert not o.motion_loop and not o.motors and not o.part_materials and not o.morph_weights
    d=w.definitions[o.kind]
    assert not d.joints and not d.emotion_motors and tuple(p.id for p in d.parts)==ROLES
    surfaces=ReferenceGeometry().surfaces(o,d)
    count["geometry_projections"] += 1
    assert len(surfaces)==len(ROLES)
    tagged={}
    # Preregistered family admission only; the collection gate uses actual tip inclusion.
    expected={"core":(0,(4,4,4)),"shaft":((length+2)//2,((length-2)//2,1,1)),
              "collector_tip":(length,(2,2,2))}
    for role, p, s in zip(ROLES,d.parts,surfaces,strict=True):
        assert p.id==role and p.primitive=="box" and p.visible and p.collision
        assert p.rotation==ZERO and p.joint is None and p.mesh is None and p.sdf is None
        assert s.primitive=="box" and s.visible and s.collision and np.all(s.half>0)
        assert np.array_equal(s.rotation, np.eye(3))
        offset,half=expected[role]
        assert qvec(p.offset)==(offset,0,0) and qvec(p.half)==half
        actual_pose=qvec(o.position)
        assert qvec(s.center)==(actual_pose[0]+offset,*actual_pose[1:]) and qvec(s.half)==half
        lo,hi=s.bounds()
        tagged[role]={"center_q":qvec(s.center),"half_q":qvec(s.half),"bounds_q":(qvec(lo),qvec(hi))}
    for a,b in (("core","shaft"),("shaft","collector_tip")):
        lo1,hi1=tagged[a]["bounds_q"];lo2,hi2=tagged[b]["bounds_q"]
        assert all(min(h1,h2)>max(l1,l2) for l1,h1,l2,h2 in zip(lo1,hi1,lo2,hi2))
    # IMPORTANT: Surface has no ID. Exact ordered zip above establishes which real
    # returned surface is collector_tip, not an aggregate body or a label-only grant.
    tip=surfaces[ROLES.index("collector_tip")]
    local=(STATION-tip.center)@tip.rotation
    inclusion=bool(np.all(np.abs(local)<=tip.half))
    pose,vel=qvec(o.position),qvec(o.velocity)
    assert pose[0] in (0,4) and vel[0] in (0,128)
    return {"pose_q":pose, "velocity_q":vel, "parts":tagged,
            "tip_center_q":qvec(tip.center),"tip_half_q":qvec(tip.half),
            "tip_rotation":tuple(tuple(int(k) for k in row) for row in tip.rotation),
            "tip_relative_station_q":qvec(local),"tip_contains_station":inclusion}


def own(t, s, ledger, previous, receipt):
    return Own(t,5-t,s["pose_q"],s["velocity_q"],s["tip_center_q"],s["tip_half_q"],
               s["tip_rotation"],s["tip_contains_station"],ledger.reserve,
               ledger.alive,ledger.stock,previous,*receipt)


def step(w, t, action):
    unchanged=w.model_dump_json()
    target=w.model_copy(deep=True)
    o=target.objects[0]
    if action is None:
        assert o.velocity==ZERO
        o.motion=[]
    else:
        assert action in ("H","M","C")
        o.motion_start=(t-1)*DT
        o.motion=[Keyframe(time=0,velocity=(2.,0.,0.) if action=="M" else ZERO)]
    result=ReferencePhysics().step(target,(t-1)*DT)
    assert w.model_dump_json()==unchanged
    return result


def run():
    count=Counter()
    paths={}
    controls={}
    for root,length,stock,forced in PANEL:
        w,ledger=world_for(length),Ledger(stock)
        state=physical(w,count,length)
        packet=own(0,state,ledger,"INIT",("INIT",0))
        cal=calibrate(packet)
        count["mounts"]+=1
        emit(kind="mount",root=root,own_packet=packet._asdict(),calibration=cal._asdict(),
             evaluator_state=state,ledger=ledger.snapshot(),forced_diagnostic=forced,
             public_station_receipt=True)
        actions=[];reserves=[];poses=[];velocities=[];comps=[]
        for t in range(1,6):
            was_alive=ledger.alive
            if was_alive:
                assert packet is not None and packet.tick==t-1 and packet.alive
                assert packet.reserve==ledger.reserve and packet.public_stock==ledger.stock
                natural,scores=choose(packet,cal)
                analytic=comparator(packet,cal)
                assert analytic==natural
                action="C" if forced and t==1 else natural
                comps.append(analytic)
                emit(kind="precommit",root=root,tick=t,own_packet=packet._asdict(),
                     selected=action,natural=natural,scores=scores,analytic=analytic,
                     forced=forced and t==1,forecast="FORCED_DIAGNOSTIC" if forced and t==1 else
                     ("SURVIVAL_FEASIBLE" if scores[natural][0] else "NO_FEASIBLE_SURVIVAL"))
                count["precommits"]+=1
                count["forced_requests" if forced and t==1 else "natural_requests"]+=int(action=="C")
                if t==1:
                    controls[root]=(packet, natural, scores, action)
            else:
                assert packet is None
                action=None
                emit(kind="world_tick_without_live_actor",root=root,tick=t)
            before=ledger.snapshot()
            candidate=step(w,t,action)
            count["world_steps"]+=1
            post=physical(candidate,count,length)
            o=candidate.objects[0]
            emit(kind="solver_return",root=root,tick=t,source=state,returned=post,
                 actual_raw_hex=[float(v).hex() for v in (*o.position,*o.velocity)])
            # Confirm calibrated, known acceleration family by actual returned pose.
            x=state["pose_q"][0];v=state["velocity_q"][0]
            target=128 if action=="M" else 0
            vn=v+max(-128,min(128,target-v))
            assert post["pose_q"][0]==x+vn//32 and post["velocity_q"][0]==vn
            assert (action=="M" and (x,v)==(0,0)) or action!="M"
            after,events,report=ledger.tick(t,action,state,post)
            assert before==ledger.snapshot()
            w,ledger,state=candidate,after,post
            fresh=own(t,state,ledger,action,report) if was_alive else None
            count["fresh_receipts"]+=int(fresh is not None)
            count["events"]+=len(events)
            for event in events:
                count[event["kind"]]+=1
            emit(kind="committed_tick",root=root,tick=t,ledger_before=before,events=events,
                 committed_ledger=ledger.snapshot(),fresh_own_receipt=fresh._asdict() if fresh is not None else None)
            packet=fresh if fresh is not None and fresh.alive and t<5 else None
            actions.append(action)
            reserves.append(ledger.reserve)
            poses.append(state["pose_q"][0])
            velocities.append(state["velocity_q"][0])
        paths[root]={"actions":actions,"reserves":reserves,"poses_q":poses,"velocities_q":velocities,
                     "final":ledger.snapshot(),"analytic":comps}
    expected={
        "long-stock2":("HHHCH",[4,3,2,2,1],1,9,0,True),
        "long-stock1":("HHHCH",[4,3,2,2,1],0,10,0,True),
        "short-stock2":("MHCCH",[3,2,2,2,1],0,10,0,True),
        "short-stock1":("HHHHH",[4,3,2,1,0],1,10,2,False),
        "short-stock2-forced":("CHHHH",[4,3,2,1,0],2,9,2,False),
    }
    for root,r in paths.items():
        final=r["final"]
        actual=("".join(r["actions"]),r["reserves"],final["public_stock"],
                final["spent"],final["corpse"],final["alive"])
        assert actual==expected[root]
        if root=="short-stock2":
            assert r["poses_q"]==[4]*5 and r["velocities_q"]==[128,0,0,0,0]
        else:
            assert r["poses_q"]==r["velocities_q"]==[0]*5
        assert final["death_tick"]==(None if final["alive"] else 5)
    # Short stock2 natural and forced have exactly the same legal first packet and choice.
    assert controls["short-stock2"][:3]==controls["short-stock2-forced"][:3]
    assert controls["short-stock2"][3]=="M" and controls["short-stock2-forced"][3]=="C"
    for k,n in (("mounts",5),("geometry_projections",30),("world_steps",25),("precommits",25),
                ("fresh_receipts",25),("events",32),("debit",25),("collection",4),
                ("collection_denied",1),("expiry",2),("natural_requests",4),("forced_requests",1)):
        assert count[k]==n,(k,count[k],n)
    assert "torch" not in sys.modules
    emit(kind="summary",counters=dict(count),results=paths,identical_natural_forced_first=True,
         comparator_matches_natural_choices=True,scope="known calibrated geometry; no learned morphology")
