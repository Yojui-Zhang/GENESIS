"""E63 research-only actual owner retirement, retained physical ID and delayed return."""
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
IDS=("A","B","D")
OWNERS=("A","B")
MATERIALS=("A","B","D")
FORWARD=("X+","Y+")
DIRS={"X+":(1.,0.,0.),"Y+":(0.,1.,0.)}
COMMANDS={"H":ZERO,"X+":(2.,0.,0.),"Y+":(0.,2.,0.),"COLLECT_ONE":ZERO}
RAY_RANGE=64*Q
EPS=1e-5
OFFSETS=(-8,0,8)
CAP=2
INITIAL_RESERVES=(1,2)
CADENCE=4
HORIZON=12
CASES=(("POSITIVE",(2,1)),("ADVERSE",(0,1)))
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


class Own(NamedTuple):
    owner:str
    tick:int
    pv:tuple
    alive:bool
    reserve:int
    cap:int
    forward:str
    rays:tuple  # own (offset_q, actual bounded float.hex or NO_RETURN)
    local_status:str
    local_stock:int | None
    local_material:str | None
    previous:str
    maintenance:str
    grant:str


class Ledger(NamedTuple):
    tick:int
    world_sha256:str
    initial_locked:tuple
    reserves:tuple
    locked:tuple
    stocks:tuple  # A, B, D identity cells. Live A/B are locked and never available.
    spent:int
    retired:tuple  # actual retirement tick or None for each owner
    paid:tuple     # (owner, actual due tick)
    missed:tuple   # (owner, actual due tick)
    released:tuple # (actual retired material, later actual release tick)
    accepted:tuple # (unique source_id, owner, material, actual grant tick)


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
    action:str
    reason:str


def own_data(p):
    return None if p is None else p._asdict()


def receipt_data(p):
    if p is None:
        return None
    d=p._asdict()
    del d["pv"]
    return d


def alive(l,i):
    return l.retired[i] is None


def snapshot(l):
    assert type(l) is Ledger and l.initial_locked in ((2,1),(0,1))
    assert 0<=l.tick<=HORIZON and len(l.world_sha256)==64
    assert len(l.reserves)==len(l.locked)==len(l.retired)==2 and len(l.stocks)==3
    assert all(type(x) is int and x>=0 for x in (*l.reserves,*l.locked,*l.stocks,l.spent))
    assert all(r<=CAP for r in l.reserves)
    total=sum(INITIAL_RESERVES)+sum(l.initial_locked)
    assert sum(l.reserves)+sum(l.locked)+sum(l.stocks)+l.spent==total
    assert len(l.paid)==l.spent and len(set(l.paid))==len(l.paid)
    assert len(set(l.missed))==len(l.missed)
    assert all(o in OWNERS and t in range(CADENCE,l.tick+1,CADENCE) for o,t in (*l.paid,*l.missed))
    assert all(o in OWNERS and t in range(1,l.tick+1) for o,t in l.released)
    assert len(set(l.released))==len(l.released)
    assert all(len(sid)==64 and o in OWNERS and m in MATERIALS and 1<=t<=l.tick
               for sid,o,m,t in l.accepted)
    assert len({sid for sid,o,m,t in l.accepted})==len(l.accepted)
    for i,o in enumerate(OWNERS):
        retirement=l.retired[i]
        end=l.tick if retirement is None else retirement
        dues=tuple(range(CADENCE,end+1,CADENCE))
        paid=tuple(t for name,t in l.paid if name==o)
        missed=tuple(t for name,t in l.missed if name==o)
        release=tuple(t for name,t in l.released if name==o)
        grants=tuple(t for sid,name,m,t in l.accepted if name==o)
        if retirement is None:
            assert paid==dues and missed==() and release==() and l.stocks[i]==0
        else:
            assert retirement in range(CADENCE,l.tick+1,CADENCE)
            assert paid==dues[:-1] and missed==(retirement,) and l.reserves[i]==0
            assert all(t<retirement for t in grants)
            # Exact one unit per later true cut, never on death cut.
            assert release==tuple(range(retirement+1,min(l.tick,retirement+l.initial_locked[i])+1))
        assert l.reserves[i]==INITIAL_RESERVES[i]+len(grants)-len(paid)
        assert l.locked[i]+len(release)==l.initial_locked[i]
    for j,m in enumerate(MATERIALS):
        releases=sum(name==m for name,t in l.released)
        debits=sum(material==m for sid,o,material,t in l.accepted)
        assert l.stocks[j]+debits==releases  # no initial available stock, D always empty
    assert all(m in OWNERS and l.retired[OWNERS.index(m)] is not None
               and t>l.retired[OWNERS.index(m)] for sid,o,m,t in l.accepted)
    return dict(owners=OWNERS,materials=MATERIALS,tick=l.tick,world_sha256=l.world_sha256,
                total=total,initial_reserves=INITIAL_RESERVES,initial_locked=l.initial_locked,
                reserves=l.reserves,cap=CAP,locked=l.locked,stocks=l.stocks,spent=l.spent,
                retired=l.retired,alive=tuple(alive(l,i) for i in range(2)),
                paid=l.paid,missed=l.missed,released=l.released,accepted=l.accepted)


def ledger_hash(l):
    return h(snapshot(l))


def make_world():
    coords=((0,0),(16,-20),(36,0))
    return World(definitions={"box":Definition(parts=[Part(id="body",primitive="box",half=HALF)])},
        objects=[Object(id=name,kind="box",position=(x*Q,y*Q,1.),velocity=ZERO,
                        mass=1,restitution=0,dynamic=True,drive_acceleration=64,
                        agent=AgentState(mode="idle") if i<2 else None)
                 for i,(name,(x,y)) in enumerate(zip(IDS,coords,strict=True))],
        dt=DT,environment=Environment(gravity=ZERO,ground_enabled=False))


def admit(w,roles):
    assert w.version==2 and w.dt==DT and w.environment.gravity==ZERO and not w.environment.ground_enabled
    assert tuple(w.definitions)==("box",) and tuple(o.id for o in w.objects)==IDS
    d=w.definitions["box"]
    assert len(d.parts)==1 and not d.joints and not d.emotion_motors
    p=d.parts[0]
    assert p.id=="body" and p.primitive=="box" and p.visible and p.collision and p.half==HALF
    assert p.offset==p.rotation==ZERO and p.joint is p.mesh is p.sdf is None
    assert len(roles)==2
    for i,o in enumerate(w.objects):
        assert o.kind=="box" and o.dynamic and o.mass==1 and o.restitution==0
        assert o.position[2]==1 and o.velocity[2]==0 and o.scale==(1.,)*3
        assert o.rotation==o.angular_velocity==ZERO and not o.motion_loop and not o.motors
        assert o.drive_acceleration==64 and not o.part_materials and not o.morph_weights
        assert all(math.isfinite(float(v)) for v in (*o.position,*o.velocity))
        assert all(abs(float(v))<=2 for v in (*o.position[:2],*o.velocity[:2]))
        if i<2 and roles[i]:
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


def actual_rays(w,observe):
    """Actual single forward three-ray band per active-at-start owner only."""
    before=whash(w)
    geo=ReferenceGeometry()
    surfaces=[]
    for o in w.objects:
        s,=geo.surfaces(o,w.definitions[o.kind])
        assert s.primitive=="box" and s.visible and s.collision
        assert np.isfinite(s.center).all() and np.isfinite(s.half).all() and (s.half>0).all()
        surfaces.append((o.id,s))
    result=[]
    for i,enabled in enumerate(observe):
        if not enabled:
            result.append(None)
            continue
        origin=np.asarray(w.objects[i].position,dtype=float)
        direction=FORWARD[i]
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
        result.append(tuple(band))
    assert whash(w)==before
    return tuple(result)


def reach(w,rays,roles):
    """Trusted center-source eligibility with actual living-vs-retired role."""
    result=[]
    for i,band in enumerate(rays):
        if band is None:
            result.append(None)
            continue
        body=w.objects[i]
        assert tuple(x[0] for x in band)==OFFSETS
        _,reading,ids,tie=band[1]
        unique=len(ids)==1 and not tie and reading!="NO_RETURN"
        candidate=ids[0] if unique else None
        material_role=(candidate=="D" or (candidate in OWNERS and not roles[OWNERS.index(candidate)]))
        distance_ok=reading!="NO_RETURN" and 8*Q<float.fromhex(reading)<=12*Q
        gap=None
        material_rest=False
        if candidate is not None:
            target=w.objects[IDS.index(candidate)]
            gap=signed_gap(body,target)
            material_rest=target.velocity==ZERO
        local=body.velocity==ZERO and unique and material_role and distance_ok and material_rest and gap is not None and gap>0
        result.append(dict(owner=OWNERS[i],owner_rest=body.velocity==ZERO,center_unique=unique,
                           center_candidate=candidate,center_material_role=material_role,
                           material_rest=material_rest,center_distance_ok=distance_ok,
                           center_reading=reading,positive_gap=gap is not None and gap>0,
                           gap_hex=None if gap is None else float(gap).hex(),eligible=bool(local),
                           authorized_material=candidate if local else None))
    return tuple(result)


def packet(w,l,rays,local,i,previous,maintenance,grant):
    assert l.world_sha256==whash(w)
    band,gate=rays[i],local[i]
    assert band is not None and gate is not None
    material=gate["authorized_material"]
    if not gate["eligible"]:
        assert material is None
        status,stock="UNAVAILABLE",None
    else:
        assert material in MATERIALS
        stock=l.stocks[MATERIALS.index(material)]
        status="EMPTY" if stock==0 else "AVAILABLE"
    return Own(OWNERS[i],l.tick,raw(w)[i],alive(l,i),l.reserves[i],CAP,FORWARD[i],
               tuple((offset,reading) for offset,reading,ids,tie in band),
               status,stock,material,previous,maintenance,grant)


def width_clear(p):
    assert tuple(x[0] for x in p.rays)==OFFSETS
    return all(reading=="NO_RETURN" or 12*Q<float.fromhex(reading)<=RAY_RANGE for offset,reading in p.rays)


def select(p):
    """Single-owner current body, own forward percept and local eligible cell only."""
    assert type(p) is Own and p.alive and p.cap==CAP and 0<=p.reserve<=p.cap
    assert p.forward in ("X+","Y+")
    x,y,z,vx,vy,vz=unpack(p.pv)
    assert z==1 and (vx,vy,vz) in (ZERO,COMMANDS[p.forward])
    assert (p.local_status=="UNAVAILABLE" and p.local_material is None and p.local_stock is None or
            p.local_status=="EMPTY" and type(p.local_material) is str and p.local_stock==0 or
            p.local_status=="AVAILABLE" and type(p.local_material) is str
            and type(p.local_stock) is int and p.local_stock>0)
    if p.reserve==p.cap:
        return Choice("H","OWN_RESERVE_FULL")
    if p.local_status=="AVAILABLE":
        assert (vx,vy,vz)==ZERO
        return Choice("COLLECT_ONE","OWN_CURRENT_LOCAL_AVAILABLE")
    if width_clear(p):
        return Choice(p.forward,"OWN_NEED_AND_FORWARD_WIDTH_CLEAR")
    if (vx,vy,vz)!=ZERO:
        return Choice("H","BRAKE_AT_ACTUAL_WIDTH_LIMIT")
    return Choice("H","LOCAL_NO_KNOWN_RECOVERY_WHILE_ALIVE")


def source(l,p):
    fields=dict(owner=p.owner,material=p.local_material,action="COLLECT_ONE",source_tick=l.tick,
                world_sha256=l.world_sha256,ledger_sha256=ledger_hash(l),own_sha256=h(own_data(p)))
    return Collect(**fields,source_id=h(fields))


def check_collect(proposal,l,p,local):
    assert type(proposal) is Collect and type(p) is Own
    d=proposal._asdict()
    sid=d.pop("source_id")
    if sid!=h(d) or proposal.owner!=p.owner or p.owner not in OWNERS or proposal.action!="COLLECT_ONE":
        return "INVALID_SOURCE"
    if (proposal.source_tick!=l.tick or proposal.world_sha256!=l.world_sha256
            or proposal.ledger_sha256!=ledger_hash(l) or proposal.own_sha256!=h(own_data(p))):
        return "STALE_SOURCE"
    if any(sid==old for old,o,m,t in l.accepted):
        return "ALREADY_CONSUMED"
    i=OWNERS.index(p.owner)
    if not alive(l,i) or not p.alive:
        return "TERMINAL_BODY"
    if proposal.material!=p.local_material:
        return "WRONG_LOCAL_MATERIAL"
    gate=local[i]
    if p.local_status=="UNAVAILABLE":
        assert p.local_stock is None and p.local_material is None and not gate["eligible"]
        return "UNAVAILABLE"
    if not gate["eligible"] or p.local_material!=gate["authorized_material"] or p.local_material not in MATERIALS:
        return "INVALID_SOURCE"
    stock=l.stocks[MATERIALS.index(p.local_material)]
    if p.local_status=="EMPTY":
        assert p.local_stock==stock==0
        return "NO_STOCK"
    if p.local_status!="AVAILABLE" or p.local_stock!=stock or stock<1:
        return "INVALID_SOURCE"
    if l.reserves[i]>=CAP and (l.tick+1)%CADENCE!=0:
        return "RESERVE_FULL"
    assert p.reserve==l.reserves[i] and p.cap==CAP
    return "ACCEPT"


def tracks(w,active):
    data=value(w)["objects"]
    return tuple((IDS[i],data[i]["motion_start"],data[i]["motion"]) for i in range(2) if active[i])


def equal_except_pv(before,after):
    a,b=value(before),value(after)
    for x,y in zip(a["objects"],b["objects"],strict=True):
        x["position"],x["velocity"]=y["position"],y["velocity"]
    return a==b


def retire_roles(native,terminals):
    """Exact declared control-only role patch, actual native body identity retained."""
    if not terminals:
        return native,()
    committed=native.model_copy(deep=True)
    old,new=value(native),None
    patches=[]
    for i in terminals:
        obj=committed.objects[i]
        assert obj.id==OWNERS[i] and obj.agent is not None and obj.velocity==ZERO
        obj.agent=None
        obj.motion=[]
        obj.motion_start=0
    new=value(committed)
    for i in terminals:
        before={k:old["objects"][i][k] for k in ("agent","motion","motion_start")}
        after={k:new["objects"][i][k] for k in ("agent","motion","motion_start")}
        assert after==dict(agent=None,motion=[],motion_start=0)
        patches.append(dict(owner=OWNERS[i],index=i,before=before,after=after))
        for key,v in after.items():
            old["objects"][i][key]=v
    assert old==new and raw(native)==raw(committed)
    return committed,tuple(patches)


class Trial:
    """Trusted evaluator, actual physical owner role, immutable coherent token ledger."""
    def __init__(self,name,locked):
        self.case=name
        self.physics=ReferencePhysics()
        self.w=make_world()
        self.tick=0
        self.serial=0
        self.travel=[0.,0.]
        self.ray_count=0
        self.callbacks=0
        self.receipts=0
        self.terminal_receipts=0
        self.initial_d=raw(self.w)[2]
        self.retained_terminal_raw={}
        self.maintenance_events=[]
        self.release_events=[]
        self.grant_events=[]
        admit(self.w,(True,True))
        self.l=Ledger(0,whash(self.w),locked,INITIAL_RESERVES,locked,(0,0,0),0,
                      (None,None),(),(),(),())
        snapshot(self.l)
        self.rays=actual_rays(self.w,(True,True))
        self.ray_count+=6
        self.local=reach(self.w,self.rays,(True,True))
        self.own=tuple(packet(self.w,self.l,self.rays,self.local,i,"INIT","NONE","NONE") for i in range(2))
        self.prefix=[self.prefix_record()]
        emit_bounded(dict(kind="mount",case=self.case,tick=0,world=value(self.w),raw=raw(self.w),
                          world_sha256=whash(self.w),ledger=snapshot(self.l),ledger_sha256=ledger_hash(self.l),
                          own=[own_data(p) for p in self.own],evaluator_rays=self.rays,
                          physical_reach=self.local,geometry_gaps=geometry_gaps(self.w)),case=self.case,tick=0)

    def prefix_record(self):
        return (raw(self.w),tuple(None if p is None else canon(own_data(p)) for p in self.own),
                canon(self.rays),whash(self.w),self.l.reserves,self.l.retired,self.l.spent,
                self.l.stocks)

    def verify_current(self):
        assert self.tick==self.serial==self.l.tick and self.l.world_sha256==whash(self.w)
        snapshot(self.l)
        active=tuple(alive(self.l,i) for i in range(2))
        admit(self.w,active)
        assert self.local==reach(self.w,self.rays,active)
        for i,p in enumerate(self.own):
            if active[i]:
                assert p is not None and p.alive and p.tick==self.tick
                assert p==packet(self.w,self.l,self.rays,self.local,i,p.previous,p.maintenance,p.grant)
            else:
                assert i in self.retained_terminal_raw and raw(self.w)[i]==self.retained_terminal_raw[i]
                if self.l.retired[i]==self.tick:
                    assert p is not None and not p.alive and p.tick==self.tick
                else:
                    assert p is None and self.rays[i] is None
        return active

    def invalid_return(self,result,req,before,reason,extra=None):
        emit(dict(kind="invalid_native_return",case=self.case,tick=self.tick+1,source_sha256=before,
                  request_sha256=req,native_return_sha256=whash(result),raw=raw(result),
                  old_ledger=snapshot(self.l),old_ledger_sha256=ledger_hash(self.l),
                  no_grant=True,no_coherent_accounting_commit=True,reason=reason,details=extra),RETURN_BOUND)
        stop("INVALID_RETURN",case=self.case,tick=self.tick+1,actual_step_retained=True,no_grant=True)

    def step(self,prefix):
        assert self.tick==self.serial and self.tick<HORIZON
        active=self.verify_current()
        assert any(active)
        w,l=self.w,self.l
        before=whash(w)
        own=self.own
        # No callback or policy evaluation for any already terminal owner.
        choices=tuple(select(own[i]) if active[i] else None for i in range(2))
        selected=tuple(c.action if c is not None else None for c in choices)
        assert self.l is l and self.own is own and whash(w)==before
        assert all((selected[i] is not None)==active[i] for i in range(2))
        proposals=tuple(source(l,own[i]) if selected[i]=="COLLECT_ONE" else None for i in range(2))
        if prefix and any(p is not None for p in proposals):
            stop("INVALID_PREMATURE_GRANT",case=self.case,tick=self.tick)
        # This fixed family has one recovery claimant after actual A retirement;
        # no unregistered simultaneous contention extension in unexpected case.
        if sum(p is not None for p in proposals)>1:
            stop("INVALID_UNADMITTED_CONTENTION",case=self.case,tick=self.tick)
        validations=tuple(check_collect(p,l,own[i],self.local) if p is not None else "NO_OWN_CLAIM"
                          for i,p in enumerate(proposals))
        if any(p is not None and validations[i]!="ACCEPT" for i,p in enumerate(proposals)):
            stop("INVALID_PRECOMMIT_SOURCE",case=self.case,tick=self.tick,validations=validations)
        request=w.model_copy(deep=True)
        for i,cmd in enumerate(selected):
            if cmd is None:
                assert request.objects[i].agent is None and not request.objects[i].motion
                continue
            request.objects[i].motion=[Keyframe(time=0,velocity=COMMANDS[cmd])]
            request.objects[i].motion_start=self.tick*DT
        a,b=value(w),value(request)
        for i,enabled in enumerate(active):
            if enabled:
                a["objects"][i]["motion"]=b["objects"][i]["motion"]
                a["objects"][i]["motion_start"]=b["objects"][i]["motion_start"]
        assert a==b and raw(w)==raw(request)
        req=whash(request)
        pre=dict(kind="precommit",case=self.case,tick=self.tick+1,phase="PREFIX" if prefix else "RECOVERY",
                 source_sha256=before,request_sha256=req,ledger_sha256=ledger_hash(l),
                 old_ledger=snapshot(l),active=active,
                 own_sha256=[h(own_data(own[i])) if active[i] else None for i in range(2)],
                 choices=[None if c is None else c._asdict() for c in choices],
                 collect=[None if p is None else p._asdict() for p in proposals],
                 prevalidations=validations,accepted_tracks=tracks(request,active),
                 pre_reach=[self.local[i] if active[i] else None for i in range(2)],
                 time_hex=float(self.tick*DT).hex())
        npre=len(canon(pre))+1
        assert npre<=ROW_CAP
        reserve(npre+RETURN_BOUND,case=self.case,tick=self.tick+1,phase="PREFIX" if prefix else "RECOVERY")
        emit(pre)
        self.callbacks+=sum(active)
        self.serial+=1
        native=self.physics.step(request,self.tick*DT)
        native_hash=whash(native)
        try:
            admit(native,active)
        except AssertionError:
            self.invalid_return(native,req,before,"NATIVE_ADMISSION")
        travel=[]
        unimpeded=[]
        clears=[]
        for i,cmd in enumerate(selected):
            old,new=w.objects[i],native.objects[i]
            v=ZERO if cmd is None else COMMANDS[cmd]
            expected=tuple(old.position[j]+v[j]*DT for j in range(3))
            unimpeded.append(new.position==expected and new.velocity==v)
            travel.append(sum(abs(new.position[j]-old.position[j]) for j in (0,1))/Q)
            clears.append(tuple(float(swept_gap(old,new,w.objects[k],native.objects[k])).hex()
                                for k in range(len(IDS)) if k!=i))
        checks=dict(native_source=native is not w and native is not request and whash(w)==before
                    and whash(request)==req and equal_except_pv(request,native),
                    owners_unimpeded=all(unimpeded),
                    owners_swept_clear=all(float.fromhex(x)>0 for band in clears for x in band),
                    owner_travel=all(travel[i]==(4 if selected[i]==FORWARD[i] else 0) for i in range(2)),
                    D_unchanged=raw(native)[2]==self.initial_d,
                    prior_retired_body_unchanged=all(raw(native)[i]==pv for i,pv in self.retained_terminal_raw.items()),
                    old_ledger_unchanged=self.l is l)
        try:
            post_rays=actual_rays(native,active)
            native_reach=reach(native,post_rays,active)
        except AssertionError:
            self.invalid_return(native,req,before,"INVALID_ACTUAL_RAY_ORIGIN_OR_RETURN",
                                dict(checks=checks,swept_gap_hex=clears))
        self.ray_count+=3*sum(active)
        revalidated=[]
        for i,p in enumerate(proposals):
            if p is None:
                revalidated.append(True)
                continue
            pre_gate,post_gate=self.local[i],native_reach[i]
            old,new=w.objects[i],native.objects[i]
            target_idx=IDS.index(p.material)
            revalidated.append(validations[i]=="ACCEPT" and check_collect(p,l,own[i],self.local)=="ACCEPT"
                               and pre_gate["eligible"] and post_gate["eligible"]
                               and pre_gate["authorized_material"]==post_gate["authorized_material"]==p.material
                               and old.position==new.position and old.velocity==new.velocity==ZERO
                               and raw(w)[target_idx]==raw(native)[target_idx])
        checks["all_collect_revalidation"]=all(revalidated)
        if not all(checks.values()):
            self.invalid_return(native,req,before,"PHYSICAL_OR_AUTHORITY_CHECK",
                                dict(checks=checks,post_rays=post_rays,native_reach=native_reach,
                                     swept_gap_hex=clears))
        next_tick=self.tick+1
        reserves=list(l.reserves)
        locked=list(l.locked)
        stocks=list(l.stocks)
        retired=list(l.retired)
        spent=l.spent
        paid=list(l.paid)
        missed=list(l.missed)
        releases=list(l.released)
        accepted=list(l.accepted)
        upkeep_kinds=[None,None]
        grant_kinds=[None,None]
        maintenance=[]
        terminal=[]
        grant_events=[]
        release_events=[]
        # Due debit on this real validated cut, for active-at-start owners only.
        for i,enabled in enumerate(active):
            if not enabled:
                continue
            upkeep_kinds[i]="NOT_DUE"
            grant_kinds[i]="NO_OWN_COLLECT"
            if next_tick%CADENCE!=0:
                continue
            r0,s0=reserves[i],spent
            if r0>0:
                reserves[i]-=1
                spent+=1
                paid.append((OWNERS[i],next_tick))
                upkeep_kinds[i]="PAID_PULSE"
            else:
                retired[i]=next_tick
                missed.append((OWNERS[i],next_tick))
                terminal.append(i)
                upkeep_kinds[i]="MISSED_PULSE"
            maintenance.append(dict(owner=OWNERS[i],tick=next_tick,outcome=upkeep_kinds[i],
                                    reserve_before=r0,reserve_after=reserves[i],spent_before=s0,spent_after=spent,
                                    debit=1 if upkeep_kinds[i]=="PAID_PULSE" else 0,
                                    alive_before=True,alive_after=retired[i] is None))
        # Grant from EXISTING pre-cut available stock, after upkeep and actual
        # source revalidation, before the next delayed release stage.
        for i,p in enumerate(proposals):
            if p is None:
                continue
            j=MATERIALS.index(p.material)
            before_stock,before_reserve=stocks[j],reserves[i]
            debit=credit=0
            if retired[i] is not None:
                grant_kinds[i]="NO_GRANT_TERMINAL_UPKEEP"
            elif reserves[i]>=CAP:
                grant_kinds[i]="NO_GRANT_RESERVE_FULL"
            elif l.stocks[j]<1 or stocks[j]<1:
                grant_kinds[i]="NO_GRANT_NO_PRECUT_STOCK"
            else:
                assert all(p.source_id!=sid for sid,o,m,t in accepted)
                stocks[j]-=1
                reserves[i]+=1
                accepted.append((p.source_id,p.owner,p.material,next_tick))
                grant_kinds[i]="GRANTED"
                debit=credit=1
            grant_events.append(dict(owner=p.owner,material=p.material,source=p._asdict(),
                                     outcome=grant_kinds[i],precut_stock=l.stocks[j],
                                     stock_before=before_stock,stock_after=stocks[j],
                                     reserve_after_upkeep_before_grant=before_reserve,
                                     reserve_after=reserves[i],debit=debit,credit=credit))
        # Atomic control-role conversion; preserve actual native physical object.
        try:
            committed,role_patch=retire_roles(native,tuple(terminal))
            committed_roles=tuple(t is None for t in retired)
            admit(committed,committed_roles)
        except AssertionError:
            self.invalid_return(native,req,before,"INVALID_RETIREMENT_ROLE_PATCH")
        committed_hash=whash(committed)
        # Release only for ALREADY retired owners at the PRIOR committed cut,
        # and only an existing locked unit. Never release on death cut.
        for i in range(2):
            if l.retired[i] is not None and locked[i]>0:
                locked0,stock0=locked[i],stocks[i]
                locked[i]-=1
                stocks[i]+=1
                releases.append((OWNERS[i],next_tick))
                release_events.append(dict(material=OWNERS[i],tick=next_tick,
                                           prior_retired_tick=l.retired[i],amount=1,
                                           locked_before=locked0,locked_after=locked[i],
                                           stock_before=stock0,stock_after=stocks[i]))
        new_l=Ledger(next_tick,committed_hash,l.initial_locked,tuple(reserves),tuple(locked),tuple(stocks),
                     spent,tuple(retired),tuple(paid),tuple(missed),tuple(releases),tuple(accepted))
        try:
            old_snap,new_snap=snapshot(l),snapshot(new_l)
        except AssertionError:
            self.invalid_return(native,req,before,"ACCOUNTING_INVARIANT")
        assert self.l is l and old_snap["total"]==new_snap["total"]
        # The role patch preserved all native physical geometry/p/v exactly.
        # The ACTUAL native rays therefore rejoin the new role ledger, yielding
        # the freshly eligible retired material without another solver or ray oracle.
        assert raw(native)==raw(committed)
        committed_reach=reach(committed,post_rays,committed_roles)
        fresh=tuple(packet(committed,new_l,post_rays,committed_reach,i,selected[i],
                           upkeep_kinds[i],grant_kinds[i]) if active[i] else None for i in range(2))
        ret=dict(kind="return",case=self.case,tick=next_tick,phase="PREFIX" if prefix else "RECOVERY",
                 source_sha256=before,request_sha256=req,native_return_sha256=native_hash,
                 committed_world_sha256=committed_hash,raw=raw(native),
                 role_patch=role_patch,role_patch_sha256=h(role_patch),own_receipts=[receipt_data(p) for p in fresh],
                 active_at_start=active,terminal_owners=[OWNERS[i] for i in terminal],
                 swept_gap_hex=clears,geometry_gaps=geometry_gaps(native),evaluator_rays=post_rays,
                 native_reach=native_reach,committed_reach=committed_reach,
                 old_ledger_sha256=ledger_hash(l),ledger=new_snap,ledger_sha256=ledger_hash(new_l),
                 maintenance_events=maintenance,grant_events=grant_events,release_events=release_events,
                 checks=checks,travel_delta_q_hex=hexv(travel))
        assert len(canon(ret))+1<=RETURN_BOUND
        # New native/role/accounting/receipt cut becomes visible together.
        self.w,self.l,self.tick=committed,new_l,next_tick
        self.own,self.rays,self.local=fresh,post_rays,committed_reach
        self.travel=[self.travel[i]+travel[i] for i in range(2)]
        self.receipts+=sum(p is not None for p in fresh)
        self.terminal_receipts+=len(terminal)
        for i in terminal:
            self.retained_terminal_raw[i]=raw(committed)[i]
        self.maintenance_events.extend(maintenance)
        self.release_events.extend(release_events)
        self.grant_events.extend(grant_events)
        if prefix:
            self.prefix.append(self.prefix_record())
        emit(ret,RETURN_BOUND)

    def gate(self):
        active=self.verify_current()
        expected_stock=1 if self.case=="POSITIVE" else 0
        expected_a=(16*Q,0.,1.,0.,0.,0.)
        expected_b=(16*Q,-20*Q,1.,0.,0.,0.)
        a,b=self.own
        valid=(self.tick==self.serial==9 and len(self.prefix)==10 and active==(False,True)
               and self.l.retired==(8,None) and self.l.reserves==(0,0) and self.l.spent==3
               and self.l.stocks==(expected_stock,0,0)
               and self.l.locked==(self.l.initial_locked[0]-expected_stock,1)
               and self.l.released==((("A",9),) if expected_stock else ())
               and not self.l.accepted and not self.grant_events
               and unpack(raw(self.w)[0])==expected_a and unpack(raw(self.w)[1])==expected_b
               and raw(self.w)[2]==self.initial_d and a is None and self.rays[0] is None
               and b is not None and b.alive and b.reserve==0 and b.local_material=="A"
               and b.local_stock==expected_stock and b.local_status==("AVAILABLE" if expected_stock else "EMPTY")
               and self.travel==[16.,0.]
               and self.prefix[8][5]==(8,None) and self.prefix[8][7]==(0,0,0)
               and self.l.paid==(("A",4),("B",4),("B",8)) and self.l.missed==(("A",8),))
        return dict(case=self.case,tick=self.tick,valid=valid,world_sha256=whash(self.w),
                    ledger=snapshot(self.l),ledger_sha256=ledger_hash(self.l),own=[own_data(p) for p in self.own],
                    raw=raw(self.w),evaluator_rays=self.rays,physical_reach=self.local)

    def close_row(self):
        # Body/receipt audit only, never call terminal policies.
        status="B_ALIVE_AT_HORIZON" if alive(self.l,1) else "B_TERMINAL_MISSED_UPKEEP"
        return dict(kind="case_end",case=self.case,status=status,tick=self.tick,actual_steps=self.serial,
                    world_sha256=whash(self.w),ledger=snapshot(self.l),ledger_sha256=ledger_hash(self.l),
                    own=[own_data(p) for p in self.own],raw=raw(self.w),physical_reach=self.local,
                    evaluator_rays=self.rays,owner_callbacks=self.callbacks,fresh_receipts=self.receipts,
                    terminal_receipts=self.terminal_receipts,actual_rays=self.ray_count,
                    own_travel_q_hex=hexv(self.travel),maintenance_events=self.maintenance_events,
                    release_events=self.release_events,grant_events=self.grant_events,
                    terminal_no_future_callback=True)


def normalized_b_at9(p):
    assert p.owner=="B" and p.local_material=="A"
    d=own_data(p)
    d["local_stock"]=None
    d["local_status"]="LOCAL_ELIGIBLE"
    return d


def run():
    emit_bounded(dict(kind="law",q_hex=Q.hex(),dt_hex=DT.hex(),half_hex=hexv(HALF),ray_range_q=64,
                      offset_q=OFFSETS,owners=OWNERS,forward=FORWARD,boundary_eps_hex=EPS.hex(),
                      owner_pv_binding={"A":0,"B":1},raw_order=IDS,
                      precommit_own_source="FULL_PACKET_FROM_PREVIOUS_SAME_CASE_MOUNT_OR_RETURN",
                      return_receipt_pv="REJOIN_EXACT_RAW_ROW_BY_OWNER_PV_BINDING",
                      geometry_pair_order=[(IDS[i],IDS[j]) for i,j in PAIR_ORDER],
                      swept_gap_order=[[name for j,name in enumerate(IDS) if j!=i] for i in range(2)],
                      native_contact="RECONSTRUCTED_AABB_NOT_IMPULSE_RECEIPT",
                      initial_reserves=INITIAL_RESERVES,body_cap=CAP,upkeep_period=CADENCE,upkeep_unit=1,
                      upkeep_order="ACTUAL_COMMITTED_TICK_BEFORE_GRANT_BEFORE_PRIOR_RETIRED_RELEASE",
                      retirement_edit="TERMINAL_ONLY_AGENT_MOTION_MOTION_START",
                      release_rule="ONE_EXISTING_LOCKED_UNIT_PER_LATER_ACTUAL_CUT",
                      maximum_native_steps=24))
    trials=[Trial(name,locked) for name,locked in CASES]
    assert len({id(t.w) for t in trials})==len({id(t.physics) for t in trials})==2
    # Both true t9 prefixes, including t8 retirement and t9 actual prior-death
    # release, before any further owner proposals in either case.
    for t in trials:
        while t.tick<9:
            t.step(prefix=True)
    gates=[t.gate() for t in trials]
    p,a=trials
    exact_through8=all(x[:4]==y[:4] for x,y in zip(p.prefix[:9],a.prefix[:9],strict=True))
    exact_native9=p.prefix[9][0]==a.prefix[9][0] and p.prefix[9][2:4]==a.prefix[9][2:4]
    amount_only=(p.own[0] is a.own[0] is None and normalized_b_at9(p.own[1])==normalized_b_at9(a.own[1]))
    gate_ok=all(g["valid"] for g in gates) and exact_through8 and exact_native9 and amount_only
    for g in gates:
        emit_bounded(dict(kind="prefix_case_gate",**g),case=g["case"],tick=g["tick"])
    emit_bounded(dict(kind="prefix_gate",both_actual_prefixes_before_post9_proposals=True,
                      actual_steps=sum(t.serial for t in trials),
                      gates=[dict(case=g["case"],valid=g["valid"],world_sha256=g["world_sha256"],
                                  ledger_sha256=g["ledger_sha256"]) for g in gates],
                      actual_native_and_own_exact_through8=exact_through8,
                      actual_native_and_rays_exact_at9=exact_native9,
                      only_legit_B_local_A_amount_status_difference_at9=amount_only,valid=gate_ok))
    if not gate_ok:
        stop("INVALID_PREFIX_GATE",actual_steps=sum(t.serial for t in trials))
    for t in trials:
        while t.tick<HORIZON and any(alive(t.l,i) for i in range(2)):
            t.step(prefix=False)
        emit_bounded(t.close_row(),case=t.case,tick=t.tick)
    counts=[t.serial for t in trials]
    ends=[(t.l.reserves,t.l.locked,t.l.stocks,t.l.spent,t.l.retired) for t in trials]
    paid=sum(len(t.l.paid) for t in trials)
    missed=sum(len(t.l.missed) for t in trials)
    released=sum(len(t.l.released) for t in trials)
    grants=sum(len(t.l.accepted) for t in trials)
    pattern=(counts==[12,12] and ends==[((0,1),(0,1),(0,0,0),4,(8,None)),
                                       ((0,0),(0,1),(0,0,0),3,(8,12))]
             and paid==7 and missed==3 and released==2 and grants==2
             and p.l.released==(("A",9),("A",10)) and not a.l.released
             and tuple((o,m,t) for sid,o,m,t in p.l.accepted)==(("B","A",10),("B","A",11))
             and not a.l.accepted and sum(t.callbacks for t in trials)==40
             and sum(t.receipts for t in trials)==40 and sum(t.terminal_receipts for t in trials)==3
             and all(t.travel==[16.,0.] for t in trials)
             and all(raw(t.w)[0]==t.retained_terminal_raw[0] for t in trials))
    emit_bounded(dict(kind="summary",result="E63_RETIRED_MATERIAL_RETURN_COMPLETE_PENDING_EXTERNAL_AUDIT",
                      actual_resets=2,actual_steps=sum(counts),prefix_steps=sum(len(t.prefix)-1 for t in trials),
                      live_owner_precommits=sum(t.callbacks for t in trials),
                      fresh_owner_receipts=sum(t.receipts for t in trials),
                      terminal_receipts=sum(t.terminal_receipts for t in trials),actual_rays=sum(t.ray_count for t in trials),
                      actual_grants=grants,actual_releases=released,paid_pulses=paid,missed_pulses=missed,
                      all_prefix_gates=True,preregistered_pattern=pattern,positive=bool(pattern),
                      case_steps=counts,case_ends=ends,positive_alive_at_horizon_only=alive(p.l,1) and p.tick==HORIZON,
                      adverse_B_locked_future_release="UNKNOWN_OUTSIDE_SCOPE",indefinite_survival=False,
                      same_information_baseline="IDENTICAL_CURRENT_BODY_LOCAL_RULE",algorithm_adoption=False,
                      learning=False,formal_authority=False,global_impossibility=False,unchosen_native="NOT_RUN"))
