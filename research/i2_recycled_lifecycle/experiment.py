"""RLC01 actual bounded geometry, private actors, and staged data-only lifecycle."""
from collections import Counter
from copy import deepcopy
import json
import math
import sys

import numpy as np
from genesis_lite.world.autonomy import AgentState
from genesis_lite.world.contracts import Definition, Environment, Keyframe, Object, Part, World
from genesis_lite.world.geometry import ReferenceGeometry
from genesis_lite.world.physics import ReferencePhysics
from genesis_lite.world.render import ReferenceRenderer
from ledger import Ledger, guard_new_identity
from policy import HORIZON, Individual, Own

DT=1/32
HALF=(1/8,)*3
ZERO=(0.,0.,0.)
REST=(0,0,0)
POS={"A":(0,0,64),"B":(22,0,64),"D":(11,-20,64),"C":(11,20,64)}
REGION=((3,-28,56),(19,-12,72))
PANEL=(("early",1),("late",5))
CAP=491520
LOG_BYTES=0


def emit(k,**r):
    global LOG_BYTES
    data=json.dumps(dict(k=k,**r),sort_keys=True,separators=(",",":"),allow_nan=False)
    size=len(data.encode("ascii"))+1
    assert size<=8192 and LOG_BYTES+size<=CAP
    LOG_BYTES+=size
    print(data,flush=True)


def q64(v):
    assert math.isfinite(v)
    q=round(v*64)
    assert abs(v*64-q)<=1e-9
    return q


def create_box(name):
    return Object(id=name,kind="box",position=tuple(v/64 for v in POS[name]),
                  mass=1,restitution=0,drive_acceleration=64,agent=AgentState(mode="idle",memory=()))


def make_world():
    return World(definitions={"box":Definition(parts=[Part(id="body",primitive="box",half=HALF)])},
                 objects=[create_box(i) for i in ("A","B","D")],
                 dt=DT,environment=Environment(gravity=ZERO,ground_enabled=False))


def physical(w):
    assert w.version==2 and w.dt==DT and w.environment.gravity==ZERO and not w.environment.ground_enabled
    assert tuple(w.definitions)==("box",)
    ids=tuple(o.id for o in w.objects)
    assert ids in (("A","B","D"),("A","B"),("A","B","C"))
    d=w.definitions["box"]
    assert len(d.parts)==1 and not d.joints and not d.emotion_motors
    p=d.parts[0]
    assert p.id=="body" and p.primitive=="box" and p.visible and p.collision and p.half==HALF
    assert p.offset==p.rotation==ZERO and p.joint is None and p.mesh is None and p.sdf is None
    result={}
    for o in w.objects:
        assert o.kind=="box" and o.mass==1 and o.restitution==0 and o.drive_acceleration==64
        assert o.rotation==o.angular_velocity==ZERO and o.scale==(1.,)*3
        assert not o.motion_loop and not o.motors and not o.part_materials and not o.morph_weights
        if o.dynamic:
            assert o.agent is not None and o.agent.mode=="idle" and not o.agent.memory
        else:
            assert o.id=="D" and o.agent is None and not o.motion
        x,v=tuple(map(q64,o.position)),tuple(map(q64,o.velocity))
        assert x==POS[o.id] and v==REST
        surf,=ReferenceGeometry().surfaces(o,d)
        assert surf.visible and surf.collision and surf.primitive=="box"
        lo,hi=surf.bounds()
        bounds=tuple(tuple(map(q64,b)) for b in (lo,hi))
        assert bounds==tuple(tuple(z+k for z in x) for k in (-8,8))
        result[o.id]=dict(pose=x,velocity=v,bounds=bounds,dynamic=o.dynamic,has_agent=o.agent is not None)
    alo,ahi=result["A"]["bounds"]
    blo,bhi=result["B"]["bounds"]
    assert blo[0]-ahi[0]==6
    if "D" in result:
        dlo,dhi=result["D"]["bounds"]
        assert dlo==REGION[0] and dhi==REGION[1]
        assert alo[1]-dhi[1]==blo[1]-dhi[1]==4
    if "C" in result:
        clo,chi=result["C"]["bounds"]
        assert clo[1]-ahi[1]==clo[1]-bhi[1]==4
    return result


def raw(w):
    return {o.id:tuple(float(v).hex() for v in (*o.position,*o.velocity)) for o in w.objects}


def parent_rays(w,s,c):
    d=w.definitions["box"]
    rays={}
    for i,own_id,other,direction in ((0,"A","B",1.),(1,"B","A",-1.)):
        o,target=w.objects[i],w.objects[1-i]
        assert o.id==own_id and target.id==other
        surf,=ReferenceGeometry().surfaces(target,d)
        origin=np.asarray(o.position,float)
        assert not (np.abs((origin-surf.center) @ surf.rotation)<=surf.half+1e-5).all()
        # D/C are off both parent horizontal rays, including inert D.
        for name in ("D","C"):
            if name in s:
                lo,hi=s[name]["bounds"]
                assert not lo[1]<=s[own_id]["pose"][1]<=hi[1]
        hit,_,_=ReferenceRenderer.hit(surf,origin,np.array([[direction,0.,0.]]))
        distance=float(hit[0])
        assert 1e-5<distance<=1
        q=q64(distance)
        assert q-8==s["B"]["bounds"][0][0]-s["A"]["bounds"][1][0]==6
        rays[own_id]=(q,distance.hex())
        c["parent_rays"]+=1
    return rays


def rest(s,after,name):
    return (s[name]["pose"]==after[name]["pose"] and
            s[name]["velocity"]==after[name]["velocity"]==REST)


def region_access(s,after,name):
    if not rest(s,after,name):
        return False
    a,b=REGION
    for cut in (s,after):
        lo,hi=cut[name]["bounds"]
        if not (min(hi[0],b[0])-max(lo[0],a[0])>0 and
                min(hi[2],b[2])-max(lo[2],a[2])>0 and 0<=lo[1]-b[1]<=8):
            return False
    return True


def own(name,t,s,l,rays,previous,report):
    local=l.pool if name in ("A","B") and region_access(s,s,name) else None
    return Own(name,t,l.reserve[name],name in l.active(),s[name]["pose"],s[name]["velocity"],
               local,rays[name][0] if name in rays else None,previous,*report)


def consistency(w,l,actors):
    active=l.active()
    assert tuple(actors)==active
    ids=tuple(o.id for o in w.objects)
    expected=tuple(r.id for r in l.registry if r.death is None or r.id=="D" and l.corpse>0)
    assert ids==expected
    for o in w.objects:
        if o.id in active:
            assert o.dynamic and o.agent is not None
        else:
            assert o.id=="D" and l.corpse>0 and not o.dynamic and o.agent is None and not o.motion
    assert len({id(actor) for actor in actors.values()})==len(actors)
    l.snapshot()
    physical(w)


def private(actors):
    return {name:a.private() for name,a in actors.items()}


def step(physics,w,t,proposals):
    old=w.model_dump_json()
    target=w.model_copy(deep=True)
    for o in target.objects:
        if o.id in proposals:
            assert proposals[o.id] in ("H","COLLECT","BIRTH") and o.dynamic
            # All semantic proposals use physical HOLD; no hidden motion.
            o.motion_start=(t-1)*DT
            o.motion=[Keyframe(time=0,velocity=ZERO)]
        else:
            assert o.id=="D" and not o.dynamic and o.agent is None and not o.motion
    result=physics.step(target,(t-1)*DT)
    assert w.model_dump_json()==old
    assert physical(result)==physical(w)
    return result


def convert_marker(returned):
    old=returned.model_dump_json()
    payload=returned.model_dump()
    assert tuple(o["id"] for o in payload["objects"])==("A","B","D")
    d=payload["objects"][2]
    assert d["dynamic"] and d["agent"] is not None
    d.update(dynamic=False,agent=None,motion=[])
    candidate=World.model_validate(payload)
    assert returned.model_dump_json()==old
    assert [o.model_dump_json() for o in candidate.objects[:2]]==[o.model_dump_json() for o in returned.objects[:2]]
    assert candidate.objects[2].model_dump()==d
    assert physical(candidate)["D"]["pose"]==physical(returned)["D"]["pose"]
    return candidate


def remove_marker(returned):
    old=returned.model_dump_json()
    payload=returned.model_dump()
    assert tuple(o["id"] for o in payload["objects"])==("A","B","D")
    d=payload["objects"][2]
    assert not d["dynamic"] and d["agent"] is None and not d["motion"]
    payload["objects"]=payload["objects"][:2]
    candidate=World.model_validate(payload)
    assert returned.model_dump_json()==old
    assert [o.model_dump_json() for o in candidate.objects]==[o.model_dump_json() for o in returned.objects[:2]]
    physical(candidate)
    return candidate


def birth_world(returned):
    old=returned.model_dump_json()
    payload=returned.model_dump()
    assert tuple(o["id"] for o in payload["objects"])==("A","B")
    child=create_box("C")
    assert child.agent is not None and child.agent.memory==() and child.agent.decisions==0 and not child.motion
    payload["objects"].append(child.model_dump())
    candidate=World.model_validate(payload)
    assert returned.model_dump_json()==old
    assert [o.model_dump_json() for o in candidate.objects[:2]]==[o.model_dump_json() for o in returned.objects]
    assert candidate.objects[2].model_dump()==child.model_dump()
    physical(candidate)
    return candidate


def negative(root,t,w,l,actors,c,eligible_pair):
    """Registry-only discarded request; same first admission guard as birth."""
    assert "D" not in tuple(o.id for o in w.objects) and l.corpse==0
    assert any(r.id=="D" and r.death==1 for r in l.registry)
    assert all(r.id!="C" for r in l.registry)
    if eligible_pair:
        assert tuple(actors)==("A","B")
        assert all(a.pending=="BIRTH" and a.current.reserve>=HORIZON-a.current.tick+4 for a in actors.values())
    else:
        assert all(a.pending is None for a in actors.values())
    before=w.model_dump_json(),deepcopy(l.snapshot()),deepcopy(private(actors))
    try:
        guard_new_identity(l.registry,"D")
    except ValueError as exc:
        assert str(exc)=="ever_used_id"
    else:
        raise AssertionError("deceased identity unexpectedly accepted")
    assert (w.model_dump_json(),l.snapshot(),private(actors))==before
    emit("deceased_id_rejection",r=root,t=t,requested="D",eligible_pair=eligible_pair,
         reason="ever_used_id",before_debit_body_history=True,no_candidate_mutation=True,
         registry=l.snapshot()["registry"])
    c["deceased_id_rejections"]+=1


def run():
    c=Counter()
    paths={}
    terminal={}
    emit("law",dt_hex=DT.hex(),half=HALF,mass=1,drive=64,gravity=ZERO,ground=False,
         horizon=HORIZON,total=29,region=REGION,positions=POS,upkeep=1,
         pair_contribution=3,registry_rule="ever_used_id",allocation="stable_A_first")
    for root,delay in PANEL:
        w,l=make_world(),Ledger(delay)
        initial=physical(w)
        rays=parent_rays(w,initial,c)
        actors={i:Individual(i) for i in l.active()}
        for i,a in actors.items():
            p=own(i,0,initial,l,rays,"INIT",("NONE",0))
            assert not a.history
            a.mount(p)
            c["mounts"]+=1
            emit("mount",r=root,t=0,id=i,empty_before=True,p=p._asdict(),private=a.private())
        consistency(w,l,actors)
        emit("initial",r=root,delay=delay,s=initial,hx=raw(w),rays=rays,l=l.snapshot())
        physics=ReferencePhysics()
        path=[]
        retired={}
        for t in range(1,9):
            consistency(w,l,actors)
            s=physical(w)
            proposals={}
            for i,a in actors.items():
                p=a.current
                assert p==own(i,t-1,s,l,rays,p.previous,(p.outcome,p.amount))
                cmd,f=a.propose()
                emit("precommit",r=root,t=t,id=i,p=p._asdict(),action=cmd,forecast=f)
                proposals[i]=cmd
                c["precommits"]+=1
            early_negative=root=="early" and t==5
            if early_negative:
                assert proposals=={"A":"BIRTH","B":"BIRTH"}
            before=l.snapshot()
            returned=step(physics,w,t,proposals)
            post=physical(returned)
            new_rays=parent_rays(returned,post,c)
            collect_gate={i:region_access(s,post,i) for i in ("A","B")}
            birth_gate=all(rest(s,post,i) and 0<=rays[i][0]-8<=8 and 0<=new_rays[i][0]-8<=8
                           for i in ("A","B"))
            emit("solver",r=root,t=t,s=s,returned=post,hx=(raw(w),raw(returned)),
                 rays=(rays,new_rays),collect_gate=collect_gate,birth_gate=birth_gate)
            c["steps"]+=1
            c["physical_object_steps"]+=len(w.objects)
            # The early registry diagnostic is reached INSIDE actual paired
            # settlement after staged upkeep and actual source/return geometry.
            # Source world, actual solver return, actors and base ledger remain
            # unchanged; the rejected candidate does not enter resource events.
            if early_negative:
                assert "D" not in post and l.corpse==0 and birth_gate
                held=(w.model_dump_json(),returned.model_dump_json(),deepcopy(private(actors)))
            l2,events,reports,diagnostic=l.tick(t,proposals,collect_gate,birth_gate,early_negative)
            assert l.snapshot()==before
            if early_negative:
                assert diagnostic is not None and (w.model_dump_json(),returned.model_dump_json(),private(actors))==held
                assert diagnostic["staged_post_upkeep"]==events[1]["after"]
                assert [e["k"] for e in events[:2]]==["upkeep","upkeep"]
                emit("deceased_id_rejection",r=root,t=t,**diagnostic,
                     actual_proposals=proposals,source_return_gate=birth_gate,
                     base_world_actors_ledger_unchanged=True)
                c["deceased_id_rejections"]+=1
            else:
                assert diagnostic is None
            dead=("D" in l.active() and "D" not in l2.active())
            removed=l.corpse>0 and l2.corpse==0
            born="C" not in l.active() and "C" in l2.active()
            assert sum((dead,removed,born))<=1
            candidate=returned
            if dead:
                candidate=convert_marker(returned)
                c["marker_conversions"]+=1
            if removed:
                candidate=remove_marker(returned)
                c["marker_removals"]+=1
            if born:
                candidate=birth_world(returned)
                c["births"]+=1
            packet_state=physical(candidate)
            # D terminal own receipt only from actual solver return, not marker;
            # living packets get updated actual local stock after end release.
            packets={i:own(i,t,post if i=="D" and dead else packet_state,
                           l2,new_rays,proposals[i],reports[i]) for i in proposals}
            # Validate staged physical world against ledger registry before commit.
            assert tuple(o.id for o in candidate.objects)==tuple(
                q.id for q in l2.registry if q.death is None or (q.id=="D" and l2.corpse>0))
            w,l,rays=candidate,l2,new_rays
            emit("commit",r=root,t=t,old=before,events=events,l=l.snapshot(),
                 s=packet_state,hx=raw(w),marker_converted=dead,marker_removed=removed,new_child=born,
                 p={i:p._asdict() for i,p in packets.items()})
            for i,p in packets.items():
                actors[i].consume(p)
                c["receipts"]+=1
            if dead:
                assert not actors["D"].current.alive
                retired["D"]=deepcopy(actors["D"].private())
                del actors["D"]
                c["terminal_receipts"]+=1
                emit("retired",r=root,t=t,id="D",private=retired["D"],tombstone=l.snapshot()["registry"][2])
            if born:
                # Actual birth now committed; never executed/charged at birth tick.
                assert "C" not in proposals and "C" not in actors and "C" not in retired
                child=Individual("C")
                assert not child.history and child.pending is None
                initial_c=own("C",t,packet_state,l,rays,"INIT",("NONE",0))
                child.mount(initial_c)
                actors["C"]=child
                c["mounts"]+=1
                emit("mount",r=root,t=t,id="C",empty_before=True,p=initial_c._asdict(),private=child.private())
            consistency(w,l,actors)
            emit("private_after",r=root,t=t,private=private(actors))
            if root=="late" and removed:
                negative(root,t,w,l,actors,c,False)
            for ev in events:
                k=ev["k"]
                c[k]+=1
                c["resource_events"]+=1
                if k=="birth":
                    c["birth_"+ev["outcome"]]+=1
                elif k=="collection":
                    c["collection_"+ev["outcome"]]+=1
            path.append(tuple(l.reserve[i] for i in l.active()))
        assert tuple(retired)==("D",) and retired["D"]["history"][-1]["tick"]==1
        assert l.registry[2].death==1 and l.corpse==l.pool==0
        paths[root]=path
        terminal[root]=l.snapshot()
        emit("close",r=root,l=terminal[root],path=path,active=list(actors),private=private(actors),s=physical(w),
             future="UNKNOWN_AFTER_HORIZON")
    expected={"early":[(10,10),(9,9),(9,8),(8,8),(4,4,4),(3,3,3),(2,2,2),(1,1,1)],
              "late":[(10,10),(9,9),(8,8),(7,7),(6,6),(5,5),(5,4),(4,4)]}
    target_counts=dict(steps=16,precommits=37,receipts=37,mounts=7,parent_rays=36,
        resource_events=52,upkeep=37,expiry=2,release=4,collection=6,
        collection_COLLECT_GRANTED=4,collection_NO_STOCK=2,birth=3,birth_CREATED=1,birth_UNMATCHED=2,
        physical_object_steps=45,marker_conversions=2,marker_removals=2,deceased_id_rejections=2,
        terminal_receipts=2,births=1)
    gates=dict(paths=paths==expected,counts=all(c[k]==v for k,v in target_counts.items()),
               end_spent=terminal["early"]["spent"]==20 and terminal["late"]["spent"]==17,
               identities=tuple(terminal["early"]["reserve"])==("A","B","D","C") and
                          tuple(terminal["late"]["reserve"])==("A","B","D"),
               corpse_pool=all(x["corpse"]==x["pool"]==0 and x["reserve"]["D"]==x["body"]["D"]==0
                              for x in terminal.values()))
    assert "torch" not in sys.modules
    emit("summary",counts=dict(c),gates=gates,unique_spent=sum(x["spent"] for x in terminal.values()),
         result="COMPATIBLE_WITH_PREREG" if all(gates.values()) else "MISMATCH_RETAIN")
    assert all(gates.values())
