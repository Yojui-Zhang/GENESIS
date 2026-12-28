"""E106: finite local environmental material return; exact E62 physical source."""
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
MATERIALS=("C",)
MATERIAL_INDICES=(CI,DI)
CHANNELS=("WEST","NORTH")
DIRECTIONS=("X-","Y+")
DIRS={"X-":(-1.,0.,0.),"Y+":(0.,1.,0.)}
COMMANDS={"H":ZERO,"COLLECT_ONE":ZERO}
RAY_RANGE=64*Q
EPS=1e-5
OFFSETS=(-8,0,8)
CAP=2
INITIAL_RESERVE=2
CADENCE=4
HORIZON=16
TOKENS=("R0","R1","S0","L0")
K_TOTAL=2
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


def tracks(w):
    data=value(w)["objects"]
    return (IDS[BI],data[BI]["motion_start"],data[BI]["motion"])


def equal_except_pv(before,after):
    a,b=value(before),value(after)
    for x,y in zip(a["objects"],b["objects"],strict=True):
        x["position"],x["velocity"]=y["position"],y["velocity"]
    return a==b


# World-only abstract material location and immutable historical source records.
class Paid(NamedTuple):
    source:str
    token:str
    tick:int


class Grant(NamedTuple):
    claim:str
    source:str
    token:str
    tick:int


class Process(NamedTuple):
    source:str
    tick:int
    entries:tuple


class Pending(NamedTuple):
    process:str
    due:int
    entries:tuple


class Release(NamedTuple):
    source:str
    process:str
    tick:int
    tokens:tuple


class Ledger(NamedTuple):
    tick:int
    world_sha256:str
    reserve:tuple
    locked:tuple
    available:tuple
    waste:tuple
    pending:Pending|None
    k_remaining:int
    k_used:int
    alive:bool
    paid:tuple
    missed_tick:int|None
    grants:tuple
    process:Process|None
    release:Release|None


def hexid(s):
    return type(s) is str and len(s)==64 and all(c in "0123456789abcdef" for c in s)


def order(p):
    return (p.tick,p.source)


def snapshot(l):
    assert type(l) is Ledger and 0<=l.tick<=HORIZON and hexid(l.world_sha256)
    assert all(type(x) is tuple for x in (l.reserve,l.locked,l.available,l.waste,l.paid,l.grants))
    assert l.locked==("L0",) and len(l.reserve)<=CAP
    pend=() if l.pending is None else l.pending.entries
    locations=l.reserve+l.locked+l.available+tuple(x.token for x in l.waste)+tuple(x.token for x in pend)
    assert len(locations)==4 and len(set(locations))==4 and set(locations)==set(TOKENS)
    assert type(l.k_remaining) is int and type(l.k_used) is int and l.k_remaining in (0,2) and l.k_used in (0,2)
    assert l.k_remaining+l.k_used==K_TOTAL
    assert all(type(p) is Paid and hexid(p.source) and p.token in TOKENS[:3] and 0<p.tick<=l.tick for p in l.paid)
    assert all(type(g) is Grant and hexid(g.source) and hexid(g.claim) and g.token in TOKENS[:3]
               and 0<g.tick<=l.tick for g in l.grants)
    assert len(l.grants)<=3 and len(l.paid)<=4
    assert tuple(g.tick for g in l.grants)==tuple(sorted({g.tick for g in l.grants}))
    assert type(l.alive) is bool
    dues=tuple(range(CADENCE,l.tick+1,CADENCE))
    if l.alive:
        assert l.missed_tick is None and tuple(p.tick for p in l.paid)==dues
    else:
        assert l.missed_tick==l.tick and l.tick in dues and not l.reserve
        assert tuple(p.tick for p in l.paid)==dues[:-1] and all(g.tick<l.tick for g in l.grants)
    assert len(l.reserve)==INITIAL_RESERVE+len(l.grants)-len(l.paid)
    assert tuple(sorted(l.waste,key=order))==l.waste
    assert all(type(p) is Paid and p in l.paid for p in l.waste+pend)
    sources=[p.source for p in l.paid]+[v for g in l.grants for v in (g.claim,g.source)]
    if l.process is None:
        assert l.k_remaining==2 and l.pending is l.release is None
    else:
        p=l.process
        assert type(p) is Process and hexid(p.source) and 0<p.tick<=l.tick and l.k_used==2
        assert len(p.entries)==2 and len({e.token for e in p.entries})==2 and len({e.source for e in p.entries})==2
        assert tuple(sorted(p.entries,key=order))==p.entries and all(e in l.paid and e.tick<p.tick for e in p.entries)
        assert all(e not in l.waste for e in p.entries)  # a later paid event for the same token is distinct
        sources.append(p.source)
        if l.pending is not None:
            assert type(l.pending) is Pending and l.release is None and l.pending.process==p.source
            assert l.pending.entries==p.entries and l.pending.due==p.tick+1==l.tick+1
        else:
            r=l.release
            assert type(r) is Release and hexid(r.source) and r.process==p.source and r.tick==p.tick+1<=l.tick
            assert r.tokens==tuple(e.token for e in p.entries)
            sources.append(r.source)
    assert len(set(sources))==len(sources)
    return l._asdict()


def ledger_hash(l):
    return h(snapshot(l))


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
            assert material=="C"
            stock=len(l.available)
            status="EMPTY" if stock==0 else "AVAILABLE"
        channels.append(Channel(label,direction,tuple((offset,reading) for offset,reading,ids,tie in band),
                                status,stock,material))
    # E62 private schema unchanged: no environmental action, token ID, K/waste/pending, or evaluator hash.
    return Own("B",l.tick,raw(w)[BI],l.alive,len(l.reserve),CAP,tuple(channels),previous,maintenance,grant)


def select(p):
    """New deliberately stationary current-only H/C subset, not E62 north wandering."""
    assert type(p) is Own and p.alive and p.cap==CAP and 0<=p.reserve<=CAP
    assert tuple(c.label for c in p.channels)==CHANNELS and tuple(c.direction for c in p.channels)==DIRECTIONS
    assert unpack(p.pv)[3:]==ZERO
    if p.reserve==CAP:
        return Choice("H",None,"OWN_RESERVE_FULL")
    for c in p.channels:
        if c.local_status=="AVAILABLE":
            assert c.local_material=="C" and c.local_stock is not None and c.local_stock>0
            return Choice("COLLECT_ONE",c.label,"OWN_CURRENT_ELIGIBLE_POSITIVE")
    return Choice("H",None,"LOCAL_NO_AVAILABLE")


def source(l,p,channel):
    c,=tuple(c for c in p.channels if c.label==channel)
    fields=dict(owner="B",channel=channel,material=c.local_material,action="COLLECT_ONE",
                source_tick=l.tick,world_sha256=l.world_sha256,ledger_sha256=ledger_hash(l),
                own_sha256=h(own_data(p)))
    return Collect(**fields,source_id=h(fields))


def qualified_station(w,local):
    r=local[0]
    return bool(r["channel"]=="WEST" and r["authorized_material"]=="C" and r["eligible"]
                and r["owner_rest"] and r["material_rest"] and r["unique_center_material"]
                and r["center_distance_ok"] and r["positive_gap"]
                and float.fromhex(r["center_reading"])==12*Q and float.fromhex(r["gap_hex"])==4*Q
                and w.objects[BI].velocity==w.objects[CI].velocity==ZERO)


def check_collect(proposal,l,p,local):
    assert type(proposal) is Collect and type(p) is Own
    if proposal.channel!="WEST" or proposal.material!="C" or proposal.owner!=p.owner or p.owner!="B":
        return False
    if proposal!=source(l,p,proposal.channel) or any(g.claim==proposal.source_id for g in l.grants):
        return False
    c=p.channels[0]
    return bool(l.alive and p.alive and p.reserve==len(l.reserve)<CAP and p.cap==CAP
                and c.local_material=="C" and c.local_status=="AVAILABLE"
                and c.local_stock==len(l.available)>0 and local[0]["eligible"])


class Trial:
    def __init__(self):
        self.physics=ReferencePhysics()
        self.w=make_world()
        self.tick=self.serial=0
        self.ray_count=6
        self.receipts=1
        admit(self.w)
        self.initial_raw=raw(self.w)
        self.l=Ledger(0,whash(self.w),("R0","R1"),("L0",),("S0",),(),None,2,0,True,(),None,(),None,None)
        snapshot(self.l)
        self.rays=actual_rays(self.w)
        self.local=reach(self.w,self.rays)
        assert qualified_station(self.w,self.local) and not self.local[1]["eligible"]
        self.own=packet(self.w,self.l,self.rays,self.local,"INIT","NONE","NONE")
        emit_bounded(dict(kind="mount",tick=0,world=value(self.w),raw=raw(self.w),
                          world_sha256=whash(self.w),ledger=snapshot(self.l),ledger_sha256=ledger_hash(self.l),
                          own=own_data(self.own),own_sha256=h(own_data(self.own)),evaluator_rays=self.rays,
                          physical_reach=self.local,geometry_gaps=geometry_gaps(self.w)))

    def verify_current(self):
        assert self.tick==self.serial==self.l.tick==self.own.tick<HORIZON and self.l.alive
        assert self.l.world_sha256==whash(self.w) and raw(self.w)==self.initial_raw
        admit(self.w)
        snapshot(self.l)
        assert self.local==reach(self.w,self.rays) and qualified_station(self.w,self.local) and not self.local[1]["eligible"]
        assert self.own==packet(self.w,self.l,self.rays,self.local,self.own.previous,self.own.maintenance,self.own.grant)

    def invalid_return(self,result,req,before,reason,checks,post_rays,post_local):
        emit(dict(kind="invalid_native_return",tick=self.tick+1,source_sha256=before,request_sha256=req,
                  returned_sha256=whash(result),raw=raw(result),old_ledger=snapshot(self.l),
                  old_ledger_sha256=ledger_hash(self.l),no_coherent_commit=True,reason=reason,
                  checks=checks,post_rays=post_rays,post_reach=post_local),RETURN_BOUND)
        stop("INVALID_RETURN",tick=self.tick+1,actual_step_retained=True,no_coherent_commit=True)

    def step(self):
        self.verify_current()
        w,l,own=self.w,self.l,self.own
        before=whash(w); old_hash=ledger_hash(l); own_hash=h(own_data(own))
        choice=select(own)
        selected=choice.action
        assert selected in COMMANDS and self.l is l and self.own is own and whash(w)==before
        proposal=source(l,own,choice.channel) if selected=="COLLECT_ONE" else None
        if proposal is not None and not check_collect(proposal,l,own,self.local):
            stop("INVALID_PRECOMMIT_SOURCE",tick=self.tick+1,claim=proposal._asdict())
        request=w.model_copy(deep=True)
        request.objects[BI].motion=[Keyframe(time=0,velocity=COMMANDS[selected])]
        request.objects[BI].motion_start=self.tick*DT
        a,b=value(w),value(request)
        a["objects"][BI]["motion"]=b["objects"][BI]["motion"]
        a["objects"][BI]["motion_start"]=b["objects"][BI]["motion_start"]
        assert a==b and raw(w)==raw(request)
        req=whash(request)
        pre=dict(kind="precommit",tick=self.tick+1,source_sha256=before,request_sha256=req,
                 ledger_sha256=old_hash,old_ledger=snapshot(l),own_sha256=own_hash,choice=choice._asdict(),
                 collect=None if proposal is None else proposal._asdict(),accepted_track=tracks(request),
                 pre_reach=self.local,time_hex=float(self.tick*DT).hex())
        npre=len(canon(pre))+1
        assert npre<=ROW_CAP
        reserve(npre+RETURN_BOUND,tick=self.tick+1)
        emit(pre)
        self.serial+=1
        try:
            result=self.physics.step(request,self.tick*DT)
        except Exception as exc:
            emit(dict(kind="native_exception",tick=self.serial,source_sha256=before,
                      request_sha256=req,reason=type(exc).__name__),RETURN_BOUND)
            raise
        after=whash(result)
        checks=post_rays=post_local=None
        try:
            admit(result)
            old,new=w.objects[BI],result.objects[BI]
            clear=tuple(float(swept_gap(old,new,w.objects[idx],result.objects[idx])).hex()
                        for idx in MATERIAL_INDICES)
            checks=dict(native_source=result is not w and result is not request and whash(w)==before
                        and whash(request)==req and equal_except_pv(request,result),
                        owner_unimpeded=new.position==old.position and new.velocity==ZERO,
                        owner_swept_clear=all(float.fromhex(v)>0 for v in clear),
                        pair_positive=all(float.fromhex(v)>0 for v in geometry_gaps(result)),
                        all_raw_unchanged=raw(result)==self.initial_raw,
                        old_ledger_unchanged=self.l is l and self.own is own)
            post_rays=actual_rays(result)
            post_local=reach(result,post_rays)
            self.ray_count+=6
            checks["station_qualified"]=qualified_station(w,self.local) and qualified_station(result,post_local)
            checks["D_unallocated"]=not self.local[1]["eligible"] and not post_local[1]["eligible"]
            if proposal is not None:
                checks["collect_revalidation"]=check_collect(proposal,l,own,self.local) and post_local[0]["authorized_material"]==proposal.material
            assert all(checks.values())
            new_l,events,maintenance,grant=self.adjudicate(l,proposal,before,req,after,old_hash,own_hash,post_local)
            fresh=packet(result,new_l,post_rays,post_local,selected,maintenance,grant)
            ret=dict(kind="return",tick=new_l.tick,source_sha256=before,request_sha256=req,returned_sha256=after,
                     raw=raw(result),own_receipt=receipt_data(fresh),own_sha256=h(own_data(fresh)),
                     swept_gap_hex=clear,geometry_gaps=geometry_gaps(result),evaluator_rays=post_rays,
                     post_reach=post_local,old_ledger_sha256=old_hash,ledger=snapshot(new_l),
                     ledger_sha256=ledger_hash(new_l),events=events,checks=checks,
                     terminal_receipt=not new_l.alive,zero_reserve_alive=not new_l.reserve and new_l.alive)
            assert len(canon(ret))+1<=RETURN_BOUND
        except (AssertionError,ValueError,TypeError,KeyError,IndexError) as exc:
            self.invalid_return(result,req,before,type(exc).__name__+":"+str(exc)[:160],checks,post_rays,post_local)
        self.w,self.l,self.tick=result,new_l,new_l.tick
        self.own,self.rays,self.local=fresh,post_rays,post_local
        self.receipts+=1
        emit(ret,RETURN_BOUND)

    def adjudicate(self,l,proposal,before,req,after,old_hash,own_hash,post_local):
        # Only called after actual source/rest/physics revalidation above.
        t=l.tick+1
        assert t==self.serial and old_hash==ledger_hash(l)
        station=(h(self.local[0]),h(post_local[0]))
        assert self.local[0]["authorized_material"]==post_local[0]["authorized_material"]=="C"
        reserve_tokens=list(l.reserve); avail=list(l.available); waste=list(l.waste)
        paid=list(l.paid); grants=list(l.grants)
        pending,process,release=l.pending,l.process,l.release
        remaining,used=l.k_remaining,l.k_used
        alive,missed=l.alive,l.missed_tick
        maintenance,grant="NOT_DUE","NO_OWN_COLLECT"
        events=[]
        # R1: actual old reserve due. The local capture is after the real native return.
        if t%CADENCE==0:
            if l.reserve:
                token=reserve_tokens.pop(0)
                sid=h(("PAID_C_CAPTURE",t,before,req,after,old_hash,own_hash,station,token))
                p=Paid(sid,token,t)
                paid.append(p); waste.append(p)
                maintenance="PAID_PULSE"
                events.append(("PAID_C_CAPTURE",p))
            else:
                alive=False; missed=t
                maintenance="MISSED_PULSE"
                events.append(("MISSED_PULSE",t))
        # R4: actor claim uses only OLD committed available FIFO, before any later release.
        if proposal is not None:
            if not alive:
                grant="NO_GRANT_TERMINAL_UPKEEP"
            elif len(reserve_tokens)>=CAP:
                grant="NO_GRANT_RESERVE_FULL"
            elif not l.available:
                grant="NO_GRANT_NO_STOCK"
            else:
                assert avail and avail[0]==l.available[0]
                token=avail.pop(0)
                sid=h(("GRANT",proposal.source_id,t,after,token))
                g=Grant(proposal.source_id,sid,token,t)
                grants.append(g); reserve_tokens.append(token)
                grant="GRANTED"
                events.append(("GRANT",g))
            if grant!="GRANTED": events.append(("DENIED_GRANT",proposal.source_id,grant))
        # R2: independent station environment law, only OLD committed waste, not actor/clock goal.
        if l.pending is None and len(l.waste)>=2 and l.k_remaining>=2:
            entries=tuple(sorted(l.waste,key=order)[:2])
            assert len(entries)==2 and all(p.tick<t and p in l.paid and p in waste for p in entries)
            sid=h(("PROCESS2",t,before,req,after,old_hash,station,entries))
            assert process is None and release is None and remaining==2 and used==0
            for p in entries: waste.remove(p)
            remaining-=2; used+=2
            process=Process(sid,t,entries)
            pending=Pending(sid,t+1,entries)
            events.append(("PROCESS2",process,pending.due,remaining,used))
        # R3: OLD pending only, due next actual cut, AFTER actor grant. New pending cannot release now.
        if l.pending is not None:
            assert pending==l.pending and l.pending.due==t and release is None
            tokens=tuple(p.token for p in l.pending.entries)
            sid=h(("RELEASE",t,before,req,after,old_hash,station,l.pending.process,tokens))
            release=Release(sid,l.pending.process,t,tokens)
            avail.extend(tokens); pending=None
            events.append(("RELEASE",release))
        new_l=Ledger(t,after,tuple(reserve_tokens),l.locked,tuple(avail),tuple(waste),pending,
                     remaining,used,alive,tuple(paid),missed,tuple(grants),process,release)
        snapshot(new_l)
        return new_l,tuple(events),maintenance,grant


def run():
    emit_bounded(dict(kind="law",q_hex=Q.hex(),dt_hex=DT.hex(),half_hex=hexv(HALF),ray_range_q=64,
                      ray_offsets_q=OFFSETS,channels=CHANNELS,directions=DIRECTIONS,boundary_eps_hex=EPS.hex(),
                      owner_pv_binding={"B":BI},raw_order=IDS,physical_passive=("C","D"),allocated_station="C",
                      geometry_pair_order=[(IDS[i],IDS[j]) for i,j in PAIR_ORDER],swept_gap_order=("C","D"),
                      initial_tokens=TOKENS,body_cap=CAP,initial_reserve=INITIAL_RESERVE,upkeep_period=CADENCE,
                      K_total=K_TOTAL,finite_cap=HORIZON,
                      order="actual native return / old due + capture / old available FIFO grant / old waste PROCESS2 / old pending release",
                      material="separate abstract token locations, cumulative paid not stock; no energy claim",
                      source="prior immutable world/ledger/own and actual returned geometry; ordered token IDs evaluator only",
                      paid_id="h((PAID_C_CAPTURE,t,oldworld,request,returned,oldledger,ownhash,(pre_reach_hash,post_reach_hash),token))",
                      grant_id="h((GRANT,claim_source,t,returned,token))",
                      process_id="h((PROCESS2,t,oldworld,request,returned,oldledger,(pre_reach_hash,post_reach_hash),ordered_prior_paid))",
                      release_id="h((RELEASE,t,oldworld,request,returned,oldledger,(pre_reach_hash,post_reach_hash),old_process_id,tokens))",
                      actor="stationary current H/C subset; no PROCESS choice or hidden lineage",
                      return_receipt_pv="REJOIN_EXACT_RAW_ROW_BY_OWNER_PV_BINDING"))
    t=Trial()
    while t.tick<HORIZON and t.l.alive:
        t.step()
    l=t.l
    # Evaluator-only result gates; never actor, native or processing trigger inputs.
    coherent=bool(t.tick==t.serial==l.tick and t.receipts==t.tick+1 and t.ray_count==6*(t.tick+1)
                  and l.world_sha256==whash(t.w) and raw(t.w)==t.initial_raw)
    r1=bool(len(l.paid)>=2)
    r2=bool(l.process is not None and l.k_used==2 and all(p in l.paid and p.tick<l.process.tick for p in l.process.entries))
    r3=bool(r2 and l.release is not None and l.release.tick==l.process.tick+1)
    recovered=tuple(g for g in l.grants if r3 and g.tick>l.release.tick and g.token in l.release.tokens)
    r4=bool(r3 and set(g.token for g in recovered)==set(l.release.tokens)
            and any(p.token==g.token and p.tick>g.tick for p in l.paid for g in recovered))
    pattern=bool(coherent and t.tick==16 and l.alive and l.reserve==("R1",) and l.locked==("L0",)
                 and not l.available and l.pending is None and tuple(p.token for p in l.waste)==("S0","R0")
                 and l.k_remaining==0 and l.k_used==2 and tuple((p.token,p.tick) for p in l.paid)==(("R0",4),("R1",8),("S0",12),("R0",16))
                 and tuple((g.token,g.tick) for g in l.grants)==(("S0",5),("R0",11),("R1",13))
                 and r1 and r2 and r3 and r4 and l.process.tick==9 and l.release.tick==10
                 and tuple((p.token,p.tick) for p in l.process.entries)==(("R0",4),("R1",8)))
    emit_bounded(dict(kind="summary",result="E106_FINITE_MATERIAL_CYCLE_RESULT_PENDING_EXTERNAL_AUDIT",
                      status="RIGHT_CENSORED_ALIVE" if l.alive else "TERMINAL_MISSED_UPKEEP",
                      actual_native_steps=t.serial,owner_precommits=t.tick,fresh_owner_receipts=t.tick,
                      owner_packets=t.receipts,actual_rays=t.ray_count,terminal_receipts=int(not l.alive),
                      R0=coherent,R1=r1,R2=r2,R3=r3,R4=r4,R5="NOT_ATTEMPTED",
                      hand_pattern=pattern,final_ledger=snapshot(l),final_ledger_sha256=ledger_hash(l),
                      scope="finite abstract material return, H/C simple tie, no energy/learning or indefinite life claim"))
