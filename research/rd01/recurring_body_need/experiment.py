"""E62 research-only recurrent finite material-to-body reserve and actual upkeep."""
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
IDS=("B","C","D")
BI,CI,DI=0,1,2
MATERIALS=("C","D")
MATERIAL_INDICES=(CI,DI)
CHANNELS=("WEST","NORTH")
DIRECTIONS=("X-","Y+")
DIRS={"X-":(-1.,0.,0.),"Y+":(0.,1.,0.)}
COMMANDS={"H":ZERO,"Y+":(0.,2.,0.),"COLLECT_ONE":ZERO}
RAY_RANGE=64*Q
EPS=1e-5
OFFSETS=(-8,0,8)
CAP=2
INITIAL_RESERVE=1
CADENCE=4
HORIZON=12
CASES=(("POSITIVE",(1,2)),("ADVERSE",(1,0)))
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
    rays:tuple  # actual own offset_q and actual float.hex or bounded NO_RETURN
    local_status:str
    local_stock:int | None
    local_material:str | None


class Own(NamedTuple):
    owner:str
    tick:int
    pv:tuple
    alive:bool
    reserve:int
    cap:int
    channels:tuple
    previous:str
    maintenance:str
    grant:str


class Ledger(NamedTuple):
    tick:int
    world_sha256:str
    initial:tuple
    remaining:tuple
    reserve:int
    spent:int
    alive:bool
    paid_ticks:tuple
    missed_tick:int | None
    accepted:tuple  # (unique actual source ID, actual debited material ID)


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
    action:str
    channel:str | None
    reason:str


def own_data(p):
    d=p._asdict()
    d["channels"]=tuple(c._asdict() for c in p.channels)
    return d


def receipt_data(p):
    d=own_data(p)
    del d["pv"]
    return d


def snapshot(l):
    assert type(l) is Ledger and l.initial in ((1,2),(1,0))
    assert len(l.remaining)==2 and all(type(x) is int and x>=0 for x in l.remaining)
    assert type(l.reserve) is int and 0<=l.reserve<=CAP
    assert type(l.spent) is int and l.spent>=0
    assert type(l.alive) is bool
    total=sum(l.initial)+INITIAL_RESERVE
    assert sum(l.remaining)+l.reserve+l.spent==total
    assert all(len(sid)==64 and m in MATERIALS for sid,m in l.accepted)
    assert len({sid for sid,m in l.accepted})==len(l.accepted)
    debits=tuple(sum(m==cell for sid,m in l.accepted) for cell in MATERIALS)
    assert tuple(l.remaining[i]+debits[i] for i in range(2))==l.initial
    assert l.reserve==INITIAL_RESERVE+len(l.accepted)-l.spent
    assert len(l.paid_ticks)==l.spent and tuple(sorted(set(l.paid_ticks)))==l.paid_ticks
    expected_dues=tuple(range(CADENCE,l.tick+1,CADENCE))
    assert 0<=l.tick<=HORIZON and len(l.world_sha256)==64
    if l.alive:
        assert l.missed_tick is None and l.paid_ticks==expected_dues
    else:
        assert l.missed_tick==l.tick and l.tick in expected_dues and l.reserve==0
        assert l.paid_ticks==expected_dues[:-1]
    return dict(materials=MATERIALS,owner="B",tick=l.tick,world_sha256=l.world_sha256,
                initial=l.initial,total=total,initial_reserve=INITIAL_RESERVE,remaining=l.remaining,
                reserve=l.reserve,cap=CAP,spent=l.spent,alive=l.alive,paid_ticks=l.paid_ticks,
                missed_tick=l.missed_tick,accepted=l.accepted,granted_debits=debits)


def ledger_hash(l):
    return h(snapshot(l))


def make_world():
    coords=((20,0),(0,0),(20,36))
    return World(definitions={"box":Definition(parts=[Part(id="body",primitive="box",half=HALF)])},
        objects=[Object(id=name,kind="box",position=(x*Q,y*Q,1.),velocity=ZERO,
                        mass=1,restitution=0,dynamic=True,drive_acceleration=64,
                        agent=AgentState(mode="idle") if i==BI else None)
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
        assert o.kind=="box" and o.dynamic and o.mass==1 and o.restitution==0
        assert o.position[2]==1 and o.velocity[2]==0 and o.scale==(1.,)*3
        assert o.rotation==o.angular_velocity==ZERO and not o.motion_loop and not o.motors
        assert o.drive_acceleration==64 and not o.part_materials and not o.morph_weights
        assert all(math.isfinite(float(v)) for v in (*o.position,*o.velocity))
        assert all(abs(float(v))<=2 for v in (*o.position[:2],*o.velocity[:2]))
        if i==BI:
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


def actual_rays(w):
    """Actual two width channels, three rays each, evaluator IDs/ties kept separate."""
    before=whash(w)
    geo=ReferenceGeometry()
    surfaces=[]
    for i,o in enumerate(w.objects):
        if i==BI:
            continue
        s,=geo.surfaces(o,w.definitions[o.kind])
        assert s.primitive=="box" and s.visible and s.collision
        assert np.isfinite(s.center).all() and np.isfinite(s.half).all() and (s.half>0).all()
        surfaces.append((o.id,s))
    origin=np.asarray(w.objects[BI].position,dtype=float)
    rays=[]
    for label,direction in zip(CHANNELS,DIRECTIONS,strict=True):
        vector=np.array([DIRS[direction]],dtype=float)
        lateral=1 if direction[0]=="X" else 0
        band=[]
        for offset in OFFSETS:
            point=origin.copy()
            point[lateral]+=offset*Q
            distances=[]
            for name,s in surfaces:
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
        rays.append((label,direction,tuple(band)))
    assert whash(w)==before
    return tuple(rays)


def reach(w,rays):
    """Unique actual center material only, no remote stock or coordinate gate."""
    body=w.objects[BI]
    records=[]
    for label,direction,band in rays:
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
                            unique_center_material=unique,center_material=candidate,material_rest=material_rest,
                            center_distance_ok=distance_ok,center_reading=reading,
                            positive_gap=gap is not None and gap>0,
                            gap_hex=None if gap is None else float(gap).hex(),eligible=bool(eligible),
                            authorized_material=candidate if eligible else None))
    return tuple(records)


def packet(w,l,rays,local,previous,maintenance,grant):
    assert l.world_sha256==whash(w)
    channels=[]
    for (label,direction,band),r in zip(rays,local,strict=True):
        assert r["channel"]==label and r["direction"]==direction
        material=r["authorized_material"]
        if not r["eligible"]:
            assert material is None
            status,stock="UNAVAILABLE",None
        else:
            assert material in MATERIALS
            stock=l.remaining[MATERIALS.index(material)]
            status="EMPTY" if stock==0 else "AVAILABLE"
        channels.append(Channel(label,direction,tuple((offset,reading) for offset,reading,ids,tie in band),
                                status,stock,material))
    return Own("B",l.tick,raw(w)[BI],l.alive,l.reserve,CAP,tuple(channels),previous,maintenance,grant)


def width_clear(c):
    assert tuple(x[0] for x in c.rays)==OFFSETS
    return all(reading=="NO_RETURN" or 12*Q<float.fromhex(reading)<=RAY_RANGE
               for offset,reading in c.rays)


def select(p):
    """Current private body/physical receipt only; no assigned collect count or y site."""
    assert type(p) is Own and p.alive and p.cap==CAP and 0<=p.reserve<=p.cap
    assert tuple(c.label for c in p.channels)==CHANNELS
    assert tuple(c.direction for c in p.channels)==DIRECTIONS
    x,y,z,vx,vy,vz=unpack(p.pv)
    assert z==1 and vx==vz==0 and vy in (0.,2.)
    for c in p.channels:
        assert (c.local_status=="UNAVAILABLE" and c.local_material is None and c.local_stock is None or
                c.local_status=="EMPTY" and type(c.local_material) is str and c.local_stock==0 or
                c.local_status=="AVAILABLE" and type(c.local_material) is str
                and type(c.local_stock) is int and c.local_stock>0)
    if p.reserve==p.cap:
        return Choice("H",None,"OWN_RESERVE_FULL")
    for c in p.channels:
        if c.local_status=="AVAILABLE":
            assert vy==0
            return Choice("COLLECT_ONE",c.label,"OWN_CURRENT_ELIGIBLE_POSITIVE_WEST_THEN_NORTH")
    if width_clear(p.channels[1]):
        return Choice("Y+",None,"OWN_NEED_AND_NORTH_WIDTH_CLEAR")
    if vy!=0:
        return Choice("H",None,"BRAKE_AT_ACTUAL_WIDTH_LIMIT")
    return Choice("H",None,"LOCAL_NO_KNOWN_RECOVERY_WHILE_ALIVE")


def source(l,p,channel):
    c,=tuple(c for c in p.channels if c.label==channel)
    fields=dict(owner="B",channel=channel,material=c.local_material,action="COLLECT_ONE",
                source_tick=l.tick,world_sha256=l.world_sha256,ledger_sha256=ledger_hash(l),
                own_sha256=h(own_data(p)))
    return Collect(**fields,source_id=h(fields))


def check_collect(proposal,l,p,local):
    """Finite source validation only; no native action or stock mutation."""
    assert type(proposal) is Collect and type(p) is Own
    fields=proposal._asdict()
    sid=fields.pop("source_id")
    if (sid!=h(fields) or proposal.owner!=p.owner or p.owner!="B"
            or proposal.action!="COLLECT_ONE" or proposal.channel not in CHANNELS):
        return "INVALID_SOURCE"
    if (proposal.source_tick!=l.tick or proposal.world_sha256!=l.world_sha256
            or proposal.ledger_sha256!=ledger_hash(l) or proposal.own_sha256!=h(own_data(p))):
        return "STALE_SOURCE"
    if any(sid==old for old,m in l.accepted):
        return "ALREADY_CONSUMED"
    j=CHANNELS.index(proposal.channel)
    c=p.channels[j]
    r=local[j]
    if proposal.material!=c.local_material:
        return "WRONG_LOCAL_MATERIAL"
    if not l.alive or not p.alive:
        return "TERMINAL_BODY"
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
    # Full reserve on a non-due next cut rejects unnecessary transfer. A due
    # coincidence, not expected/executed here, is adjudicated upkeep-first.
    if l.reserve>=CAP and (l.tick+1)%CADENCE!=0:
        return "RESERVE_FULL"
    assert p.reserve==l.reserve and p.cap==CAP
    return "ACCEPT"


def tracks(w):
    data=value(w)["objects"]
    return (IDS[BI],data[BI]["motion_start"],data[BI]["motion"])


def equal_except_pv(before,after):
    a,b=value(before),value(after)
    for x,y in zip(a["objects"],b["objects"],strict=True):
        x["position"],x["velocity"]=y["position"],y["velocity"]
    return a==b


class Trial:
    """Actual native evaluator and isolated immutable coherent body/stock account."""
    def __init__(self,name,stocks):
        self.case=name
        self.physics=ReferencePhysics()
        self.w=make_world()
        self.tick=0
        self.serial=0
        self.travel=0.
        self.ray_count=0
        self.initial_materials=tuple(raw(self.w)[i] for i in MATERIAL_INDICES)
        self.maintenance_events=[]
        self.grants=[]
        admit(self.w)
        self.l=Ledger(0,whash(self.w),stocks,stocks,INITIAL_RESERVE,0,True,(),None,())
        snapshot(self.l)
        self.rays=actual_rays(self.w)
        self.ray_count+=6
        self.local=reach(self.w,self.rays)
        self.own=packet(self.w,self.l,self.rays,self.local,"INIT","NONE","NONE")
        self.prefix=[self.prefix_record()]
        emit_bounded(dict(kind="mount",case=self.case,tick=0,world=value(self.w),raw=raw(self.w),
                          world_sha256=whash(self.w),ledger=snapshot(self.l),ledger_sha256=ledger_hash(self.l),
                          own=own_data(self.own),evaluator_rays=self.rays,
                          physical_reach=self.local,geometry_gaps=geometry_gaps(self.w)),case=self.case,tick=0)

    def prefix_record(self):
        return (raw(self.w),canon(own_data(self.own)),canon(self.rays),whash(self.w),
                self.l.reserve,self.l.alive,self.l.spent,self.l.remaining)

    def verify_current(self):
        assert self.tick==self.serial==self.l.tick==self.own.tick
        assert self.l.world_sha256==whash(self.w)
        snapshot(self.l)
        assert self.local==reach(self.w,self.rays)
        assert self.own==packet(self.w,self.l,self.rays,self.local,self.own.previous,
                                self.own.maintenance,self.own.grant)

    def invalid_return(self,result,req,before,reason,extra=None):
        emit(dict(kind="invalid_native_return",case=self.case,tick=self.tick+1,source_sha256=before,
                  request_sha256=req,returned_sha256=whash(result),raw=raw(result),
                  old_ledger=snapshot(self.l),old_ledger_sha256=ledger_hash(self.l),
                  no_grant=True,no_coherent_maintenance_commit=True,reason=reason,details=extra),RETURN_BOUND)
        stop("INVALID_RETURN",case=self.case,tick=self.tick+1,actual_step_retained=True,no_grant=True)

    def step(self,prefix):
        # Terminal actor is never called, even for a diagnostic or post-horizon hold.
        assert self.l.alive and self.tick==self.serial and self.tick<HORIZON
        self.verify_current()
        w,l=self.w,self.l
        before=whash(w)
        own=self.own
        choice=select(own)
        selected=choice.action
        assert self.l is l and self.own is own and whash(w)==before
        assert selected in COMMANDS
        proposal=source(l,own,choice.channel) if selected=="COLLECT_ONE" else None
        if prefix and proposal is not None and proposal.material=="D":
            stop("INVALID_PREMATURE_D_COLLECTION",case=self.case,tick=self.tick)
        validation=check_collect(proposal,l,own,self.local) if proposal is not None else "NO_OWN_COLLECT"
        if proposal is not None and validation!="ACCEPT":
            stop("INVALID_PRECOMMIT_SOURCE",case=self.case,tick=self.tick,validation=validation)
        request=w.model_copy(deep=True)
        request.objects[BI].motion=[Keyframe(time=0,velocity=COMMANDS[selected])]
        request.objects[BI].motion_start=self.tick*DT
        a,b=value(w),value(request)
        a["objects"][BI]["motion"]=b["objects"][BI]["motion"]
        a["objects"][BI]["motion_start"]=b["objects"][BI]["motion_start"]
        assert a==b and raw(w)==raw(request)
        req=whash(request)
        pre=dict(kind="precommit",case=self.case,tick=self.tick+1,phase="PREFIX" if prefix else "BODY_CONTINUATION",
                 source_sha256=before,request_sha256=req,ledger_sha256=ledger_hash(l),
                 old_ledger=snapshot(l),own_sha256=h(own_data(own)),choice=choice._asdict(),
                 collect=None if proposal is None else proposal._asdict(),prevalidation=validation,
                 accepted_track=tracks(request),pre_reach=self.local,time_hex=float(self.tick*DT).hex())
        npre=len(canon(pre))+1
        assert npre<=ROW_CAP
        reserve(npre+RETURN_BOUND,case=self.case,tick=self.tick+1,phase="PREFIX" if prefix else "BODY_CONTINUATION")
        emit(pre)
        self.serial+=1
        result=self.physics.step(request,self.tick*DT)
        after=whash(result)
        try:
            admit(result)
        except AssertionError:
            self.invalid_return(result,req,before,"NATIVE_ADMISSION")
        old,new=w.objects[BI],result.objects[BI]
        expected_v=COMMANDS[selected]
        expected_pos=tuple(old.position[j]+expected_v[j]*DT for j in range(3))
        travel=sum(abs(new.position[j]-old.position[j]) for j in (0,1))/Q
        clear=tuple(float(swept_gap(old,new,w.objects[idx],result.objects[idx])).hex()
                    for idx in MATERIAL_INDICES)
        checks=dict(native_source=result is not w and result is not request and whash(w)==before
                    and whash(request)==req and equal_except_pv(request,result),
                    owner_unimpeded=new.position==expected_pos and new.velocity==expected_v,
                    owner_swept_clear=all(float.fromhex(v)>0 for v in clear),
                    owner_travel=travel==(4 if selected=="Y+" else 0),
                    materials_unchanged=tuple(raw(result)[idx] for idx in MATERIAL_INDICES)==self.initial_materials,
                    old_ledger_unchanged=self.l is l)
        try:
            post_rays=actual_rays(result)
            post_local=reach(result,post_rays)
        except AssertionError:
            self.invalid_return(result,req,before,"INVALID_ACTUAL_RAY_ORIGIN_OR_RETURN",
                                dict(checks=checks,swept_gap_hex=clear))
        self.ray_count+=6
        if proposal is not None:
            j=CHANNELS.index(proposal.channel)
            pre_gate,post_gate=self.local[j],post_local[j]
            checks["collect_revalidation"]=(validation=="ACCEPT"
                                            and check_collect(proposal,l,own,self.local)=="ACCEPT"
                                            and pre_gate["eligible"] and post_gate["eligible"]
                                            and pre_gate["authorized_material"]==post_gate["authorized_material"]==proposal.material
                                            and old.position==new.position and old.velocity==new.velocity==ZERO
                                            and tuple(raw(w)[idx] for idx in MATERIAL_INDICES)==self.initial_materials)
        if not all(checks.values()):
            self.invalid_return(result,req,before,"PHYSICAL_OR_AUTHORITY_CHECK",
                                dict(checks=checks,post_rays=post_rays,post_reach=post_local,swept_gap_hex=clear))
        # One immutable coherent body/stock commit after true physical validation.
        # Only this real next committed tick triggers the periodic upkeep event.
        next_tick=self.tick+1
        r,spent,alive=l.reserve,l.spent,l.alive
        paid=l.paid_ticks
        missed=l.missed_tick
        stocks=list(l.remaining)
        accepted=l.accepted
        maintenance_kind="NOT_DUE"
        maintenance_event=None
        if next_tick%CADENCE==0:
            if r>=1:
                r-=1
                spent+=1
                paid+=(next_tick,)
                maintenance_kind="PAID_PULSE"
            else:
                alive=False
                missed=next_tick
                maintenance_kind="MISSED_PULSE"
            maintenance_event=dict(tick=next_tick,outcome=maintenance_kind,
                                   reserve_before=l.reserve,reserve_after=r,
                                   spent_before=l.spent,spent_after=spent,
                                   alive_before=l.alive,alive_after=alive,
                                   debit=1 if maintenance_kind=="PAID_PULSE" else 0)
        # Declared upkeep-before-grant ordering. No such coincidence expected;
        # if it occurs, real failure/cap outcomes are retained, never synthetic credit.
        grant_kind="NO_OWN_COLLECT"
        grant_event=None
        if proposal is not None:
            assert proposal.material in MATERIALS
            j=MATERIALS.index(proposal.material)
            old_stock,old_reserve=stocks[j],r
            debit=credit=0
            if not alive:
                grant_kind="NO_GRANT_TERMINAL_UPKEEP"
            elif r>=CAP:
                grant_kind="NO_GRANT_RESERVE_FULL"
            elif old_stock<1:
                grant_kind="NO_GRANT_NO_STOCK"
            else:
                assert all(proposal.source_id!=sid for sid,m in accepted)
                stocks[j]-=1
                r+=1
                accepted+=((proposal.source_id,proposal.material),)
                grant_kind="GRANTED"
                debit=credit=1
            grant_event=dict(material=proposal.material,channel=proposal.channel,source=proposal._asdict(),
                             outcome=grant_kind,stock_before=old_stock,stock_after=stocks[j],
                             reserve_after_upkeep_before_grant=old_reserve,reserve_after=r,
                             debit=debit,credit=credit,other_cell_unchanged=stocks[1-j]==l.remaining[1-j])
            assert grant_event["other_cell_unchanged"]
        new_l=Ledger(next_tick,after,l.initial,tuple(stocks),r,spent,alive,paid,missed,accepted)
        old_snap,new_snap=snapshot(l),snapshot(new_l)
        assert self.l is l and old_snap["total"]==new_snap["total"]
        fresh=packet(result,new_l,post_rays,post_local,selected,maintenance_kind,grant_kind)
        ret=dict(kind="return",case=self.case,tick=next_tick,phase="PREFIX" if prefix else "BODY_CONTINUATION",
                 source_sha256=before,request_sha256=req,returned_sha256=after,raw=raw(result),
                 own_receipt=receipt_data(fresh),swept_gap_hex=clear,geometry_gaps=geometry_gaps(result),
                 evaluator_rays=post_rays,post_reach=post_local,old_ledger_sha256=ledger_hash(l),
                 ledger=new_snap,ledger_sha256=ledger_hash(new_l),maintenance_event=maintenance_event,
                 grant_event=grant_event,checks=checks,travel_delta_q_hex=float(travel).hex(),
                 zero_reserve_alive=new_l.reserve==0 and new_l.alive,
                 terminal_receipt=not new_l.alive)
        assert len(canon(ret))+1<=RETURN_BOUND
        self.w,self.l,self.tick=result,new_l,next_tick
        self.own,self.rays,self.local=fresh,post_rays,post_local
        self.travel+=travel
        if maintenance_event is not None:
            self.maintenance_events.append(maintenance_event)
        if grant_event is not None:
            self.grants.append(grant_event)
        if prefix:
            self.prefix.append(self.prefix_record())
        emit(ret,RETURN_BOUND)
        # No actor callback after this return if the new body is terminal.
        return new_l.alive

    def gate(self):
        self.verify_current()
        expected_reserves=(1,2,2,2,1,1,1,1,0,0)
        expected_d=self.l.initial[1]
        channels=self.own.channels
        valid=(self.tick==self.serial==9 and len(self.prefix)==10 and self.l.alive
               and self.l.reserve==0 and self.l.spent==2 and self.l.paid_ticks==(4,8)
               and self.l.missed_tick is None and self.l.remaining==(0,expected_d)
               and len(self.l.accepted)==1 and self.l.accepted[0][1]=="C"
               and len(self.grants)==1 and self.grants[0]["outcome"]=="GRANTED"
               and tuple(raw(self.w)[idx] for idx in MATERIAL_INDICES)==self.initial_materials
               and unpack(self.own.pv)==(20*Q,16*Q,1.,0.,0.,0.)
               and self.own.previous=="H" and self.travel==16
               and tuple(r[4] for r in self.prefix)==expected_reserves
               and all(r[5] and r[7][1]==expected_d for r in self.prefix)
               and channels[1].local_material=="D" and channels[1].local_stock==expected_d
               and channels[1].local_status==("AVAILABLE" if expected_d else "EMPTY")
               and channels[0].local_status=="UNAVAILABLE")
        return dict(case=self.case,tick=self.tick,valid=valid,world_sha256=whash(self.w),
                    ledger=snapshot(self.l),ledger_sha256=ledger_hash(self.l),own=own_data(self.own),
                    materials=self.initial_materials,evaluator_rays=self.rays,physical_reach=self.local)

    def close_row(self):
        # No policy call at close, especially for terminal body.
        return dict(kind="case_end",case=self.case,status="ALIVE_AT_HORIZON" if self.l.alive else "TERMINAL_MISSED_UPKEEP",
                    tick=self.tick,actual_steps=self.serial,world_sha256=whash(self.w),
                    ledger=snapshot(self.l),ledger_sha256=ledger_hash(self.l),own=own_data(self.own),
                    materials=tuple(raw(self.w)[idx] for idx in MATERIAL_INDICES),
                    physical_reach=self.local,evaluator_rays=self.rays,actual_rays=self.ray_count,
                    own_travel_q_hex=float(self.travel).hex(),maintenance_events=self.maintenance_events,
                    grants=self.grants,terminal_no_further_callback=not self.l.alive)


def normalized_d(p):
    """Evaluator equality: only actual eligible NORTH material amount/status may differ at t9."""
    row=own_data(p)
    channels=[]
    for c in row["channels"]:
        d=dict(c)
        if d["label"]=="NORTH" and d["local_material"]=="D":
            d["local_stock"]=None
            d["local_status"]="LOCAL_ELIGIBLE"
        channels.append(d)
    row["channels"]=tuple(channels)
    return row


def run():
    emit_bounded(dict(kind="law",q_hex=Q.hex(),dt_hex=DT.hex(),half_hex=hexv(HALF),ray_range_q=64,
                      ray_offsets_q=OFFSETS,channels=CHANNELS,directions=DIRECTIONS,boundary_eps_hex=EPS.hex(),
                      owner_pv_binding={"B":BI},raw_order=IDS,
                      precommit_own_source="FULL_PACKET_FROM_PREVIOUS_SAME_CASE_MOUNT_OR_RETURN",
                      return_receipt_pv="REJOIN_EXACT_RAW_ROW_BY_OWNER_PV_BINDING",
                      geometry_pair_order=[(IDS[i],IDS[j]) for i,j in PAIR_ORDER],
                      swept_gap_order=MATERIALS,material_order=MATERIALS,
                      native_contact="RECONSTRUCTED_AABB_NOT_IMPULSE_RECEIPT",body_cap=CAP,
                      initial_reserve=INITIAL_RESERVE,upkeep_period=CADENCE,upkeep_unit=1,
                      upkeep_order="REAL_COMMITTED_TICK_BEFORE_GRANT",spent="IRREVERSIBLE_ABSTRACT",
                      zero_between_due="ALIVE",fixed_horizon=HORIZON,maximum_native_steps=24))
    trials=[Trial(name,stocks) for name,stocks in CASES]
    assert len({id(t.w) for t in trials})==len({id(t.physics) for t in trials})==2
    # Both real t0..t9 prefixes (including actual C grant and two due pulses)
    # before any D collection. An unexpected early terminal is retained and no
    # subsequent callback/native action is issued for that case.
    for t in trials:
        while t.tick<9 and t.l.alive:
            t.step(prefix=True)
        if t.tick<9 or not t.l.alive:
            emit_bounded(t.close_row(),case=t.case,tick=t.tick)
            stop("INVALID_PREFIX_EARLY_TERMINAL",case=t.case,tick=t.tick)
    gates=[t.gate() for t in trials]
    p,a=trials
    exact_through8=all(x[:4]==y[:4] for x,y in zip(p.prefix[:9],a.prefix[:9],strict=True))
    exact_native9=p.prefix[9][0]==a.prefix[9][0] and p.prefix[9][2:4]==a.prefix[9][2:4]
    amount_only=normalized_d(p.own)==normalized_d(a.own)
    gate_ok=all(g["valid"] for g in gates) and exact_through8 and exact_native9 and amount_only
    emit_bounded(dict(kind="prefix_gate",both_actual_prefixes_before_D_proposals=True,
                      actual_steps=sum(t.serial for t in trials),gates=gates,
                      actual_native_and_own_exact_through8=exact_through8,
                      actual_native_and_rays_exact_at9=exact_native9,
                      only_legit_D_amount_status_difference_at9=amount_only,valid=gate_ok))
    if not gate_ok:
        stop("INVALID_PREFIX_GATE",actual_steps=sum(t.serial for t in trials))
    for t in trials:
        while t.tick<HORIZON and t.l.alive:
            t.step(prefix=False)
        emit_bounded(t.close_row(),case=t.case,tick=t.tick)
    counts=[t.serial for t in trials]
    ends=[(t.l.remaining,t.l.reserve,t.l.spent,t.l.alive,t.l.missed_tick) for t in trials]
    grants=[tuple((g["material"],g["outcome"]) for g in t.grants) for t in trials]
    upkeep=[tuple((e["tick"],e["outcome"]) for e in t.maintenance_events) for t in trials]
    material_stable=all(tuple(raw(t.w)[idx] for idx in MATERIAL_INDICES)==t.initial_materials for t in trials)
    pattern=(counts==[12,12] and ends==[((0,0),1,3,True,None),((0,0),0,2,False,12)]
             and grants==[(("C","GRANTED"),("D","GRANTED"),("D","GRANTED")),(("C","GRANTED"),)]
             and upkeep==[((4,"PAID_PULSE"),(8,"PAID_PULSE"),(12,"PAID_PULSE")),
                          ((4,"PAID_PULSE"),(8,"PAID_PULSE"),(12,"MISSED_PULSE"))]
             and material_stable and all(t.travel==16 for t in trials))
    emit_bounded(dict(kind="summary",result="E62_RECURRING_BODY_NEED_COMPLETE_PENDING_EXTERNAL_AUDIT",
                      actual_resets=2,actual_steps=sum(counts),prefix_steps=sum(len(t.prefix)-1 for t in trials),
                      owner_precommits=sum(counts),fresh_owner_receipts=sum(counts),
                      actual_rays=sum(t.ray_count for t in trials),
                      actual_grants=sum(g["outcome"]=="GRANTED" for t in trials for g in t.grants),
                      paid_pulses=sum(e["outcome"]=="PAID_PULSE" for t in trials for e in t.maintenance_events),
                      missed_pulses=sum(e["outcome"]=="MISSED_PULSE" for t in trials for e in t.maintenance_events),
                      terminal_receipts=sum(not t.l.alive for t in trials),all_prefix_gates=True,
                      materials_stable=material_stable,preregistered_pattern=pattern,positive=bool(pattern),
                      case_steps=counts,case_ends=ends,case_grants=grants,case_upkeep=upkeep,
                      positive_alive_at_horizon_only=p.l.alive and p.tick==HORIZON,
                      indefinite_survival=False,simultaneous_order_experiment=False,
                      same_information_baseline="IDENTICAL_CURRENT_BODY_LOCAL_RULE",algorithm_adoption=False,
                      learning=False,formal_authority=False,global_impossibility=False,unchosen_native="NOT_RUN"))
