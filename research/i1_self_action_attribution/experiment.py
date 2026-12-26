"""SAA01 bounded actual source attribution and subsequent acquisition."""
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
from ledger import Ledger
from policy import Actor, FAR, GOALS, HOME, HORIZON, LOCAL, MODES, Own, REST, TARGET

DT=1/32
HALF=(1/8,)*3
ZERO=(0.,0.,0.)
PANEL=(("L",32),("H",64),("F",64))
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


def world_for(cap):
    return World(definitions={"box":Definition(parts=[Part(id="body",primitive="box",half=HALF)])},
                 objects=[Object(id=i,kind="box",position=(x/64,0.,1.),mass=1,restitution=0,
                                 drive_acceleration=drive,agent=AgentState(mode="idle"))
                          for i,x,drive in (("C",0,cap),("P",-20,64))],
                 dt=DT,environment=Environment(gravity=ZERO,ground_enabled=False))


def physical(w):
    assert w.version==2 and w.dt==DT and w.environment.gravity==ZERO and not w.environment.ground_enabled
    assert tuple(w.definitions)==("box",) and tuple(o.id for o in w.objects)==("C","P")
    d=w.definitions["box"]
    assert len(d.parts)==1 and not d.joints and not d.emotion_motors
    p=d.parts[0]
    assert p.id=="body" and p.primitive=="box" and p.visible and p.collision and p.half==HALF
    assert p.offset==p.rotation==ZERO and p.joint is None and p.mesh is None and p.sdf is None
    poses,velocities,bounds,drives=[],[],[],[]
    for i,o in enumerate(w.objects):
        assert o.kind=="box" and o.dynamic and o.mass==1 and o.restitution==0
        assert o.rotation==o.angular_velocity==ZERO and o.scale==(1.,)*3
        assert o.position[2]==1 and o.velocity[2]==0
        assert o.agent is not None and o.agent.mode=="idle" and not o.agent.memory
        assert o.drive_acceleration in ((32,64) if i==0 else (64,)) and not o.motion_loop
        assert not o.motors and not o.part_materials and not o.morph_weights
        surf,=ReferenceGeometry().surfaces(o,d)
        assert surf.visible and surf.collision and surf.primitive=="box"
        lo,hi=surf.bounds()
        poses.append(tuple(map(q64,o.position)))
        velocities.append(tuple(map(q64,o.velocity)))
        bounds.append((tuple(map(q64,lo)),tuple(map(q64,hi))))
        drives.append(int(o.drive_acceleration))
    gap=bounds[0][0][0]-bounds[1][1][0]
    assert gap>=0
    assert 0<=poses[0][0]<=6 and poses[0][1] in (0,2)
    assert poses[1][0] in (-20,-16,-14) and poses[1][1]==0
    assert all(sum(abs(v) for v in vel)<=128 and sum(v!=0 for v in vel)<=1 for vel in velocities)
    return dict(poses=tuple(poses),velocities=tuple(velocities),bounds=tuple(bounds),gap=gap,
                drives=tuple(drives))


def actual_rays(w,s,c):
    records=[]
    for i in (0,1):
        o,target=w.objects[i],w.objects[1-i]
        surf,=ReferenceGeometry().surfaces(target,w.definitions[target.kind])
        origin=np.asarray(o.position,float)
        assert not (np.abs((origin-surf.center) @ surf.rotation)<=surf.half+1e-5).all()
        raw,_,_=ReferenceRenderer.hit(surf,origin,np.array([[-1. if i==0 else 1.,0.,0.]]))
        distance=float(raw[0])
        assert 1e-5<distance<=1
        r=q64(distance)
        assert r-8==s["gap"]
        records.append((r,distance.hex()))
    c["rays"]+=2
    return tuple(records)


def raw(w):
    return tuple(tuple(float(v).hex() for v in (*o.position,*o.velocity)) for o in w.objects)


def own(i,t,state,rays,l,cmd,receipt):
    return Own("CP"[i],t,l.reserve[i],l.cargo if i==0 else 0,state["poses"][i],
               state["velocities"][i],rays[i][0],cmd,*receipt)


def physical_step(physics,w,t,actions):
    source=w.model_dump_json()
    s=physical(w)
    request=w.model_copy(deep=True)
    predicted_poses,predicted_v=[],[]
    for i,(o,cmd) in enumerate(zip(request.objects,actions)):
        target=TARGET.get(cmd,REST)
        o.motion_start=(t-1)*DT
        o.motion=[Keyframe(time=0,velocity=tuple(float(v) for v in target))]
        goal=tuple(64*v for v in target)
        v0=s["velocities"][i]
        delta=tuple(a-b for a,b in zip(goal,v0))
        # The admitted command/return family is axis-aligned; exact integer clamp.
        assert sum(v!=0 for v in delta)<=1
        limit=s["drives"][i]*2
        v=tuple(b+max(-limit,min(limit,a)) for a,b in zip(delta,v0))
        assert all(a%32==0 for a in v)
        x=tuple(a+b//32 for a,b in zip(s["poses"][i],v))
        predicted_poses.append(x)
        predicted_v.append(v)
    free=(tuple(predicted_poses),tuple(predicted_v))
    penetration=predicted_poses[1][0]+16-predicted_poses[0][0]
    if penetration>0:
        # Single admitted equal-mass, zero-restitution x contact. This is an
        # independent hand check of the returned solver, not a state edit.
        assert t==7 and penetration==4 and actions==("H","XP2")
        assert free==(((0,0,64),(-12,0,64)),(REST,(128,0,0)))
        expected=(((2,0,64),(-14,0,64)),((64,0,0),(64,0,0)))
    else:
        expected=free
    result=physics.step(request,(t-1)*DT)
    assert w.model_dump_json()==source
    after=physical(result)
    assert (after["poses"],after["velocities"])==expected
    return result,after,free


def both_own(actors):
    return tuple(a.private() for a in actors)


def advance(root,mode,t,w,l,actors,observed,c,physics):
    s=physical(w)
    old_l=l.snapshot()
    chosen=[]
    decisions=[]
    for i,a in enumerate(actors):
        p=a.current
        assert p==own(i,t-1,s,observed,l,p.previous,(p.transfer,p.amount))
        cmd,f=a.propose()
        row=dict(p=p._asdict(),action=cmd,forecast=f)
        emit("precommit",r=root,m=mode,t=t,i=i,**row)
        chosen.append(cmd)
        decisions.append(row)
        c["precommits"]+=1
        c["C_"+cmd if i==0 else "P_"+cmd]+=1
    actions=tuple(chosen)
    effective=w
    if root=="F" and t==9:
        # Hidden capacity fault applies only after both actual proposals.
        # The parent world remains unmodified for subsequent independent branches.
        before=w.model_dump_json()
        effective=w.model_copy(deep=True)
        assert effective.objects[0].drive_acceleration==64
        effective.objects[0].drive_acceleration=32
        changed=physical(effective)
        assert changed["drives"]==(32,64)
        assert {k:v for k,v in s.items() if k!="drives"}=={k:v for k,v in changed.items() if k!="drives"}
        assert w.model_dump_json()==before
        emit("hidden_fault",r=root,m=mode,t=t,before=s["drives"],after=changed["drives"])
        c["faults"]+=1
    output,post,free=physical_step(physics,effective,t,actions)
    returned=actual_rays(output,post,c)
    rest=(s["poses"][0]==post["poses"][0] and s["velocities"][0]==post["velocities"][0]==REST)
    point=post["poses"][0]
    source_gate=rest and 2<=point[0]<=4 and point[1:]==(0,64)
    home_gate=rest and point==HOME
    depot_gates=(rest and point==LOCAL,rest and point==FAR)
    dx=tuple(sum(abs(a-b) for a,b in zip(x,y)) for x,y in zip(s["poses"],post["poses"]))
    emit("solver",r=root,m=mode,t=t,s=s,effective_drives=physical(effective)["drives"],
         free_expected=free,returned=post,hx=(raw(w),raw(output)),rays=(observed,returned),
         dx_q=dx,source_gate=source_gate,home_gate=home_gate,depot_gates=depot_gates)
    c["steps"]+=1
    l2,events,reports=l.tick(t,actions,dx,source_gate,home_gate,depot_gates)
    assert l.snapshot()==old_l
    w,l=output,l2
    packets=[own(i,t,post,returned,l,actions[i],reports[i]) for i in (0,1)]
    emit("commit",r=root,m=mode,t=t,old=old_l,events=events,l=l.snapshot(),
         p=[p._asdict() for p in packets])
    if t==9:
        projected=decisions[0]["forecast"]["projection"]["first_displacement_q"]
        actual=sum(abs(b-a) for a,b in zip(decisions[0]["p"]["pose"],packets[0].pose))
        error=actual-projected
        emit("own_projection_check",r=root,m=mode,t=t,projected_q=projected,actual_q=actual,error_q=error)
        c["first_projection_match"]+=int(error==0)
        c["first_projection_miss"]+=int(error!=0)
    for i,p in enumerate(packets):
        actors[i].consume(p)
        c["fresh_receipts"]+=1
    # These are actual derived private states, not evaluator causal labels.
    emit("private_after",r=root,m=mode,t=t,private=both_own(actors))
    for ev in events:
        k=ev["k"]
        c[k]+=1
        if k=="motion":
            c["motion_cost"]+=ev["cost"]
            c["motion_q"]+=ev["actual_dx_q"]
        elif k=="passive_displacement":
            c["passive_q"]+=ev["actual_dx_q"]
        elif k in ("pickup","delivery","grant"):
            c[k+"_amount"]+=ev["amount"]
            c[k+"_denied"]+=int(ev["outcome"]=="DENIED")
            if k=="grant" and ev["amount"]:
                c["grant_"+ev["station"]]+=1
    return w,l,returned,decisions


def run():
    c=Counter()
    history={}
    cut={}
    finals={}
    paths={}
    first={}
    emit("law",goals=GOALS,dt_hex=DT.hex(),half=HALF,mass=1,gravity=ZERO,ground=False,
         horizon=HORIZON,total=57,own_motion_cost=2,upkeep=1,home=HOME,
         source_x_q=(2,4),local=LOCAL,far=FAR)
    for root,cap in PANEL:
        w,l=world_for(cap),Ledger()
        s=physical(w)
        observed=actual_rays(w,s,c)
        actors=[Actor(own(i,0,s,observed,l,"INIT",("NONE",0))) for i in (0,1)]
        physics=ReferencePhysics()
        emit("mount",r=root,s=s,hx=raw(w),rays=observed,l=l.snapshot(),private=both_own(actors))
        c["mounts"]+=2
        h=[actors[0].current._asdict()]
        for t in range(1,9):
            w,l,observed,rows=advance(root,"prefix",t,w,l,actors,observed,c,physics)
            h.append((rows[0],deepcopy(actors[0].private())))
            c["prefix_steps"]+=1
        cut[root]=actors[0].current
        history[root]=h
        base_w=w.model_dump_json()
        base_l=l.snapshot()
        base_actors=deepcopy(both_own(actors))
        assert l.reserve==[14,8] and l.cargo==l.source==0 and l.spent==24 and l.delivered
        assert physical(w)["poses"]==((2,0,64),(-14,0,64)) and physical(w)["velocities"]==(REST,REST)
        assert actors[0].qualified["value"]==cap//16 and actors[0].latest==2
        emit("cut",r=root,t=8,s=physical(w),hx=raw(w),rays=observed,l=base_l,private=base_actors)
        for mode in MODES:
            w2,l2,brains=w.model_copy(deep=True),deepcopy(l),deepcopy(actors)
            assert w2.model_dump_json()==base_w and l2.snapshot()==base_l and both_own(brains)==base_actors
            brains[0].branch(mode)
            assert brains[0].current==actors[0].current and brains[1].private()==base_actors[1]
            rad=observed
            emit("branch_mount",r=root,m=mode,t=8,l=l2.snapshot(),s=physical(w2),
                 private=both_own(brains),new_rays=0,copied_current=True)
            c["copied_packets"]+=2
            path=[]
            for t in range(9,14):
                w2,l2,rad,rows=advance(root,mode,t,w2,l2,brains,rad,c,ReferencePhysics())
                if t==9:
                    first[root,mode]=rows[0]
                c["continuation_steps"]+=1
                path.append(l2.reserve[0])
            finals[root,mode]=l2.snapshot()
            paths[root,mode]=path
            emit("close",r=root,m=mode,l=finals[root,mode],path=path,
                 private=both_own(brains),s=physical(w2))
            assert w.model_dump_json()==base_w and l.snapshot()==base_l and both_own(actors)==base_actors
    direct=[11,10,12,11,10]
    high_far=[11,10,13,12,11]
    low_far=[11,8,7,10,9]
    expected={("L","retain"):direct,("L","reset"):direct,("L","far"):low_far,
              ("H","retain"):high_far,("H","reset"):direct,("H","far"):high_far,
              ("F","retain"):low_far,("F","reset"):direct,("F","far"):low_far}
    end_ok=True
    for k,path in expected.items():
        depots=[0,4] if path==direct else [3,0]
        acquired="LOCAL" if path==direct else "FAR"
        end_ok &= finals[k]==dict(reserve=[path[-1],3],body=[2,2],source=0,cargo=0,depots=depots,
                            spent=38 if path==low_far else 36,delivered=True,acquired=acquired,total=57)
    totals={m:sum(finals[r,m]["reserve"][0] for r,_ in PANEL) for m in MODES}
    target_counts=dict(mounts=6,steps=69,prefix_steps=24,continuation_steps=45,
        precommits=138,fresh_receipts=138,rays=144,copied_packets=18,faults=3,
        first_projection_match=7,first_projection_miss=2,
        motion=24,motion_cost=48,motion_q=66,passive_displacement=3,passive_q=6,
        pickup=3,pickup_amount=18,delivery=3,delivery_amount=18,grant=9,grant_LOCAL=4,grant_FAR=5,
        grant_amount=32,upkeep=138,pickup_denied=0,delivery_denied=0,grant_denied=0)
    gates=dict(paths=paths==expected,ends=bool(end_ok),
        counts=all(c[k]==v for k,v in target_counts.items()),
        same_current=cut["L"]==cut["H"]==cut["F"],
        legal_history_twins=history["H"]==history["F"] and history["H"]!=history["L"],
        first_twins=all(first["H",m]==first["F",m] for m in MODES),
        totals=totals==dict(retain=30,reset=30,far=29))
    assert "torch" not in sys.modules
    emit("summary",counts=dict(c),gates=gates,totals=totals,
         unique_spent=c["upkeep"]+c["motion_cost"],
         result="COMPATIBLE_WITH_PREREG" if all(gates.values()) else "MISMATCH_RETAIN")
    assert all(gates.values())
