"""PET01: actual shared physics+resource consequence; own packets only for actors."""
from collections import Counter
from copy import deepcopy
import json
import math
import sys
import time

import numpy as np
from genesis_lite.world.autonomy import AgentState
from genesis_lite.world.contracts import Definition, Environment, Keyframe, Object, Part, World
from genesis_lite.world.geometry import ReferenceGeometry
from genesis_lite.world.physics import ReferencePhysics
from genesis_lite.world.render import ReferenceRenderer
from ledger import Ledger
from policy import Actor, DEPOT, GOALS, HORIZON, MODES, Own, ZERO

DT=1/32
HALF=(1/8,)*3
ZERO3=(0.,0.,0.)
PANEL=(("W",12),("R",8),("N",9))
CAP=491520
LOG_BYTES=0


def emit(k,**row):
    global LOG_BYTES
    data=json.dumps(dict(k=k,**row),sort_keys=True,separators=(",",":"),allow_nan=False)
    n=len(data.encode("ascii"))+1
    assert n<=8192 and LOG_BYTES+n<=CAP
    LOG_BYTES+=n
    print(data,flush=True)


def q64(v):
    assert math.isfinite(v)
    q=round(v*64)
    assert abs(v*64-q)<=1e-9
    return q


def make_world():
    return World(definitions={"box":Definition(parts=[Part(id="body",primitive="box",half=HALF)])},
                 objects=[Object(id=i,kind="box",position=(x/64,0.,1.),mass=1,restitution=0,
                                 drive_acceleration=64,agent=AgentState(mode="idle"))
                          for i,x in (("A",0),("B",22))],
                 dt=DT,environment=Environment(gravity=ZERO3,ground_enabled=False))


def physical(w):
    assert w.version==2 and w.dt==DT and w.environment.gravity==ZERO3 and not w.environment.ground_enabled
    assert tuple(w.definitions)==("box",) and tuple(o.id for o in w.objects)==("A","B")
    d=w.definitions["box"]
    assert len(d.parts)==1 and not d.joints and not d.emotion_motors
    p=d.parts[0]
    assert p.id=="body" and p.primitive=="box" and p.visible and p.collision and p.half==HALF
    assert p.offset==p.rotation==ZERO3 and p.joint is None and p.mesh is None and p.sdf is None
    poses,velocities,bounds=[],[],[]
    for o in w.objects:
        assert o.kind=="box" and o.dynamic and o.mass==1 and o.restitution==0
        assert o.rotation==o.angular_velocity==ZERO3 and o.scale==(1.,)*3
        assert o.position[1:]==(0.,1.) and o.velocity[1:]==(0.,0.)
        assert o.agent is not None and o.agent.mode=="idle" and not o.agent.memory
        assert o.drive_acceleration==64 and not o.motion_loop
        assert not o.motors and not o.part_materials and not o.morph_weights
        s,=ReferenceGeometry().surfaces(o,d)
        assert s.visible and s.collision and s.primitive=="box"
        lo,hi=s.bounds()
        poses.append(tuple(map(q64,o.position)))
        velocities.append(tuple(map(q64,o.velocity)))
        bounds.append((q64(lo[0]),q64(hi[0])))
    gap=bounds[1][0]-bounds[0][1]
    assert poses[0][0] in (0,DEPOT) and velocities[0][0] in (0,-128)
    assert poses[1]==(22,0,64) and velocities[1]==(0,0,0) and gap in (6,10)
    return dict(poses=tuple(poses),velocities=tuple(velocities),bounds=tuple(bounds),gap=gap)


def rays(w,s,c):
    """Actual opposing renderer intersections, not derived synthetic visibility."""
    result=[]
    for i in (0,1):
        o,target=w.objects[i],w.objects[1-i]
        surf,=ReferenceGeometry().surfaces(target,w.definitions[target.kind])
        origin=np.asarray(o.position,float)
        assert not (np.abs((origin-surf.center) @ surf.rotation)<=surf.half+1e-5).all()
        raw,_,_=ReferenceRenderer.hit(surf,origin,np.array([[1. if i==0 else -1.,0.,0.]]))
        distance=float(raw[0])
        assert 1e-5<distance<=1
        r=q64(distance)
        assert r-8==s["gap"]
        result.append((r,distance.hex()))
    c["actual_rays"]+=2
    return tuple(result)


def raw(w):
    return tuple(tuple(float(v).hex() for v in (*o.position,*o.velocity)) for o in w.objects)


def packet(i,t,s,r,l,previous,report):
    return Own("AB"[i],t,l.reserve[i],l.alive(i),s["poses"][i],s["velocities"][i],r[i][0],
               l.depot[1] if s["poses"][i][0]==DEPOT else None,previous,*report)


def physical_step(physics,w,s,t,intents,c):
    source=w.model_dump_json()
    request=w.model_copy(deep=True)
    expected=[]
    for i,(o,intent) in enumerate(zip(request.objects,intents)):
        if intent is None:
            assert s["velocities"][i]==(0,0,0)
            o.motion=[]
            target=0
        else:
            cmd,_=intent
            target=-128 if i==0 and cmd=="M" else 0
            if target:
                assert s["poses"][i]==(0,0,64) and s["velocities"][i]==(0,0,0)
            o.motion_start=(t-1)*DT
            o.motion=[Keyframe(time=0,velocity=(target/64,0.,0.))]
        prev=s["velocities"][i][0]
        v=prev+max(-128,min(128,target-prev))
        assert v%32==0
        expected.append(((s["poses"][i][0]+v//32,0,64),(v,0,0)))
    start=time.perf_counter_ns()
    result=physics.step(request,(t-1)*DT)
    c["solver_elapsed_ns"]+=time.perf_counter_ns()-start
    assert w.model_dump_json()==source
    post=physical(result)
    assert tuple(zip(post["poses"],post["velocities"]))==tuple(expected)
    return result,post


def private_pair(brains):
    return tuple(b.private() for b in brains)


def tick(root,mode,t,w,l,brains,observed,c,physics):
    s=physical(w)
    actual_before=l.snapshot()
    assertions=[]
    intents=[]
    # Both proposals are made from their own previously committed state.
    # No evaluator settlement, counterpart proposal, or hidden capacity passed.
    for i,b in enumerate(brains):
        p=b.current
        if l.alive(i):
            assert p==packet(i,t-1,s,observed,l,p.previous,(p.outcome,p.gave,p.got))
            intent,forecast=b.propose()
            c["precommits"]+=1
            if i==0:
                c["A_"+intent[0]]+=1
            else:
                c["B_physical_H"]+=1
            row=dict(p=p._asdict(),a=intent,f=forecast)
            emit("precommit",r=root,m=mode,t=t,i=i,**row)
            assertions.append(row)
            intents.append(intent)
        else:
            assert not p.alive and p.tick==l.death[i]
            assertions.append(None)
            intents.append(None)
            emit("world_only",r=root,m=mode,t=t,i=i)
    intents=tuple(intents)
    w2,post=physical_step(physics,w,s,t,intents,c)
    returned=rays(w2,post,c)
    # Actual both-end contact/range/rest geometry gates peer transfer.
    rest=(s["poses"]==post["poses"] and all(v==(0,0,0)
                    for v in (*s["velocities"],*post["velocities"])))
    in_range=(all(0<=d[0]-8<=8 for d in (*observed,*returned)) and max(s["gap"],post["gap"])<=8)
    gate=all(l.alive(i) for i in (0,1)) and rest and in_range
    depot_gate=(l.alive(0) and s["poses"][0]==post["poses"][0]==(DEPOT,0,64)
                and s["velocities"][0]==post["velocities"][0]==(0,0,0))
    dx=abs(post["poses"][0][0]-s["poses"][0][0])
    emit("solver",r=root,m=mode,t=t,s=s,returned=post,hx=(raw(w),raw(w2)),
         rays=(observed,returned),gate=gate,depot_gate=depot_gate,dx_q=dx)
    c["steps"]+=1
    l2,events,reports=l.tick(t,intents,gate,depot_gate,dx)
    assert l.snapshot()==actual_before
    # Joint candidate world/ledger replacement before own receipt generation.
    w,l=w2,l2
    fresh=[packet(i,t,post,returned,l,intents[i][0],reports[i])
           if intents[i] is not None else None for i in (0,1)]
    emit("commit",r=root,m=mode,t=t,old=actual_before,events=events,l=l.snapshot(),
         p=[rr._asdict() if rr is not None else None for rr in fresh])
    c["live_receipts"]+=sum(rr is not None for rr in fresh)
    for i,rr in enumerate(fresh):
        if rr is not None:
            brains[i].consume(rr)
    for ev in events:
        k=ev["k"]
        c[k]+=1
        if k=="peer" and ev["outcome"]=="MATCH":
            c["peer_matches"]+=1
            c["A_to_B_X"]+=ev["gave"][0][0]
            c["B_to_A_X"]+=ev["gave"][1][0]
            c["A_to_B_Y"]+=ev["gave"][0][1]
            c["B_to_A_Y"]+=ev["gave"][1][1]
        if k=="depot" and ev["outcome"]=="DEPOT":
            c["depot_exchanges"]+=1
            c["depot_X"]+=ev["gave"][0]
            c["depot_Y"]+=ev["got"][1]
        if k=="move":
            c["travel_q"]+=ev["dx_q"]
    if intents[0] is not None:
        cmd=intents[0][0]
        if cmd in ("UNIT","BULK","REPAY"):
            c[cmd+"_match" if reports[0][0]=="MATCH" else cmd+"_denied"]+=1
        if mode!="prefix" and t==4 and cmd!="BULK":
            c["t4_no_A_request"]+=1
        if cmd=="C2":
            assert depot_gate
    return w,l,returned,assertions


def run():
    c=Counter()
    history={}
    cut={}
    finals={}
    first={}
    a_paths={}
    emit("law",goals=GOALS,dt_hex=DT.hex(),half=HALF,mass=1,drive=64,gravity=ZERO3,ground=False,
         depot_q=DEPOT,totals=(26,22),horizon=HORIZON,upkeep=(1,1),bulk_fee=(1,0),motion_fee=(1,0))
    for root,y in PANEL:
        w,l=make_world(),Ledger(y)
        s=physical(w)
        observed=rays(w,s,c)
        brains=[Actor(packet(i,0,s,observed,l,"INIT",("NONE",ZERO,ZERO))) for i in (0,1)]
        physics=ReferencePhysics()
        emit("mount",r=root,s=s,hx=raw(w),rays=observed,l=l.snapshot(),private=private_pair(brains))
        c["mounts"]+=2
        h=[brains[0].current._asdict()]
        for t in (1,2,3):
            w,l,observed,rows=tick(root,"prefix",t,w,l,brains,observed,c,physics)
            h.append((rows[0],brains[0].current._asdict()))
            c["prefix_steps"]+=1
        history[root]=h
        cut[root]=brains[0].current
        base_world=w.model_dump_json()
        base_ledger=l.snapshot()
        base_private=deepcopy(private_pair(brains))
        assert base_ledger["loan"]==0 and all(l.alive(i) for i in (0,1))
        emit("cut",r=root,t=3,s=physical(w),hx=raw(w),rays=observed,l=base_ledger,private=base_private)
        for mode in MODES:
            w2,l2,actors=w.model_copy(deep=True),deepcopy(l),deepcopy(brains)
            assert w2.model_dump_json()==base_world and l2.snapshot()==base_ledger
            assert private_pair(actors)==base_private
            actors[0].branch(mode)
            assert actors[0].current==brains[0].current and actors[1].private()==base_private[1]
            rad=observed
            emit("branch_mount",r=root,m=mode,t=3,s=physical(w2),l=l2.snapshot(),
                 private=private_pair(actors),copied_current=True,new_rays=0)
            c["branch_copied_packets"]+=2
            path=[]
            for t in range(4,9):
                w2,l2,rad,rows=tick(root,mode,t,w2,l2,actors,rad,c,ReferencePhysics())
                if t==4:
                    first[root,mode]=rows[0]
                c["continuation_steps"]+=1
                path.append(l2.reserve[0])
            a_paths[root,mode]=path
            finals[root,mode]=l2.snapshot()
            emit("close",r=root,m=mode,alive=[l2.alive(i) for i in (0,1)],a_path=path,
                 l=finals[root,mode],private=private_pair(actors))
            assert w.model_dump_json()==base_world and l.snapshot()==base_ledger and private_pair(brains)==base_private
    # Full prospective matrix checked after all nine actual continuations.
    success=[(7,4),(6,3),(5,2),(4,1),(3,0)]
    direct=[(9,2),(8,1),(4,2),(3,1),(2,0)]
    failed=[(9,2),(7,1),(6,0),(2,1),(1,0)]
    expected_paths={("W","retain"):success,("W","reset"):direct,("W","always"):success,
        ("R","retain"):direct,("R","reset"):direct,("R","always"):failed,
        ("N","retain"):failed,("N","reset"):direct,("N","always"):failed}
    expected={}
    for k,p in expected_paths.items():
        r,m=k
        success_peer=(r=="W" and m!="reset")
        b=(4,2) if success_peer else (2,{"W":4,"R":0,"N":1}[r])
        expected[k]=dict(reserve=[p[-1],b],body=[(1,1)]*2,corpse=[ZERO]*2,
            death=[None,None],depot=(0,2) if success_peer else (3,0),
            spent=(18 if p==failed else 17,{"W":16,"R":20,"N":19}[r]),loan=0,total=(26,22))
    totals={m:sum(finals[r,m]["reserve"][0][0] for r,_ in PANEL) for m in MODES}
    nominal_counts={"mounts":6,"steps":54,"prefix_steps":9,"continuation_steps":45,
        "actual_rays":114,"precommits":108,"live_receipts":108,"branch_copied_packets":18,
        "A_H":30,"A_UNIT":3,"A_REPAY":2,"A_BULK":5,"A_M":7,"A_C2":7,"B_physical_H":54,
        "UNIT_match":2,"UNIT_denied":1,"REPAY_match":2,"REPAY_denied":0,
        "BULK_match":2,"BULK_denied":3,"t4_no_A_request":4,
        "peer_matches":6,"A_to_B_X":6,"B_to_A_X":2,"A_to_B_Y":2,"B_to_A_Y":6,
        "depot_exchanges":7,"depot_X":21,"depot_Y":14,"move":7,"travel_q":28,"fee":5,
        "upkeep":108,"upkeep_denied":0,"expiry":0}
    c["actual_spent_X"]=c["upkeep"]+c["move"]+c["fee"]
    c["actual_spent_Y"]=c["upkeep"]
    gates=dict(paths=a_paths==expected_paths,ends=finals==expected,
               counts=all(c[k]==v for k,v in nominal_counts.items()),
               same_current=cut["W"]==cut["R"]==cut["N"],
               matched_history=history["W"]==history["N"] and history["W"]!=history["R"],
               retained_twin=first["W","retain"]==first["N","retain"],
               totals=totals==dict(retain=6,reset=6,always=5),
               spent=(c["actual_spent_X"],c["actual_spent_Y"])==(120,108))
    assert "torch" not in sys.modules
    emit("summary",counts=dict(c),gates=gates,totals=totals,
         survivor_counts={m:sum(all(d is None for d in finals[r,m]["death"]) for r,_ in PANEL) for m in MODES},
         result="COMPATIBLE_WITH_PREREG" if all(gates.values()) else "MISMATCH_RETAIN")
    assert all(gates.values())
