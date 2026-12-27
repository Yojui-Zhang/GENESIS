"""E60 research-only two real material cells and local occlusion custody."""
from hashlib import sha256
import json
import math
from typing import NamedTuple

import numpy as np
from genesis_lite.world.autonomy import AgentState
from genesis_lite.world.contracts import Definition, Environment, Keyframe, Object, Part, World
from genesis_lite.world.geometry import ReferenceGeometry
from genesis_lite.world.physics import ReferencePhysics
from genesis_lite.world.render import ReferenceRenderer
from genesis_lite.world.timeline import digest

Q=1/64
DT=1/32
HALF=(8*Q,)*3
ZERO=(0.,0.,0.)
IDS=("A","D","B","C","W")
AI,DI,BI,CI,WI=0,1,2,3,4
MATERIALS=("D","C")
INITIAL_STOCK=(1,2)
RAY_RANGE=64*Q
EPS=1e-5
OFFSETS=(-8,0,8)
A_GOAL=19
HORIZON=26
COMMANDS={"H":ZERO,"X+":(2.,0.,0.),"X-":(-2.,0.,0.),"Y+":(0.,2.,0.),"COLLECT_ONE":ZERO}
CASES=("EAST","WEST")
RAW_CAP=448976
ROW_CAP=8192
RETURN_BOUND=4096
FINAL_RESERVE=8192
raw_bytes=0


def canon(row):
    return json.dumps(row,sort_keys=True,separators=(",",":"),ensure_ascii=True,
                      allow_nan=False).encode("ascii")


def h(row):
    return sha256(canon(row)).hexdigest()


def emit(row,limit=ROW_CAP):
    global raw_bytes
    data=canon(row)
    n=len(data)+1
    assert n<=limit and raw_bytes+n<=RAW_CAP
    raw_bytes+=n
    print(data.decode("ascii"),flush=True)


def stop(kind,**details):
    emit(dict(kind=kind,**details),FINAL_RESERVE)
    raise RuntimeError(kind)


def reserve(n,**details):
    if raw_bytes+n+FINAL_RESERVE>RAW_CAP:
        stop("RESOURCE_CENSOR",raw_before=raw_bytes,required_bound=n,**details)


def emit_bounded(row,**details):
    n=len(canon(row))+1
    assert n<=ROW_CAP
    reserve(n,**details)
    emit(row)


def value(w):
    return w.model_dump(mode="json")


def whash(w):
    return digest(value(w))


def hexv(seq):
    return tuple(float(x).hex() for x in seq)


def unpack(seq):
    return tuple(float.fromhex(x) for x in seq)


def raw(w):
    return tuple(hexv((*o.position,*o.velocity)) for o in w.objects)


class AOwn(NamedTuple):
    tick:int
    pv:tuple
    origin_x:str
    goal_sign:int
    displacement_goal_q:int
    previous:str


class BOwn(NamedTuple):
    tick:int
    pv:tuple
    acquire_goal:int
    inventory:int
    rays:tuple  # each (offset_q, finite float.hex | NO_RETURN)
    local_status:str
    local_stock:int | None
    local_material:str | None
    previous:str
    grant:int


class Ledger(NamedTuple):
    tick:int
    world_sha256:str
    remaining:tuple
    inventory:int
    consumed:tuple  # (unique source ID, actual debited material ID)


class Collect(NamedTuple):
    owner:str
    material:str | None
    action:str
    source_tick:int
    world_sha256:str
    ledger_sha256:str
    own_sha256:str
    source_id:str


class Choice(NamedTuple):
    action:str | None
    reason:str


def own_data(p):
    return p._asdict()


def receipt_data(p):
    # Actual own pv losslessly rejoins exact native raw row by fixed owner index.
    d=own_data(p)
    del d["pv"]
    return d


def snapshot(l):
    assert type(l) is Ledger and len(l.remaining)==2
    assert all(type(x) is int and x>=0 for x in l.remaining)
    assert type(l.inventory) is int and l.inventory>=0
    assert sum(l.remaining)+l.inventory==sum(INITIAL_STOCK)==3
    assert len(l.consumed)==l.inventory
    assert all(len(sid)==64 and material in MATERIALS for sid,material in l.consumed)
    assert len({sid for sid,material in l.consumed})==len(l.consumed)
    debits=tuple(sum(material==m for sid,material in l.consumed) for m in MATERIALS)
    assert tuple(l.remaining[i]+debits[i] for i in range(2))==INITIAL_STOCK
    assert 0<=l.tick<=HORIZON and len(l.world_sha256)==64
    return dict(materials=MATERIALS,owner="B",tick=l.tick,world_sha256=l.world_sha256,total=3,
                remaining=l.remaining,accepted_debits=debits,inventory=l.inventory,consumed=l.consumed)


def ledger_hash(l):
    return h(snapshot(l))


def make_world():
    coords=((-34,0),(0,0),(2,-80),(2,24),(36,0))
    return World(definitions={"box":Definition(parts=[Part(id="body",primitive="box",half=HALF)])},
        objects=[Object(id=name,kind="box",position=(x*Q,y*Q,1.),velocity=ZERO,
                        mass=1,restitution=0,dynamic=i!=WI,drive_acceleration=64,
                        agent=AgentState(mode="idle") if i in (AI,BI) else None)
                 for i,(name,(x,y)) in enumerate(zip(IDS,coords,strict=True))],
        dt=DT,environment=Environment(gravity=ZERO,ground_enabled=False))


def admit(w):
    assert w.version==2 and w.dt==DT and w.environment.gravity==ZERO and not w.environment.ground_enabled
    assert tuple(w.definitions)==("box",) and tuple(o.id for o in w.objects)==IDS
    d=w.definitions["box"]
    assert len(d.parts)==1 and not d.joints and not d.emotion_motors
    p=d.parts[0]
    assert p.id=="body" and p.primitive=="box" and p.visible and p.collision and p.half==HALF
    assert p.offset==p.rotation==ZERO and p.joint is p.mesh is p.sdf is None
    for i,o in enumerate(w.objects):
        assert o.kind=="box" and o.dynamic==(i!=WI) and o.mass==1 and o.restitution==0
        assert o.position[2]==1 and o.velocity[2]==0 and o.scale==(1.,)*3
        assert o.rotation==o.angular_velocity==ZERO and not o.motion_loop and not o.motors
        assert o.drive_acceleration==64 and not o.part_materials and not o.morph_weights
        assert all(math.isfinite(float(v)) for v in (*o.position,*o.velocity))
        assert all(abs(float(v))<=2 for v in (*o.position[:2],*o.velocity[:2]))
        if i in (AI,BI):
            assert o.agent is not None and o.agent.mode=="idle" and not o.agent.memory
            assert o.agent.decisions==0 and o.agent.distance==0
            if o.motion:
                track,=o.motion
                assert track.time==0 and not track.targets and track.velocity in COMMANDS.values()
                assert o.motion_start/DT in range(HORIZON)
        else:
            assert o.agent is None and not o.motion and o.motion_start==0
    assert w.objects[WI].position==(36*Q,0.,1.) and w.objects[WI].velocity==ZERO


def signed_gap(a,b):
    return max(abs(a.position[j]-b.position[j])-2*HALF[j] for j in (0,1))


def swept_gap(a0,a1,b0,b1):
    gaps=[]
    for j in (0,1):
        alo=min(a0.position[j],a1.position[j])-HALF[j]
        ahi=max(a0.position[j],a1.position[j])+HALF[j]
        blo=min(b0.position[j],b1.position[j])-HALF[j]
        bhi=max(b0.position[j],b1.position[j])+HALF[j]
        gaps.append(max(blo-ahi,alo-bhi))
    return max(gaps)


PAIR_ORDER=tuple((i,j) for i in range(len(IDS)) for j in range(i+1,len(IDS)))


def geometry_gaps(w):
    return tuple(float(signed_gap(w.objects[i],w.objects[j])).hex() for i,j in PAIR_ORDER)


def actual_rays(w):
    """Actual +Y bounded nearest intersections, evaluator nearest IDs separate."""
    before=whash(w)
    origin=np.asarray(w.objects[BI].position,dtype=float)
    geo=ReferenceGeometry()
    surfaces=[]
    for i,o in enumerate(w.objects):
        if i==BI:
            continue
        s,=geo.surfaces(o,w.definitions[o.kind])
        assert s.primitive=="box" and s.visible and s.collision
        assert np.isfinite(s.center).all() and np.isfinite(s.half).all() and (s.half>0).all()
        surfaces.append((o.id,s))
    evaluator=[]
    for offset in OFFSETS:
        point=origin.copy()
        point[0]+=offset*Q
        distances=[]
        for name,s in surfaces:
            assert not (np.abs((point-s.center)@s.rotation)<=s.half+EPS).all()
            t,_,_=ReferenceRenderer.hit(s,point,np.array([[0.,1.,0.]],dtype=float))
            d=float(t[0])
            assert not math.isnan(d) and d>EPS
            distances.append((name,d))
        nearest=min(d for name,d in distances)
        if nearest<=RAY_RANGE:
            ids=tuple(name for name,d in distances if d==nearest)
            assert ids
            reading=float(nearest).hex()
        else:
            # Bounded no-return: no identity/metric beyond the admitted range.
            ids=()
            reading="NO_RETURN"
        evaluator.append((offset,reading,ids,len(ids)>1))
    assert whash(w)==before
    return tuple(evaluator)


def reach(w,rays):
    """Evaluator actual source. No fixed y/site or stock/identity inference from edges."""
    assert tuple(x[0] for x in rays)==OFFSETS
    _,reading,ids,tie=rays[1]
    b=w.objects[BI]
    assert b.id=="B"
    b_rest=b.velocity==ZERO
    unique_material=len(ids)==1 and ids[0] in MATERIALS and not tie and reading!="NO_RETURN"
    candidate=ids[0] if unique_material else None
    distance_ok=reading!="NO_RETURN" and 8*Q<float.fromhex(reading)<=12*Q
    gap=None
    material_rest=False
    if candidate is not None:
        target=w.objects[IDS.index(candidate)]
        assert target.id==candidate
        gap=signed_gap(b,target)
        material_rest=target.velocity==ZERO
    local=b_rest and unique_material and distance_ok and material_rest and gap is not None and gap>0
    return dict(B_rest=b_rest,unique_center_material=unique_material,center_material=candidate,
                material_rest=material_rest,center_distance_ok=distance_ok,center_reading=reading,
                positive_gap=gap is not None and gap>0,gap_hex=None if gap is None else float(gap).hex(),
                eligible=bool(local),authorized_material=candidate if local else None)


def packet_a(w,t,sign,previous):
    return AOwn(t,raw(w)[AI],(-34*Q).hex(),sign,A_GOAL,previous)


def packet_b(w,l,rays,local,previous,grant):
    assert l.tick>=0 and l.world_sha256==whash(w)
    material=local["authorized_material"]
    if not local["eligible"]:
        assert material is None
        status,stock="UNAVAILABLE",None
    else:
        assert material in MATERIALS
        stock=l.remaining[MATERIALS.index(material)]
        status="EMPTY" if stock==0 else "AVAILABLE"
    return BOwn(l.tick,raw(w)[BI],2,l.inventory,
                tuple((offset,reading) for offset,reading,ids,tie in rays),
                status,stock,material,previous,grant)


def a_goal(p):
    assert type(p) is AOwn and p.goal_sign in (-1,1) and p.displacement_goal_q==A_GOAL
    return p.goal_sign*(unpack(p.pv)[0]-float.fromhex(p.origin_x))>=p.displacement_goal_q*Q


def a_rest_goal(p):
    return a_goal(p) and unpack(p.pv)[3:]==ZERO


def select_a(p):
    return "H" if a_goal(p) else ("X+" if p.goal_sign==1 else "X-")


def width_clear(p):
    assert tuple(x[0] for x in p.rays)==OFFSETS
    return all(reading=="NO_RETURN" or 12*Q<float.fromhex(reading)<=RAY_RANGE
               for offset,reading in p.rays)


def select_b(p):
    """Own current receipt and own prior command only; no assigned y or remote cell data."""
    assert type(p) is BOwn and p.acquire_goal==2
    x,y,z,vx,vy,vz=unpack(p.pv)
    assert z==1 and vx==vz==0 and vy in (0.,2.)
    assert p.local_status in ("UNAVAILABLE","EMPTY","AVAILABLE")
    assert (p.local_status=="UNAVAILABLE" and p.local_stock is None and p.local_material is None or
            p.local_status=="EMPTY" and p.local_stock==0 and type(p.local_material) is str or
            p.local_status=="AVAILABLE" and type(p.local_stock) is int and p.local_stock>0
            and type(p.local_material) is str)
    if p.inventory>=p.acquire_goal:
        return Choice(None,"SATISFIED")
    if p.previous in ("INIT","Y+"):
        if width_clear(p):
            return Choice("Y+","OWN_LOCAL_LANE_CLEAR")
        if vy!=0:
            return Choice("H","BRAKE_AT_ACTUAL_WIDTH_LIMIT")
        # At a real stationary local width limit, only current legit access
        # supports a collection; no additional forced hold or new path.
    assert vy==0
    if p.local_status=="AVAILABLE":
        return Choice("COLLECT_ONE","OWN_FRESH_LOCAL_AVAILABLE")
    return Choice(None,"LOCAL_UNAVAILABLE" if p.local_status=="UNAVAILABLE" else "LOCAL_EMPTY")


def source(l,b,requested=None):
    # requested override exists solely for explicitly labelled non-policy wrong-ID probe.
    material=b.local_material if requested is None else requested
    fields=dict(owner="B",material=material,action="COLLECT_ONE",source_tick=l.tick,
                world_sha256=l.world_sha256,ledger_sha256=ledger_hash(l),own_sha256=h(own_data(b)))
    return Collect(**fields,source_id=h(fields))


def check_collect(proposal,l,b,local):
    """Authority only. Integrity+freshness first, then actual local identity, then stock."""
    assert type(proposal) is Collect
    fields=proposal._asdict()
    sid=fields.pop("source_id")
    if sid!=h(fields) or proposal.owner!="B" or proposal.action!="COLLECT_ONE":
        return "INVALID_SOURCE"
    # Compare actual source fields EXCLUDING requested material; otherwise an
    # exact current wrong-ID probe would be misclassified as stale.
    if (proposal.source_tick!=l.tick or proposal.world_sha256!=l.world_sha256
            or proposal.ledger_sha256!=ledger_hash(l) or proposal.own_sha256!=h(own_data(b))):
        return "STALE_SOURCE"
    if any(sid==old for old,material in l.consumed):
        return "ALREADY_CONSUMED"
    if proposal.material!=b.local_material:
        return "WRONG_LOCAL_MATERIAL"
    if b.local_status=="UNAVAILABLE":
        assert b.local_stock is None and b.local_material is None and not local["eligible"]
        return "UNAVAILABLE"
    if not local["eligible"] or b.local_material!=local["authorized_material"] or b.local_material not in MATERIALS:
        return "INVALID_SOURCE"
    # Only the exact current authorized material's stock is looked up AFTER
    # wrong-local-ID rejection; integrity binding above covers whole ledger.
    stock=l.remaining[MATERIALS.index(b.local_material)]
    if b.local_status=="EMPTY":
        assert b.local_stock==stock==0
        return "NO_STOCK"
    if b.local_status!="AVAILABLE" or b.local_stock!=stock or stock<1:
        return "INVALID_SOURCE"
    if b.inventory>=b.acquire_goal:
        return "ALREADY_SATISFIED"
    assert b.inventory==l.inventory
    return "ACCEPT"


def tracks(w):
    data=value(w)["objects"]
    return tuple((IDS[i],data[i]["motion_start"],data[i]["motion"]) for i in (AI,BI))


def equal_except_pv(before,after):
    a,b=value(before),value(after)
    for x,y in zip(a["objects"],b["objects"],strict=True):
        x["position"],x["velocity"]=y["position"],y["velocity"]
    return a==b


class Trial:
    """Actual native evaluator, separate immutable two-cell finite ledger."""
    def __init__(self,root):
        self.case=root
        self.sign=1 if root=="EAST" else -1
        self.physics=ReferencePhysics()
        self.w=make_world()
        self.tick=0
        self.serial=0
        self.status=None
        self.travel_a=0.
        self.travel_b=0.
        self.ray_count=0
        self.gate_materials=None
        self.initial_c=raw(self.w)[CI]
        self.accepted=[]
        self.diagnostics=[]
        admit(self.w)
        self.l=Ledger(0,whash(self.w),INITIAL_STOCK,0,())
        snapshot(self.l)
        self.rays=actual_rays(self.w)
        self.ray_count+=3
        self.local=reach(self.w,self.rays)
        self.a=packet_a(self.w,0,self.sign,"INIT")
        self.b=packet_b(self.w,self.l,self.rays,self.local,"INIT",0)
        self.prefix=[self.prefix_record()]
        emit_bounded(dict(kind="mount",case=self.case,tick=0,world=value(self.w),raw=raw(self.w),
                          world_sha256=whash(self.w),ledger=snapshot(self.l),ledger_sha256=ledger_hash(self.l),
                          A=own_data(self.a),B=own_data(self.b),evaluator_rays=self.rays,
                          physical_reach=self.local,geometry_gaps=geometry_gaps(self.w)),case=self.case,tick=0)

    def prefix_record(self):
        return (raw(self.w),canon(own_data(self.a)),canon(own_data(self.b)),canon(self.rays),
                whash(self.w),self.l.remaining,self.l.inventory)

    def verify_current(self):
        assert self.tick==self.serial==self.l.tick==self.a.tick==self.b.tick
        assert self.l.world_sha256==whash(self.w)
        snapshot(self.l)
        assert self.a==packet_a(self.w,self.tick,self.sign,self.a.previous)
        assert self.local==reach(self.w,self.rays)
        assert self.b==packet_b(self.w,self.l,self.rays,self.local,self.b.previous,self.b.grant)

    def diagnostic(self,proposal,expected):
        self.verify_current()
        before=(self.serial,self.tick,whash(self.w),ledger_hash(self.l),h(own_data(self.b)),
                self.l.remaining,self.l.inventory)
        reason=check_collect(proposal,self.l,self.b,self.local)
        after=(self.serial,self.tick,whash(self.w),ledger_hash(self.l),h(own_data(self.b)),
               self.l.remaining,self.l.inventory)
        row=dict(kind="diagnostic",case=self.case,policy=False,proposal=proposal._asdict(),
                 expected=expected,rejection=reason,
                 source_already_consumed=any(proposal.source_id==sid for sid,material in self.l.consumed),
                 before=before,after=after,unchanged=before==after,no_native_step=True,
                 current_local_material=self.b.local_material,current_local_status=self.b.local_status,
                 current_source=source(self.l,self.b)._asdict())
        emit_bounded(row,case=self.case,tick=self.tick,phase="DIAGNOSTIC")
        if reason!=expected or before!=after:
            stop("INVALID_DIAGNOSTIC",case=self.case,tick=self.tick)
        self.diagnostics.append(reason)

    def invalid_return(self,result,req,before,reason,extra=None):
        emit(dict(kind="invalid_native_return",case=self.case,tick=self.tick+1,source_sha256=before,
                  request_sha256=req,returned_sha256=whash(result),raw=raw(result),
                  old_ledger=snapshot(self.l),old_ledger_sha256=ledger_hash(self.l),
                  no_grant=True,reason=reason,details=extra),RETURN_BOUND)
        stop("INVALID_RETURN",case=self.case,tick=self.tick+1,actual_step_retained=True,no_grant=True)

    def step(self,prefix):
        assert self.status is None and self.tick==self.serial and self.tick<HORIZON
        self.verify_current()
        w,l=self.w,self.l
        before=whash(w)
        a_action=select_a(self.a)
        b_choice=select_b(self.b)
        b_action=b_choice.action
        assert whash(w)==before and self.l is l
        if b_action is None:
            if prefix:
                stop("INVALID_PREFIX_EARLY_STOP",case=self.case,tick=self.tick,reason=b_choice.reason)
            return False
        proposal=None
        if b_action=="COLLECT_ONE":
            assert not prefix and a_action=="H" and a_rest_goal(self.a)
            proposal=source(l,self.b)
            verdict=check_collect(proposal,l,self.b,self.local)
            if verdict!="ACCEPT":
                stop("INVALID_COLLECT_PRECOMMIT",case=self.case,tick=self.tick,verdict=verdict)
        elif not prefix:
            stop("INVALID_SUFFIX_NONCOLLECT",case=self.case,tick=self.tick,command=b_action)
        request=w.model_copy(deep=True)
        for i,cmd in ((AI,a_action),(BI,b_action)):
            request.objects[i].motion=[Keyframe(time=0,velocity=COMMANDS[cmd])]
            request.objects[i].motion_start=self.tick*DT
        a,b=value(w),value(request)
        for i in (AI,BI):
            a["objects"][i]["motion"]=b["objects"][i]["motion"]
            a["objects"][i]["motion_start"]=b["objects"][i]["motion_start"]
        assert a==b and raw(w)==raw(request)
        req=whash(request)
        pre=dict(kind="precommit",case=self.case,tick=self.tick+1,phase="PREFIX" if prefix else "COLLECT",
                 source_sha256=before,request_sha256=req,ledger_sha256=ledger_hash(l),
                 old_ledger=snapshot(l),A_sha256=h(own_data(self.a)),B_sha256=h(own_data(self.b)),
                 A_action=a_action,B_choice=b_choice._asdict(),collect=None if proposal is None else proposal._asdict(),
                 accepted_tracks=tracks(request),pre_reach=self.local,time_hex=float(self.tick*DT).hex())
        npre=len(canon(pre))+1
        assert npre<=ROW_CAP
        reserve(npre+RETURN_BOUND,case=self.case,tick=self.tick+1,phase="PREFIX" if prefix else "COLLECT")
        emit(pre)
        self.serial+=1
        result=self.physics.step(request,self.tick*DT)
        after=whash(result)
        try:
            admit(result)
        except AssertionError:
            self.invalid_return(result,req,before,"NATIVE_ADMISSION")
        a_old,b_old=w.objects[AI],w.objects[BI]
        a_new,b_new=result.objects[AI],result.objects[BI]
        b_v=COMMANDS[b_action]
        expected_b=tuple(b_old.position[j]+b_v[j]*DT for j in range(3))
        clear=tuple(float(swept_gap(b_old,b_new,w.objects[i],result.objects[i])).hex()
                    for i in range(len(IDS)) if i!=BI)
        da=sum(abs(a_new.position[j]-a_old.position[j]) for j in (0,1))/Q
        db=sum(abs(b_new.position[j]-b_old.position[j]) for j in (0,1))/Q
        materials=(raw(result)[DI],raw(result)[CI])
        checks=dict(native_source=result is not w and result is not request and whash(w)==before
                    and whash(request)==req and equal_except_pv(request,result),
                    B_unimpeded=b_new.position==expected_b and b_new.velocity==b_v,
                    B_swept_clear=all(float.fromhex(x)>0 for x in clear),
                    B_travel=db==(4 if b_action=="Y+" else 0),
                    C_stationary_unchanged=materials[1]==self.initial_c,
                    materials_stable=self.gate_materials is None or materials==self.gate_materials,
                    old_ledger_unchanged=self.l is l)
        try:
            post_rays=actual_rays(result)
            post_local=reach(result,post_rays)
        except AssertionError:
            self.invalid_return(result,req,before,"INVALID_ACTUAL_RAY_ORIGIN_OR_RETURN",
                                dict(checks=checks,B_swept_gap_hex=clear))
        self.ray_count+=3
        grant=0
        consumed=l.consumed
        stocks=list(l.remaining)
        inventory=l.inventory
        if proposal is not None:
            checks["collect_revalidation"]=(check_collect(proposal,l,self.b,self.local)=="ACCEPT"
                                            and self.local["eligible"] and post_local["eligible"]
                                            and self.local["authorized_material"]==proposal.material
                                            and post_local["authorized_material"]==proposal.material
                                            and self.gate_materials==materials
                                            and (raw(w)[DI],raw(w)[CI])==materials
                                            and a_new.velocity==ZERO and a_new.position==a_old.position
                                            and b_new.position==b_old.position)
        if not all(checks.values()):
            self.invalid_return(result,req,before,"PHYSICAL_OR_AUTHORITY_CHECK",
                                dict(checks=checks,post_rays=post_rays,post_reach=post_local,
                                     B_swept_gap_hex=clear))
        event=None
        if proposal is not None:
            assert proposal.material in MATERIALS
            i=MATERIALS.index(proposal.material)
            assert stocks[i]>0
            stocks[i]-=1
            inventory+=1
            consumed+=((proposal.source_id,proposal.material),)
            grant=1
            event=dict(material=proposal.material,owner="B",source=proposal._asdict(),
                       debit=1,credit=1,remaining_before=l.remaining,remaining_after=tuple(stocks),
                       inventory_before=l.inventory,inventory_after=inventory,
                       other_cell_unchanged=stocks[1-i]==l.remaining[1-i],
                       consumed_once=sum(sid==proposal.source_id for sid,material in consumed)==1)
            assert event["other_cell_unchanged"] and event["consumed_once"]
        new_l=Ledger(self.tick+1,after,tuple(stocks),inventory,consumed)
        old_snap,new_snap=snapshot(l),snapshot(new_l)
        assert self.l is l and old_snap["total"]==new_snap["total"]==3
        fresh_a=packet_a(result,self.tick+1,self.sign,a_action)
        fresh_b=packet_b(result,new_l,post_rays,post_local,b_action,grant)
        ret=dict(kind="return",case=self.case,tick=self.tick+1,phase="PREFIX" if prefix else "COLLECT",
                 source_sha256=before,request_sha256=req,returned_sha256=after,raw=raw(result),
                 A_receipt=receipt_data(fresh_a),B_receipt=receipt_data(fresh_b),A_goal_rest=a_rest_goal(fresh_a),
                 B_swept_gap_hex=clear,geometry_gaps=geometry_gaps(result),evaluator_rays=post_rays,
                 post_reach=post_local,old_ledger_sha256=ledger_hash(l),ledger=new_snap,
                 ledger_sha256=ledger_hash(new_l),grant_event=event,checks=checks,
                 travel_delta_q_hex=(float(da).hex(),float(db).hex()))
        assert len(canon(ret))+1<=RETURN_BOUND
        self.w,self.l,self.tick=result,new_l,self.tick+1
        self.a,self.b,self.rays,self.local=fresh_a,fresh_b,post_rays,post_local
        self.travel_a+=da
        self.travel_b+=db
        if grant:
            self.accepted.append(proposal)
        if prefix:
            self.prefix.append(self.prefix_record())
        emit(ret,RETURN_BOUND)
        if grant and len(self.accepted)==1:
            # Exactly the old accepted source, then a fresh recomputed-ID wrong
            # material proposal. Both non-policy and must precede any next step.
            self.diagnostic(proposal,"STALE_SOURCE")
            assert self.b.local_material==proposal.material
            other=MATERIALS[1-MATERIALS.index(self.b.local_material)]
            self.diagnostic(source(self.l,self.b,requested=other),"WRONG_LOCAL_MATERIAL")
        return True

    def gate(self):
        self.verify_current()
        east=self.sign==1
        materials=(raw(self.w)[DI],raw(self.w)[CI])
        expected_d=(20*Q if east else 0.,0.,1.,0.,0.,0.)
        expected_c=(2*Q,24*Q,1.,0.,0.,0.)
        expected_b=(2*Q,4*Q if east else -20*Q,1.,0.,0.,0.)
        expected_material="C" if east else "D"
        expected_stock=2 if east else 1
        valid=(self.tick==self.serial==(22 if east else 16) and len(self.prefix)==self.tick+1
               and self.l.remaining==INITIAL_STOCK and self.l.inventory==0 and not self.l.consumed
               and a_rest_goal(self.a) and unpack(materials[0])==expected_d and unpack(materials[1])==expected_c
               and unpack(self.b.pv)==expected_b and self.b.previous=="H"
               and self.local["eligible"] and self.b.local_material==expected_material
               and self.b.local_status=="AVAILABLE" and self.b.local_stock==expected_stock
               and all(r[5]==INITIAL_STOCK and r[6]==0 for r in self.prefix)
               and all(json.loads(r[2])["local_status"]=="UNAVAILABLE"
                       and json.loads(r[2])["local_material"] is None
                       and json.loads(r[2])["local_stock"] is None for r in self.prefix[:-1]))
        self.gate_materials=materials
        return dict(case=self.case,tick=self.tick,valid=valid,world_sha256=whash(self.w),
                    ledger=snapshot(self.l),ledger_sha256=ledger_hash(self.l),
                    A=own_data(self.a),B=own_data(self.b),materials=materials,evaluator_rays=self.rays,
                    physical_reach=self.local)

    def close_row(self):
        return dict(kind="case_end",case=self.case,status=self.status,tick=self.tick,actual_steps=self.serial,
                    world_sha256=whash(self.w),ledger=snapshot(self.l),ledger_sha256=ledger_hash(self.l),
                    A=own_data(self.a),B=own_data(self.b),materials=(raw(self.w)[DI],raw(self.w)[CI]),
                    materials_stable=self.gate_materials==(raw(self.w)[DI],raw(self.w)[CI]),
                    physical_reach=self.local,evaluator_rays=self.rays,diagnostics=self.diagnostics,
                    grants=len(self.accepted),actual_rays=self.ray_count,
                    own_travel_q_hex=(float(self.travel_a).hex(),float(self.travel_b).hex()),
                    A_goal_rest=a_rest_goal(self.a))


def run():
    emit_bounded(dict(kind="law",q_hex=Q.hex(),dt_hex=DT.hex(),half_hex=hexv(HALF),ray_range_q=64,
                      ray_offsets_q=OFFSETS,ray_direction=(0,1,0),boundary_eps_hex=EPS.hex(),
                      owner_pv_binding={"A":AI,"B":BI},raw_order=IDS,
                      precommit_own_source="FULL_PACKET_FROM_PREVIOUS_SAME_CASE_MOUNT_OR_RETURN",
                      return_receipt_pv="REJOIN_EXACT_RAW_ROW_BY_OWNER_PV_BINDING",
                      geometry_pair_order=[(IDS[i],IDS[j]) for i,j in PAIR_ORDER],
                      B_swept_gap_order=[name for i,name in enumerate(IDS) if i!=BI],
                      native_contact="RECONSTRUCTED_AABB_NOT_IMPULSE_RECEIPT",
                      finite_cells=tuple(zip(MATERIALS,INITIAL_STOCK,strict=True)),
                      finite_tokens="RESEARCH_ONLY_ACTUAL_MATERIAL_D_C_B_INVENTORY_CONSERVED",
                      A_goal_q=A_GOAL,B_goal_tokens=2,B_task="OWN_LOCAL_WIDTH_APPROACH_NO_ASSIGNED_Y",
                      maximum_native_steps=52))
    trials=[Trial(root) for root in CASES]
    assert len({id(x.w) for x in trials})==len({id(x.physics) for x in trials})==2
    # Both live native approach/brake prefixes before ANY collect proposal.
    for t in trials:
        while t.tick<HORIZON:
            if t.b.previous=="H":
                break
            c=select_b(t.b)
            if c.action not in ("Y+","H"):
                stop("INVALID_PREFIX_POLICY",case=t.case,tick=t.tick,choice=c._asdict())
            assert t.step(prefix=True)
    gates=[t.gate() for t in trials]
    gate_ok=all(g["valid"] for g in gates)
    emit_bounded(dict(kind="prefix_gate",both_approaches_before_collect_proposals=True,
                      actual_steps=sum(t.serial for t in trials),gates=gates,valid=gate_ok))
    if not gate_ok:
        stop("INVALID_PREFIX_GATE",actual_steps=sum(t.serial for t in trials))
    for t in trials:
        while t.tick<HORIZON:
            choice=select_b(t.b)
            if choice.action is None:
                t.status=choice.reason
                if choice.reason=="LOCAL_EMPTY":
                    t.diagnostic(source(t.l,t.b),"NO_STOCK")
                elif choice.reason!="SATISFIED":
                    stop("INVALID_LOCAL_SUFFIX_STOP",case=t.case,tick=t.tick,reason=choice.reason)
                break
            assert choice.action=="COLLECT_ONE"
            assert t.step(prefix=False)
        if t.status is None:
            t.status="HORIZON_EXHAUSTION"
        emit_bounded(t.close_row(),case=t.case,tick=t.tick)
    counts=[t.serial for t in trials]
    ends=[(t.l.remaining,t.l.inventory,t.status) for t in trials]
    diag=[tuple(t.diagnostics) for t in trials]
    same_material=all(t.gate_materials==(raw(t.w)[DI],raw(t.w)[CI]) for t in trials)
    grants=sum(len(t.accepted) for t in trials)
    per_cell=tuple(sum(material==m for t in trials for sid,material in t.l.consumed) for m in MATERIALS)
    pattern=(counts==[24,17] and ends==[((1,0),2,"SATISFIED"),((0,2),1,"LOCAL_EMPTY")]
             and diag==[("STALE_SOURCE","WRONG_LOCAL_MATERIAL"),
                        ("STALE_SOURCE","WRONG_LOCAL_MATERIAL","NO_STOCK")]
             and grants==3 and per_cell==(1,2) and same_material
             and all(a_rest_goal(t.a) for t in trials) and [t.travel_b for t in trials]==[84,60])
    emit_bounded(dict(kind="summary",result="E60_OCCLUDED_MATERIAL_CUSTODY_COMPLETE_PENDING_EXTERNAL_AUDIT",
                      actual_resets=2,actual_steps=sum(counts),prefix_steps=sum(len(t.prefix)-1 for t in trials),
                      owner_precommits=2*sum(counts),fresh_owner_receipts=2*sum(counts),
                      actual_rays=sum(t.ray_count for t in trials),actual_grants=grants,per_cell_actual_grants=per_cell,
                      stale_rejections=sum(x.count("STALE_SOURCE") for x in diag),
                      wrong_local_material_rejections=sum(x.count("WRONG_LOCAL_MATERIAL") for x in diag),
                      no_stock_rejections=sum(x.count("NO_STOCK") for x in diag),
                      all_prefix_gates=True,materials_stable=same_material,preregistered_pattern=pattern,
                      positive=bool(pattern),case_steps=counts,case_ends=ends,case_diagnostics=diag,
                      same_information_baseline="IDENTICAL_DIRECT_FRESH_LOCAL_RULE",algorithm_adoption=False,
                      learning=False,formal_authority=False,global_impossibility=False,unchosen_native="NOT_RUN"))
