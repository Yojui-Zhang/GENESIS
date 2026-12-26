"""Fixed bounded virtual data lifecycle, isolated actual reference solver and typed private receipts."""
import json
import sys
from collections import Counter
from copy import deepcopy

import numpy as np
from encounter import DT, HALF, ZERO, q64
from genesis_lite.world.autonomy import AgentState
from genesis_lite.world.contracts import Definition, Environment, Keyframe, Object, Part, World
from genesis_lite.world.geometry import ReferenceGeometry
from genesis_lite.world.physics import ReferencePhysics
from genesis_lite.world.render import ReferenceRenderer
from ledger import Ledger
from policy import Individual, Own


PANEL = (("S",(7,7),2),("R",(7,5),4))
IDS = ("A","B","C")
POSITION_Q = {"A":(0,0,64),"B":(22,0,64),"C":(11,20,64)}


def emit(**r):
    print(json.dumps(r,sort_keys=True,separators=(",",":")),flush=True)


def qvec(v):
    return tuple(map(q64,v))


def create_box(i):
    return Object(id=i,kind="box",position=tuple(v/64 for v in POSITION_Q[i]),
                  mass=1,restitution=0,drive_acceleration=64,
                  agent=AgentState(mode="idle",memory=()))


def world_for():
    return World(definitions={"box":Definition(parts=[Part(id="body",primitive="box",half=HALF)])},
                 objects=[create_box("A"),create_box("B")],
                 environment=Environment(gravity=ZERO,ground_enabled=False),dt=DT)


def physical(w):
    """Evaluator-only exact body family and actual collision geometry."""
    assert w.version==2 and w.dt==DT and w.environment.gravity==ZERO and not w.environment.ground_enabled
    assert tuple(w.definitions)==("box",)
    ids=tuple(o.id for o in w.objects)
    assert ids in (IDS[:2],IDS) and len(set(ids))==len(ids)
    d=w.definitions["box"]
    assert not d.joints and not d.emotion_motors and len(d.parts)==1
    p=d.parts[0]
    assert p.id=="body" and p.primitive=="box" and p.half==HALF and p.visible and p.collision
    assert p.offset==p.rotation==ZERO and p.joint is None and p.mesh is None and p.sdf is None
    geom=ReferenceGeometry()
    out={}
    for o in w.objects:
        assert o.kind=="box" and o.dynamic and o.mass==1 and o.restitution==0 and o.drive_acceleration==64
        assert o.scale==(1.,)*3 and o.rotation==o.angular_velocity==ZERO
        assert not o.motion_loop and not o.motors and not o.part_materials and not o.morph_weights
        assert o.agent is not None and o.agent.mode=="idle"
        pos,v=qvec(o.position),qvec(o.velocity)
        assert pos==POSITION_Q[o.id] and v==(0,0,0)
        surf,=geom.surfaces(o,d)
        assert surf.primitive=="box" and surf.visible and surf.collision and np.array_equal(surf.rotation,np.eye(3))
        assert qvec(surf.center)==pos and qvec(surf.half)==(8,8,8)
        lo,hi=surf.bounds()
        out[o.id]={"pose_q":pos,"velocity_q":v,"bounds_q":(qvec(lo),qvec(hi))}
    # Actual positive AABB separating gaps; C off both horizontal parent rays.
    alo,ahi=out["A"]["bounds_q"]; blo,bhi=out["B"]["bounds_q"]
    assert blo[0]-ahi[0]==6
    if "C" in out:
        clo,chi=out["C"]["bounds_q"]
        assert clo[1]-ahi[1]==clo[1]-bhi[1]==4 and clo[1]>0
    return out


def parent_rays(w,state,counts):
    d=w.definitions["box"]
    geom=ReferenceGeometry()
    result={}
    for i,direction in ((0,1.),(1,-1.)):
        own=w.objects[i];other=w.objects[1-i]
        target,=geom.surfaces(other,d)
        origin=np.asarray(own.position,float)
        assert not (np.abs((origin-target.center)@target.rotation)<=target.half+1e-5).all()
        raw,_,_=ReferenceRenderer.hit(target,origin,np.array([[direction,0.,0.]]))
        r=float(raw[0])
        assert 1e-5 < r <= 1
        result[own.id]=q64(r)
        assert result[own.id]-8==state["B"]["bounds_q"][0][0]-state["A"]["bounds_q"][1][0]
        counts["parent_rays"]+=1
    return result


def actual_step(w,t,proposals):
    before=w.model_dump_json()
    target=w.model_copy(deep=True)
    assert tuple(o.id for o in target.objects)==tuple(proposals)
    for o in target.objects:
        assert proposals[o.id] in ("H","BIRTH")
        o.motion_start=(t-1)*DT
        o.motion=[Keyframe(time=0,velocity=ZERO)]
    result=ReferencePhysics().step(target,(t-1)*DT)
    assert w.model_dump_json()==before
    return result


def birth_world(returned):
    """Revalidate a new candidate, never append to committed world."""
    before=returned.model_dump_json()
    assert tuple(o.id for o in returned.objects)==IDS[:2]
    payload=returned.model_dump()
    child=create_box("C")
    assert child.agent.memory==() and not child.motion and child.agent.decisions==0
    payload["objects"].append(child.model_dump())
    candidate=World.model_validate(payload)
    assert returned.model_dump_json()==before
    assert [o.model_dump_json() for o in candidate.objects[:2]]==[o.model_dump_json() for o in returned.objects]
    assert candidate.objects[2].id=="C" and candidate.objects[2].agent.memory==()
    assert candidate.objects[2].agent.decisions==0 and not candidate.objects[2].motion
    projected=physical(candidate)
    assert projected["C"]["bounds_q"][0][1]>0
    return candidate,projected


def own(t,i,state,ledger,rays,previous,outcome):
    s=state[i]
    return Own(t,3-t,s["pose_q"],s["velocity_q"],rays.get(i),ledger.reserve[i],previous,*outcome)


def verify_registry(w,ledger,actors_before_birth=None):
    physical_ids=tuple(o.id for o in w.objects)
    assert physical_ids==tuple(record.id for record in ledger.registry)==tuple(ledger.reserve)
    if actors_before_birth is not None:
        assert tuple(actors_before_birth)==physical_ids[:len(actors_before_birth)]


def duplicate_check(w,ledger,root,counts):
    old_world=w.model_dump_json();old_ledger=ledger.snapshot();old_registry=ledger.registry
    assert tuple(o.id for o in w.objects)==IDS
    invalid=w.model_dump()
    invalid["objects"].append(deepcopy(invalid["objects"][-1]))
    try:
        World.model_validate(invalid)
    except ValueError as exc:
        message=str(exc)
        assert "duplicate object/light ID" in message
        counts["duplicate_id_rejected"]+=1
        assert w.model_dump_json()==old_world and ledger.snapshot()==old_ledger and ledger.registry==old_registry
        emit(kind="duplicate_id_rejection",root=root,validation_error=message,attempted_id="C",
             registry_unchanged=True,world_unchanged=True,ledger_unchanged=True,
             committed_ids=[o.id for o in w.objects])
    else:
        raise AssertionError("duplicate ID unexpectedly accepted")


def run():
    counts=Counter();results={};first={}
    for root,reserves,spent in PANEL:
        w,ledger=world_for(),Ledger(reserves,spent)
        state=physical(w);rays=parent_rays(w,state,counts)
        actors={i:Individual(i,"parent") for i in IDS[:2]}
        verify_registry(w,ledger,actors)
        for i,actor in actors.items():
            p=own(0,i,state,ledger,rays,"INIT",("INIT",0))
            assert id(actors["A"].history)!=id(actors["B"].history)
            actor.mount(p);counts["mounts"]+=1
            emit(kind="mount",root=root,tick=0,actor=i,role="parent",own_packet=p._asdict(),
                 history_size=len(actor.history),physical=state[i])
        emit(kind="initial_world",root=root,physical=state,ledger=ledger.snapshot())
        paths=[]
        for t in (1,2,3):
            assert tuple(actors)==tuple(ledger.reserve)
            verify_registry(w,ledger,actors)
            proposals={}
            for i,actor in actors.items():
                p=actor.history[-1]
                assert p.tick==t-1 and p.reserve==ledger.reserve[i]
                intent,decision=actor.propose()
                # Same-information arithmetic baseline; no root or counterpart quantities.
                baseline=("BIRTH" if actor.role=="parent" and p.tick==0 and
                          p.reserve-p.remaining-3>0 and 8<=p.own_ray_q<=16 else "H")
                assert intent==baseline
                proposals[i]=intent
                counts["precommits"]+=1
                emit(kind="precommit",root=root,tick=t,actor=i,role=actor.role,own_packet=p._asdict(),
                     intent=intent,physical_intent="HOLD",decision=decision,same_info_baseline=baseline)
                if i=="A" and t==1:
                    first[root]=(p,intent,decision)
            old_ledger=ledger.snapshot();old_world=w.model_dump_json()
            before_histories={i:tuple(a.history) for i,a in actors.items()}
            candidate=actual_step(w,t,proposals);counts["world_steps"]+=1
            post=physical(candidate)
            return_rays=parent_rays(candidate,post,counts)
            assert tuple(post)==tuple(actors)
            rest=all(state[i]["velocity_q"]==post[i]["velocity_q"]==(0,0,0)
                     and state[i]["pose_q"]==post[i]["pose_q"] for i in IDS[:2])
            eligible=rest and all(0<=r-8<=8 for r in (*rays.values(),*return_rays.values()))
            emit(kind="solver_return",root=root,tick=t,source=state,returned=post,
                 source_parent_rays_q=rays,return_parent_rays_q=return_rays,
                 actual_rest=rest,physical_eligible=eligible,
                 actual_raw_hex={o.id:[float(x).hex() for x in (*o.position,*o.velocity)] for o in candidate.objects})
            after,events,reports,born=ledger.tick(t,proposals,eligible)
            if born:
                assert t==1 and eligible and tuple(proposals.values())==("BIRTH","BIRTH")
                # Ledger changes only in a provisional copy; no debit/ID/world commit if this validation fails.
                candidate,post=birth_world(candidate)
                counts["birth_candidate_worlds"]+=1
            assert ledger.snapshot()==old_ledger and w.model_dump_json()==old_world
            verify_registry(candidate,after,actors)
            assert before_histories=={i:tuple(a.history) for i,a in actors.items()}
            # One composite commit after all world, ledger, immutable registry and geometry checks.
            w,ledger,state,rays=candidate,after,post,return_rays
            fresh={i:own(t,i,state,ledger,rays,proposals[i],reports[i]) for i in actors}
            counts["fresh_receipts"]+=len(fresh)
            counts["events"]+=len(events)
            for e in events:counts[e["kind"]]+=1
            emit(kind="committed_tick",root=root,tick=t,ledger_before=old_ledger,events=events,
                 committed_ledger=ledger.snapshot(),committed_physical=state,
                 fresh_own_receipts={i:p._asdict() for i,p in fresh.items()})
            for i,p in fresh.items():
                actors[i].receive(p,proposals[i])
            if born:
                assert "C" not in actors and "C" not in fresh and "C" not in proposals
                # Construct a new data-only private history AFTER joint commit, no parent state copied.
                child=Individual("C","child")
                assert child.history==[] and all(child.history is not p.history for p in actors.values())
                for i,v in before_histories.items():
                    assert tuple(actors[i].history[:-1])==v
                p=own(t,"C",state,ledger,rays,"INIT",("INIT",0))
                child.mount(p)
                actors["C"]=child
                counts["mounts"]+=1
                emit(kind="mount",root=root,tick=t,actor="C",role="child",own_packet=p._asdict(),
                     physical=state["C"],private_fresh_empty_before_mount=True,history_size=len(child.history),
                     distinct_history_lists=len({id(a.history) for a in actors.values()})==3)
                duplicate_check(w,ledger,root,counts)
            verify_registry(w,ledger,actors)
            paths.append((tuple(ledger.reserve.values()),ledger.spent,tuple(actors)))
        results[root]=paths
        emit(kind="world_close",root=root,ledger=ledger.snapshot(),paths=paths,
             history_sizes={i:len(a.history) for i,a in actors.items()})
        assert len({id(a.history) for a in actors.values()})==len(actors)
        assert {i:len(a.history) for i,a in actors.items()}==({"A":4,"B":4,"C":3} if root=="S" else {"A":4,"B":4})
    assert first["S"]==first["R"] and first["S"][1]=="BIRTH"
    assert results=={
        "S":[((3,3,4),4,IDS),((2,2,3),7,IDS),((1,1,2),10,IDS)],
        "R":[((6,4),6,IDS[:2]),((5,3),8,IDS[:2]),((4,2),10,IDS[:2])]
    }
    for k,n in (("world_steps",6),("precommits",14),("fresh_receipts",14),("mounts",5),
                ("parent_rays",16),("events",16),("upkeep",14),("birth",1),("birth_denied",1),
                ("duplicate_id_rejected",1),("birth_candidate_worlds",1)):
        assert counts[k]==n,(k,counts[k],n)
    assert "torch" not in sys.modules
    emit(kind="summary",counts=dict(counts),results=results,identical_legal_A_first=True,same_info_baseline_ties=True,
         scope="fixed bounded virtual data records; no production identity authority or learned goals")
