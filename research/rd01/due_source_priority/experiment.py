"""E67 research-only actual due, physical source and terminal priority."""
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
IDS=("A","C","B","D")
AI,CI,BI,DI=0,1,2,3
OWNERS=("A","B")
OWNER_INDICES=(AI,BI)
MATERIALS=("C","D")
MATERIAL_INDICES=(CI,DI)
FORWARD=("NORTH","SOUTH")
CHANNELS=("WEST","NORTH")
RAY_RANGE=64*Q
EPS=1e-5
OFFSETS=(-8,0,8)
DIRS={"X+":(1.,0.,0.),"X-":(-1.,0.,0.),"Y+":(0.,1.,0.)}
COMMANDS={"H":ZERO,"Y+":(0.,2.,0.),"Y-":(0.,-2.,0.),"X-":(-2.,0.,0.),"COLLECT_ONE":ZERO}
HORIZON=5
CAP=2
CASES=(("NORTH_PAID","NORTH",1),("SOUTH_PAID","SOUTH",1),("SOUTH_MISSED","SOUTH",0))
RAW_CAP=448976
ROW_CAP=8192
RETURN_BOUND=8192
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


class Channel(NamedTuple):
    label:str
    direction:str
    rays:tuple  # own (offset_q, finite actual float.hex | NO_RETURN)
    local_status:str
    local_stock:int | None
    local_material:str | None


class Own(NamedTuple):
    owner:str
    tick:int
    pv:tuple
    forward:str
    alive:bool
    acquire_goal:int
    inventory:int
    channels:tuple
    previous:str
    outcome:str
    maintenance:str


class Ledger(NamedTuple):
    tick:int
    world_sha256:str
    initial_reserve:int
    remaining:tuple
    reserve:int
    spent:int
    retired:int | None
    paid:tuple
    missed:tuple
    adjudicated:tuple  # (source_id, owner, actual material, outcome, tick)


class Collect(NamedTuple):
    owner:str
    channel:str
    material:str | None
    action:str
    source_tick:int
    world_sha256:str
    ledger_sha256:str
    own_sha256:str
    source_id:str


class Choice(NamedTuple):
    action:str | None
    channel:str | None
    reason:str


def own_data(p):
    if p is None:return None
    d=p._asdict()
    if type(p) is Own:
        d["channels"]=tuple(c._asdict() for c in p.channels)
    return d


def receipt_data(p):
    if p is None:return None
    d=own_data(p)
    del d["pv"]
    return d


def snapshot(l):
    assert type(l) is Ledger and l.initial_reserve in (0,1)
    assert 0<=l.tick<=HORIZON and len(l.world_sha256)==64
    assert all(type(x) is int and x>=0 for x in (*l.remaining,l.reserve,l.spent))
    assert len(l.remaining)==2 and l.reserve<=CAP
    assert sum(l.remaining)+l.reserve+l.spent==2+l.initial_reserve
    assert l.paid in ((),(4,)) and l.missed in ((),(4,)) and not (l.paid and l.missed)
    assert len(l.paid)==l.spent and (l.retired is None)==(not l.missed)
    assert (l.tick>=4)==bool(l.paid or l.missed)
    assert l.retired in (None,4) and (not l.missed or l.reserve==0)
    assert all(len(sid)==64 and owner=="B" and m in MATERIALS and
               outcome in ("GRANTED","SOURCE_CHANGED_DURING_NATIVE","TERMINAL_DUE_SUPPRESSED")
               and 1<=tick<=l.tick for sid,owner,m,outcome,tick in l.adjudicated)
    assert len({r[0] for r in l.adjudicated})==len(l.adjudicated)
    debits=tuple(sum(r[2]==m and r[3]=="GRANTED" for r in l.adjudicated) for m in MATERIALS)
    assert tuple(l.remaining[i]+debits[i] for i in range(2))==(1,1)
    assert l.reserve==l.initial_reserve-l.spent+sum(debits)
    assert all(r[4]<l.retired or r[3]!="GRANTED" for r in l.adjudicated) if l.retired else True
    return dict(tick=l.tick,world_sha256=l.world_sha256,initial_reserve=l.initial_reserve,
                materials=MATERIALS,remaining=l.remaining,reserve=l.reserve,spent=l.spent,
                total=2+l.initial_reserve,cap=CAP,alive=l.retired is None,retired=l.retired,
                paid=l.paid,missed=l.missed,grant_debits=debits,adjudicated=l.adjudicated)

def ledger_hash(l):
    return h(snapshot(l))


def make_world():
    coords=((0,-21),(0,7),(28,0),(18,20))
    return World(definitions={"box":Definition(parts=[Part(id="body",primitive="box",half=HALF)])},
        objects=[Object(id=name,kind="box",position=(x*Q,y*Q,1.),velocity=ZERO,
                        mass=1,restitution=0,dynamic=True,drive_acceleration=64,
                        agent=AgentState(mode="idle") if i in OWNER_INDICES else None)
                 for i,(name,(x,y)) in enumerate(zip(IDS,coords,strict=True))],
        dt=DT,environment=Environment(gravity=ZERO,ground_enabled=False))


def admit(w,alive):
    assert w.version==2 and w.dt==DT and w.environment.gravity==ZERO and not w.environment.ground_enabled
    assert tuple(w.definitions)==("box",) and tuple(o.id for o in w.objects)==IDS
    d=w.definitions["box"]
    assert len(d.parts)==1 and not d.joints and not d.emotion_motors
    p=d.parts[0]
    assert p.id=="body" and p.primitive=="box" and p.visible and p.collision and p.half==HALF
    assert p.offset==p.rotation==ZERO and p.joint is p.mesh is p.sdf is None
    for i,o in enumerate(w.objects):
        assert o.kind=="box" and o.dynamic and o.mass==1 and o.restitution==0
        assert o.position[2]==1 and o.velocity[2]==0 and o.scale==(1.,)*3
        assert o.rotation==o.angular_velocity==ZERO and not o.motion_loop and not o.motors
        assert o.drive_acceleration==64 and not o.part_materials and not o.morph_weights
        assert all(math.isfinite(float(v)) for v in (*o.position,*o.velocity))
        assert all(abs(float(v))<=2 for v in (*o.position[:2],*o.velocity[:2]))
        if i==AI or (i==BI and alive):
            assert o.agent is not None and o.agent.mode=="idle" and not o.agent.memory
            assert o.agent.decisions==0 and o.agent.distance==0
            if o.motion:
                track,=o.motion
                assert track.time==0 and not track.targets and track.velocity in COMMANDS.values()
                assert o.motion_start/DT in range(HORIZON)
        else:
            assert o.agent is None and not o.motion and o.motion_start==0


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


def actual_rays(w,active_b):
    """B two channels x three actual width rays; identities evaluator only."""
    if not active_b:return ((),())
    before=whash(w)
    geo=ReferenceGeometry()
    surfaces=[]
    for o in w.objects:
        s,=geo.surfaces(o,w.definitions[o.kind])
        assert s.primitive=="box" and s.visible and s.collision
        assert np.isfinite(s.center).all() and np.isfinite(s.half).all() and (s.half>0).all()
        surfaces.append((o.id,s))
    all_rays=[]
    for i,idx in ((1,BI),):
        origin=np.asarray(w.objects[idx].position,dtype=float)
        owner=[]
        for label,direction in zip(CHANNELS,("X-","Y+"),strict=True):
            vector=np.array([DIRS[direction]],dtype=float)
            lateral=1 if direction[0]=="X" else 0
            band=[]
            for offset in OFFSETS:
                point=origin.copy()
                point[lateral]+=offset*Q
                distances=[]
                for name,s in surfaces:
                    if name==OWNERS[i]:
                        continue
                    assert not (np.abs((point-s.center)@s.rotation)<=s.half+EPS).all()
                    t,_,_=ReferenceRenderer.hit(s,point,vector)
                    d=float(t[0])
                    assert not math.isnan(d) and d>EPS
                    distances.append((name,d))
                nearest=min(d for name,d in distances)
                if nearest<=RAY_RANGE:
                    ids=tuple(name for name,d in distances if d==nearest)
                    assert ids
                    reading=float(nearest).hex()
                else:
                    ids=()
                    reading="NO_RETURN"
                band.append((offset,reading,ids,len(ids)>1))
            owner.append((label,direction,tuple(band)))
        all_rays.append(tuple(owner))
    assert whash(w)==before
    return ((),all_rays[0])


def reach(w,rays):
    """Each owner's actual legitimate center-only token; no edge/peer authority."""
    if not rays[1]:return ((),())
    all_reach=[]
    for i,idx in ((1,BI),):
        body=w.objects[idx]
        records=[]
        for label,direction,band in rays[i]:
            assert tuple(x[0] for x in band)==OFFSETS
            _,reading,ids,tie=band[1]
            unique=len(ids)==1 and ids[0] in MATERIALS and not tie and reading!="NO_RETURN"
            candidate=ids[0] if unique else None
            distance_ok=reading!="NO_RETURN" and 8*Q<float.fromhex(reading)<=12*Q
            gap=None
            material_rest=False
            if candidate is not None:
                target=w.objects[IDS.index(candidate)]
                assert target.id==candidate
                gap=signed_gap(body,target)
                material_rest=target.velocity==ZERO
            eligible=body.velocity==ZERO and unique and distance_ok and material_rest and gap is not None and gap>0
            records.append(dict(channel=label,direction=direction,owner_rest=body.velocity==ZERO,
                                unique_center_material=unique,center_material=candidate,
                                material_rest=material_rest,center_distance_ok=distance_ok,
                                center_reading=reading,positive_gap=gap is not None and gap>0,
                                gap_hex=None if gap is None else float(gap).hex(),eligible=bool(eligible),
                                authorized_material=candidate if eligible else None))
        all_reach.append(tuple(records))
    return ((),all_reach[0])


def packet(w,l,rays,local,i,previous,outcome,direction,maintenance="NO_DUE"):
    assert l.world_sha256==whash(w)
    if i==0:
        return AOwn("A",l.tick,raw(w)[AI],direction,14,previous,outcome)
    if not rays[1]:return None
    channels=[]
    for (label,direction,band),r in zip(rays[i],local[i],strict=True):
        assert r["channel"]==label and r["direction"]==direction
        material=r["authorized_material"]
        if not r["eligible"]:
            assert material is None
            status,stock="UNAVAILABLE",None
        else:
            assert material in MATERIALS
            stock=l.remaining[MATERIALS.index(material)]
            status="AVAILABLE" if stock>0 else "EMPTY"
        channels.append(Channel(label,direction,tuple((offset,reading) for offset,reading,ids,tie in band),
                                status,stock,material))
    return Own("B",l.tick,raw(w)[BI],"X-",l.retired is None,CAP,l.reserve,
               tuple(channels),previous,outcome,maintenance)


class AOwn(NamedTuple):
    owner:str
    tick:int
    pv:tuple
    direction:str
    displacement_goal_q:int
    previous:str
    outcome:str

def select_a(p):
    assert type(p) is AOwn and p.owner=="A" and p.direction in FORWARD
    y=unpack(p.pv)[1]
    sign=1 if p.direction=="NORTH" else -1
    if sign*(y+21*Q)>=p.displacement_goal_q*Q:
        return Choice("H",None,"OWN_DISPLACEMENT_GOAL_REACHED")
    return Choice("Y+" if sign==1 else "Y-",None,"OWN_DISPLACEMENT_TASK")

def select_b(p):
    assert type(p) is Own and p.owner=="B" and p.alive and p.acquire_goal==CAP
    assert 0<=p.inventory<=CAP and tuple(c.label for c in p.channels)==CHANNELS
    if p.inventory==CAP:
        return Choice("H",None,"OWN_GOAL_SATISFIED")
    for c in p.channels:
        if c.local_status=="AVAILABLE":
            assert c.local_stock>0 and c.local_material in MATERIALS
            return Choice("COLLECT_ONE",c.label,"OWN_CURRENT_WEST_FIRST_ELSE_NORTH")
    west=p.channels[0]
    if all(reading=="NO_RETURN" or 12*Q<float.fromhex(reading)<=RAY_RANGE for offset,reading in west.rays):
        return Choice("X-",None,"OWN_WEST_WIDTH_CLEAR")
    return Choice("H",None,"BRAKE_OR_NO_CURRENT_AVAILABLE")

def source(l,p,channel):
    c,=tuple(c for c in p.channels if c.label==channel)
    fields=dict(owner=p.owner,channel=channel,material=c.local_material,action="COLLECT_ONE",
                source_tick=l.tick,world_sha256=l.world_sha256,ledger_sha256=ledger_hash(l),
                own_sha256=h(own_data(p)))
    return Collect(**fields,source_id=h(fields))


def check_collect(proposal,l,p,local):
    """Authority: pre-cut independent source validation, not staged allocation."""
    assert type(proposal) is Collect and type(p) is Own
    fields=proposal._asdict()
    sid=fields.pop("source_id")
    if sid!=h(fields) or proposal.owner!=p.owner or p.owner not in OWNERS or proposal.action!="COLLECT_ONE":
        return "INVALID_SOURCE"
    if proposal.channel not in CHANNELS:
        return "INVALID_SOURCE"
    if (proposal.source_tick!=l.tick or proposal.world_sha256!=l.world_sha256
            or proposal.ledger_sha256!=ledger_hash(l) or proposal.own_sha256!=h(own_data(p))):
        return "STALE_SOURCE"
    if any(sid==r[0] for r in l.adjudicated):
        return "ALREADY_RESOLVED"
    i=OWNERS.index(p.owner)
    j=CHANNELS.index(proposal.channel)
    c=p.channels[j]
    r=local[i][j]
    if proposal.material!=c.local_material:
        return "WRONG_LOCAL_MATERIAL"
    if c.local_status=="UNAVAILABLE":
        assert c.local_stock is None and c.local_material is None and not r["eligible"]
        return "UNAVAILABLE"
    if not r["eligible"] or c.local_material!=r["authorized_material"] or c.local_material not in MATERIALS:
        return "INVALID_SOURCE"
    stock=l.remaining[MATERIALS.index(c.local_material)]
    if c.local_status=="EMPTY":
        assert c.local_stock==stock==0
        return "NO_STOCK"
    if c.local_status!="AVAILABLE" or c.local_stock!=stock or stock<1:
        return "INVALID_SOURCE"
    if p.inventory>=p.acquire_goal:
        return "ALREADY_SATISFIED"
    assert p.owner=="B" and p.alive and l.retired is None and p.inventory==l.reserve
    return "ACCEPT"


def tracks(w):
    data=value(w)["objects"]
    return tuple((IDS[i],data[i]["motion_start"],data[i]["motion"]) for i in OWNER_INDICES)


def equal_except_pv(before,after):
    a,b=value(before),value(after)
    for x,y in zip(a["objects"],b["objects"],strict=True):
        x["position"],x["velocity"]=y["position"],y["velocity"]
    return a==b




def retire_b(native):
    assert native.objects[BI].velocity==ZERO
    committed=native.model_copy(deep=True)
    b=committed.objects[BI]
    old=value(native)["objects"][BI]
    b.agent=None
    b.motion=[]
    b.motion_start=0
    before,after=value(native),value(committed)
    patch={k:[old[k],after["objects"][BI][k]] for k in ("agent","motion","motion_start")}
    for k in patch:before["objects"][BI][k]=after["objects"][BI][k]
    assert before==after and raw(native)==raw(committed)
    admit(committed,False)
    return committed,dict(owner="B",fields=patch,native_sha256=whash(native),committed_sha256=whash(committed))

class Trial:
    def __init__(self,case,direction,r):
        self.case,self.direction=case,direction
        self.physics=ReferencePhysics()
        self.w=make_world()
        self.tick=self.serial=0
        self.events=[]
        self.owner_calls=0
        admit(self.w,True)
        self.l=Ledger(0,whash(self.w),r,(1,1),r,0,None,(),(),())
        self.rays=actual_rays(self.w,True)
        self.local=reach(self.w,self.rays)
        self.own=tuple(packet(self.w,self.l,self.rays,self.local,i,"INIT","NONE",direction)
                       for i in range(2))
        self.initial_raw=raw(self.w)
        emit_bounded(dict(kind="mount",case=case,tick=0,world=value(self.w),raw=raw(self.w),
                          world_sha256=whash(self.w),ledger=snapshot(self.l),ledger_sha256=ledger_hash(self.l),
                          own=[own_data(p) for p in self.own],evaluator_rays=self.rays,
                          physical_reach=self.local,geometry_gaps=geometry_gaps(self.w)))

    def verify_current(self):
        assert self.tick==self.serial==self.l.tick and self.l.world_sha256==whash(self.w)
        snapshot(self.l)
        admit(self.w,self.l.retired is None)
        for i,p in enumerate(self.own):
            if i==1 and self.l.retired is not None:continue
            assert p==packet(self.w,self.l,self.rays,self.local,i,p.previous,p.outcome,
                             self.direction,p.maintenance if i==1 else "NO_DUE")

    def invalid_return(self,result,req,before,reason,extra=None):
        emit(dict(kind="invalid_native_return",case=self.case,tick=self.serial,source_sha256=before,
                  request_sha256=req,returned_sha256=whash(result),raw=raw(result),
                  old_ledger=snapshot(self.l),old_ledger_sha256=ledger_hash(self.l),
                  no_grant=True,reason=reason,details=extra),RETURN_BOUND)
        stop("INVALID_RETURN",case=self.case,tick=self.serial,actual_step_retained=True,no_grant=True)

    def step(self):
        self.verify_current()
        assert self.tick<HORIZON
        w,l,own=self.w,self.l,self.own
        active_b=l.retired is None
        before=whash(w)
        a=select_a(own[0])
        b=select_b(own[1]) if active_b else None
        p=source(l,own[1],b.channel) if b is not None and b.action=="COLLECT_ONE" else None
        validation=check_collect(p,l,own[1],self.local) if p else "NO_OWN_CLAIM"
        if p and validation!="ACCEPT":
            stop("INVALID_PRECOMMIT_SOURCE",case=self.case,tick=self.tick,validation=validation)
        request=w.model_copy(deep=True)
        active=((AI,a),(BI,b)) if active_b else ((AI,a),)
        for idx,c in active:
            request.objects[idx].motion=[Keyframe(time=0,velocity=COMMANDS[c.action])]
            request.objects[idx].motion_start=self.tick*DT
        x,y=value(w),value(request)
        for idx,c in active:
            for k in ("motion","motion_start"):
                x["objects"][idx][k]=y["objects"][idx][k]
        assert x==y and raw(w)==raw(request)
        req=whash(request)
        pre=dict(kind="precommit",case=self.case,tick=self.tick+1,source_sha256=before,
                 request_sha256=req,old_ledger=snapshot(l),ledger_sha256=ledger_hash(l),
                 own_sha256=[h(own_data(own[0])),h(own_data(own[1])) if active_b else None],
                 choices=[a._asdict(),b._asdict() if active_b else None],
                 collect=p._asdict() if p else None,prevalidation=validation,
                 accepted_tracks=tuple(t for t in tracks(request) if t[0]=="A" or active_b),
                 pre_reach=self.local if active_b else ((),()),time_hex=float(self.tick*DT).hex())
        npre=len(canon(pre))+1
        assert npre<=ROW_CAP
        reserve(npre+RETURN_BOUND,case=self.case,tick=self.tick+1)
        emit(pre)
        self.owner_calls+=len(active)
        self.serial+=1
        result=self.physics.step(request,self.tick*DT)
        native_sha=whash(result)
        try:
            admit(result,active_b)
        except AssertionError:
            self.invalid_return(result,req,before,"NATIVE_ADMISSION")
        clears=tuple(float(swept_gap(w.objects[BI],result.objects[BI],w.objects[k],result.objects[k])).hex()
                     for k in range(len(IDS)) if k!=BI)
        expected_ac={
            "NORTH":(((-17,2),(7,0)),((-13,2),(7,0)),((-9,2),(7,0)),((-7,1),(9,1)),((-7,0),(11,1))),
            "SOUTH":(((-25,-2),(7,0)),((-29,-2),(7,0)),((-33,-2),(7,0)),((-37,-2),(7,0)),((-37,0),(7,0))),
        }[self.direction][self.serial-1]
        ac=tuple((o.position[1]/Q,o.velocity[1]) for o in (result.objects[AI],result.objects[CI]))
        bx,bvx=((24,-2),(20,-2),(20,0),(20,0),(20,0))[self.serial-1]
        b_obj=result.objects[BI]
        checks=dict(native_source=result is not w and result is not request and whash(w)==before
                    and whash(request)==req and equal_except_pv(request,result),
                    ac_native_expected=ac==expected_ac and all(o.position[0]==o.velocity[0]==0
                                  for o in (result.objects[AI],result.objects[CI])),
                    pair_nonpenetration=all(float.fromhex(g)>=0 for g in geometry_gaps(result)),
                    b_actual_expected=b_obj.position==(bx*Q,0.,1.) and b_obj.velocity==(float(bvx),0.,0.),
                    b_swept_clear=all(float.fromhex(v)>0 for v in clears),
                    passive_d_unchanged=raw(result)[DI]==self.initial_raw[DI],
                    old_ledger_unchanged=self.l is l)
        try:
            post_rays=actual_rays(result,active_b)
            post_local=reach(result,post_rays)
        except AssertionError:
            self.invalid_return(result,req,before,"INVALID_ACTUAL_RAYS",dict(checks=checks))
        if not all(checks.values()):
            self.invalid_return(result,req,before,"PHYSICAL_CHECK",dict(checks=checks,
                                post_rays=post_rays,post_reach=post_local,swept_gap_hex=clears))
        # On valid actual native cut, due is adjudicated BEFORE grant. No
        # proposed credit may fund the due or reverse terminal state.
        remaining=list(l.remaining)
        reserve_before=l.reserve
        r,spent,retired,paid,missed=l.reserve,l.spent,l.retired,l.paid,l.missed
        due="NO_DUE"
        if active_b and self.serial%4==0:
            if r>0:
                r-=1
                spent+=1
                paid=(*paid,self.serial)
                due="PAID"
            else:
                retired=self.serial
                missed=(*missed,self.serial)
                due="MISSED_TERMINAL"
        reserve_after_due=r
        due_event=dict(actual_tick=self.serial,outcome=due,reserve_before=reserve_before,
                       reserve_after_due=r,spent_before=l.spent,spent_after=spent,
                       alive_after_due=retired is None)
        event=None
        adjudicated=list(l.adjudicated)
        outcome="NO_OWN_COLLECT"
        if p:
            j=CHANNELS.index(p.channel)
            pre_gate=self.local[1][j]
            post_gate=post_local[1][j]
            assert check_collect(p,l,own[1],self.local)=="ACCEPT" and pre_gate["eligible"]
            assert pre_gate["authorized_material"]==p.material and raw(w)[BI]==raw(result)[BI]
            revalidated=(post_gate["eligible"] and post_gate["authorized_material"]==p.material)
            k=MATERIALS.index(p.material)
            debit=credit=0
            if retired is not None:
                outcome="TERMINAL_DUE_SUPPRESSED"
            elif not revalidated:
                outcome="SOURCE_CHANGED_DURING_NATIVE"
            else:
                assert r<CAP and remaining[k]>0
                remaining[k]-=1
                r+=1
                debit=credit=1
                outcome="GRANTED"
            adjudicated.append((p.source_id,p.owner,p.material,outcome,self.serial))
            event=dict(source=p._asdict(),outcome=outcome,pre_gate=pre_gate,post_gate=post_gate,
                       same_actual_material_revalidated=bool(revalidated),debit=debit,credit=credit,
                       stock_before=l.remaining[k],stock_after=remaining[k],
                       reserve_after_due=reserve_after_due,reserve_after_grant=r)
        try:
            committed,role_patch=retire_b(result) if active_b and retired is not None else (result,None)
            after=whash(committed)
            new_l=Ledger(self.serial,after,l.initial_reserve,tuple(remaining),r,spent,retired,paid,missed,tuple(adjudicated))
            old_snap,new_snap=snapshot(l),snapshot(new_l)
            assert old_snap["total"]==new_snap["total"]
            fresh=(packet(committed,new_l,post_rays,post_local,0,a.action,"NO_OWN_COLLECT",self.direction),
                   packet(committed,new_l,post_rays,post_local,1,b.action,outcome,self.direction,due)
                   if active_b else None)
        except AssertionError:
            self.invalid_return(result,req,before,"INVALID_ROLE_OR_ACCOUNTING_COMMIT")
        ret=dict(kind="return",case=self.case,tick=self.serial,source_sha256=before,request_sha256=req,
                 native_return_sha256=native_sha,committed_world_sha256=after,role_patch=role_patch,
                 raw=raw(result),own_receipts=[receipt_data(o) for o in fresh],
                 geometry_gaps=geometry_gaps(result),b_swept_gap_hex=clears,evaluator_rays=post_rays,
                 post_native_reach=post_local,checks=checks,old_ledger_sha256=ledger_hash(l),
                 ledger=new_snap,ledger_sha256=ledger_hash(new_l),due=due_event,adjudication=event)
        assert len(canon(ret))+1<=RETURN_BOUND
        self.w,self.l,self.tick=committed,new_l,self.serial
        self.own,self.rays,self.local=fresh,post_rays,post_local
        if event:self.events.append(event)
        emit(ret,RETURN_BOUND)

def run():
    emit_bounded(dict(kind="law",q_hex=Q.hex(),dt_hex=DT.hex(),raw_order=IDS,
                      owner_pv_binding=dict(zip(OWNERS,OWNER_INDICES,strict=True)),material_order=MATERIALS,
                      ray_offsets_q=OFFSETS,channel_order=CHANNELS,ray_range_q=64,cap=CAP,due_every=4,
                      b_swept_gap_order=[name for i,name in enumerate(IDS) if i!=BI],
                      geometry_pair_order=[(IDS[i],IDS[j]) for i,j in PAIR_ORDER],max_native_steps=15,
                      precommit_own_source="PREVIOUS_SAME_CASE_MOUNT_OR_RETURN",
                      return_receipt_pv="REJOIN_RAW_BY_OWNER_BINDING",
                      native_contact="RECONSTRUCTED_AABB_NOT_IMPULSE_RECEIPT"))
    trials=[Trial(*c) for c in CASES]
    assert len({id(t.w) for t in trials})==len({id(t.physics) for t in trials})==3
    for tick in (1,2,3):
        for t in trials:t.step()
    gate=all(t.tick==3 and t.own[1].channels[0].local_material=="C" and
             t.own[1].channels[0].local_stock==1 and t.own[1].channels[1].local_material=="D" and
             t.own[1].channels[1].local_stock==1 and not t.l.adjudicated for t in trials)
    emit_bounded(dict(kind="prefix_gate",all_actual_t3_before_t4=gate,actual_steps=sum(t.serial for t in trials),
                      own=[own_data(t.own[1]) for t in trials]))
    if not gate:stop("INVALID_PREFIX_GATE")
    for t in trials:t.step()
    emit_bounded(dict(kind="due_gate",all_actual_t4_before_t5=all(t.tick==4 for t in trials),
                      ledgers=[snapshot(t.l) for t in trials],actual_steps=sum(t.serial for t in trials)))
    for t in trials:t.step()
    patterns=[[(e["source"]["material"],e["outcome"]) for e in t.events] for t in trials]
    expected=[[("C","SOURCE_CHANGED_DURING_NATIVE"),("D","GRANTED")],
              [("C","GRANTED"),("D","GRANTED")],[("C","TERMINAL_DUE_SUPPRESSED")]]
    final=[(t.l.remaining,t.l.reserve,t.l.spent,t.l.retired) for t in trials]
    revalidation=[[e["same_actual_material_revalidated"] for e in t.events] for t in trials]
    positive=(patterns==expected and revalidation==[[False,True],[True,True],[True]]
              and final==[((1,0),1,1,None),((0,0),2,1,None),((1,1),0,0,4)])
    emit_bounded(dict(kind="summary",result="E67_DUE_SOURCE_PRIORITY_COMPLETE_PENDING_EXTERNAL_AUDIT",
                      positive=positive,actual_steps=sum(t.serial for t in trials),
                      live_precommits=sum(t.owner_calls for t in trials),fresh_receipts=sum(t.owner_calls for t in trials),
                      proposals=sum(len(t.events) for t in trials),
                      grants=sum(e["credit"] for t in trials for e in t.events),
                      paid=sum(len(t.l.paid) for t in trials),missed=sum(len(t.l.missed) for t in trials),
                      patterns=patterns,actual_revalidation=revalidation,final_ledgers=[snapshot(t.l) for t in trials]))
