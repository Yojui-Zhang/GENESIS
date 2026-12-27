"""E61 research-only same-cut two-owner material contention and local fallback."""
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
FORWARD=("X+","X-")
CHANNELS=("FORWARD","FLANK")
RAY_RANGE=64*Q
EPS=1e-5
OFFSETS=(-8,0,8)
DIRS={"X+":(1.,0.,0.),"X-":(-1.,0.,0.),"Y+":(0.,1.,0.)}
COMMANDS={"H":ZERO,"X+":(2.,0.,0.),"X-":(-2.,0.,0.),"COLLECT_ONE":ZERO}
HORIZON=10
CASES=(("FALLBACK",(1,1)),("ENOUGH",(2,1)),("EXHAUSTED",(1,0)))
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
    acquire_goal:int
    inventory:int
    channels:tuple
    previous:str
    outcome:str


class Ledger(NamedTuple):
    tick:int
    world_sha256:str
    initial:tuple
    remaining:tuple
    inventories:tuple
    adjudicated:tuple  # (source_id, owner, actual material, outcome)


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
    d=p._asdict()
    d["channels"]=tuple(c._asdict() for c in p.channels)
    return d


def receipt_data(p):
    d=own_data(p)
    del d["pv"]
    return d


def snapshot(l):
    assert type(l) is Ledger and l.initial in ((1,1),(2,1),(1,0))
    assert len(l.remaining)==len(l.inventories)==2
    assert all(type(x) is int and x>=0 for x in (*l.remaining,*l.inventories))
    assert sum(l.remaining)+sum(l.inventories)==sum(l.initial)
    assert all(len(sid)==64 and owner in OWNERS and material in MATERIALS and outcome in ("GRANTED","CONTENDED")
               for sid,owner,material,outcome in l.adjudicated)
    assert len({sid for sid,owner,material,outcome in l.adjudicated})==len(l.adjudicated)
    debits=tuple(sum(material==m and outcome=="GRANTED" for sid,owner,material,outcome in l.adjudicated)
                 for m in MATERIALS)
    credits=tuple(sum(owner==o and outcome=="GRANTED" for sid,owner,material,outcome in l.adjudicated)
                  for o in OWNERS)
    assert tuple(l.remaining[i]+debits[i] for i in range(2))==l.initial
    assert l.inventories==credits and all(i<=1 for i in l.inventories)
    assert sum(debits)==sum(credits)
    assert 0<=l.tick<=HORIZON and len(l.world_sha256)==64
    return dict(materials=MATERIALS,owners=OWNERS,tick=l.tick,world_sha256=l.world_sha256,
                initial=l.initial,total=sum(l.initial),remaining=l.remaining,inventories=l.inventories,
                granted_debits=debits,granted_credits=credits,adjudicated=l.adjudicated,
                granted_count=sum(debits),contended_count=sum(outcome=="CONTENDED"
                 for sid,owner,material,outcome in l.adjudicated))


def ledger_hash(l):
    return h(snapshot(l))


def make_world():
    coords=((-36,0),(0,0),(36,0),(20,20))
    return World(definitions={"box":Definition(parts=[Part(id="body",primitive="box",half=HALF)])},
        objects=[Object(id=name,kind="box",position=(x*Q,y*Q,1.),velocity=ZERO,
                        mass=1,restitution=0,dynamic=True,drive_acceleration=64,
                        agent=AgentState(mode="idle") if i in OWNER_INDICES else None)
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
        if i in OWNER_INDICES:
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
    """Actual two owners x two channels x three width rays; identities evaluator only."""
    before=whash(w)
    geo=ReferenceGeometry()
    surfaces=[]
    for o in w.objects:
        s,=geo.surfaces(o,w.definitions[o.kind])
        assert s.primitive=="box" and s.visible and s.collision
        assert np.isfinite(s.center).all() and np.isfinite(s.half).all() and (s.half>0).all()
        surfaces.append((o.id,s))
    all_rays=[]
    for i,idx in enumerate(OWNER_INDICES):
        origin=np.asarray(w.objects[idx].position,dtype=float)
        owner=[]
        for label,direction in zip(CHANNELS,(FORWARD[i],"Y+"),strict=True):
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
    return tuple(all_rays)


def reach(w,rays):
    """Each owner's actual legitimate center-only token; no edge/peer authority."""
    all_reach=[]
    for i,idx in enumerate(OWNER_INDICES):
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
    return tuple(all_reach)


def packet(w,l,rays,local,i,previous,outcome):
    assert l.world_sha256==whash(w)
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
    return Own(OWNERS[i],l.tick,raw(w)[OWNER_INDICES[i]],FORWARD[i],1,l.inventories[i],
               tuple(channels),previous,outcome)


def width_clear(channel):
    assert tuple(x[0] for x in channel.rays)==OFFSETS
    return all(reading=="NO_RETURN" or 12*Q<float.fromhex(reading)<=RAY_RANGE
               for offset,reading in channel.rays)


def select(p):
    """Immutable own current receipt only; no peer request, inventory, choice, or ledger."""
    assert type(p) is Own and p.acquire_goal==1 and p.inventory in (0,1)
    assert tuple(c.label for c in p.channels)==CHANNELS and p.forward in ("X+","X-")
    assert tuple(c.direction for c in p.channels)==(p.forward,"Y+")
    x,y,z,vx,vy,vz=unpack(p.pv)
    assert z==1 and vy==vz==0 and vx in (0.,COMMANDS[p.forward][0])
    for c in p.channels:
        assert (c.local_status=="UNAVAILABLE" and c.local_stock is None and c.local_material is None or
                c.local_status=="EMPTY" and c.local_stock==0 and type(c.local_material) is str or
                c.local_status=="AVAILABLE" and type(c.local_stock) is int and c.local_stock>0
                and type(c.local_material) is str)
    if p.inventory>=p.acquire_goal:
        return Choice("H",None,"OWN_GOAL_SATISFIED")
    forward=p.channels[0]
    if p.previous in ("INIT",p.forward):
        if width_clear(forward):
            return Choice(p.forward,None,"OWN_FORWARD_WIDTH_CLEAR")
        if vx!=0:
            return Choice("H",None,"BRAKE_AT_ACTUAL_WIDTH_LIMIT")
    assert vx==0
    for c in p.channels:
        if c.local_status=="AVAILABLE":
            return Choice("COLLECT_ONE",c.label,"OWN_CURRENT_FORWARD_FIRST_ELSE_FLANK")
    return Choice(None,None,"LOCAL_EXHAUSTED" if any(c.local_status=="EMPTY" for c in p.channels)
                  else "LOCAL_UNAVAILABLE")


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
    if any(sid==old for old,owner,material,result in l.adjudicated):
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
    assert p.inventory==l.inventories[i]
    return "ACCEPT"


def tracks(w):
    data=value(w)["objects"]
    return tuple((IDS[i],data[i]["motion_start"],data[i]["motion"]) for i in OWNER_INDICES)


def equal_except_pv(before,after):
    a,b=value(before),value(after)
    for x,y in zip(a["objects"],b["objects"],strict=True):
        x["position"],x["velocity"]=y["position"],y["velocity"]
    return a==b


class Trial:
    """Evaluator owns actual world and immutable custody; selectors get separate own packets."""
    def __init__(self,name,stocks):
        self.case=name
        self.physics=ReferencePhysics()
        self.w=make_world()
        self.tick=0
        self.serial=0
        self.status=None
        self.end_choices=None
        self.travel=[0.,0.]
        self.ray_count=0
        self.initial_materials=tuple(raw(self.w)[i] for i in MATERIAL_INDICES)
        self.events=[]
        self.diagnostics=[]
        admit(self.w)
        self.l=Ledger(0,whash(self.w),stocks,stocks,(0,0),())
        snapshot(self.l)
        self.rays=actual_rays(self.w)
        self.ray_count+=12
        self.local=reach(self.w,self.rays)
        self.own=tuple(packet(self.w,self.l,self.rays,self.local,i,"INIT","NONE") for i in range(2))
        self.prefix=[self.prefix_record()]
        emit_bounded(dict(kind="mount",case=self.case,tick=0,world=value(self.w),raw=raw(self.w),
                          world_sha256=whash(self.w),ledger=snapshot(self.l),ledger_sha256=ledger_hash(self.l),
                          own=[own_data(p) for p in self.own],evaluator_rays=self.rays,
                          physical_reach=self.local,geometry_gaps=geometry_gaps(self.w)),case=self.case,tick=0)

    def prefix_record(self):
        return (raw(self.w),tuple(canon(own_data(p)) for p in self.own),canon(self.rays),
                whash(self.w),self.l.remaining,self.l.inventories)

    def verify_current(self):
        assert self.tick==self.serial==self.l.tick and all(p.tick==self.tick for p in self.own)
        assert self.l.world_sha256==whash(self.w)
        snapshot(self.l)
        assert self.local==reach(self.w,self.rays)
        assert self.own==tuple(packet(self.w,self.l,self.rays,self.local,i,p.previous,p.outcome)
                               for i,p in enumerate(self.own))

    def diagnostic(self,proposal):
        self.verify_current()
        i=OWNERS.index(proposal.owner)
        before=(self.serial,self.tick,whash(self.w),ledger_hash(self.l),
                tuple(h(own_data(p)) for p in self.own),self.l.remaining,self.l.inventories,
                h(self.l.adjudicated))
        reason=check_collect(proposal,self.l,self.own[i],self.local)
        after=(self.serial,self.tick,whash(self.w),ledger_hash(self.l),
               tuple(h(own_data(p)) for p in self.own),self.l.remaining,self.l.inventories,
               h(self.l.adjudicated))
        prior=tuple(record for record in self.l.adjudicated if record[0]==proposal.source_id)
        row=dict(kind="diagnostic",case=self.case,policy=False,proposal=proposal._asdict(),
                 prior_adjudication=prior,current_own_outcome=self.own[i].outcome,
                 rejection=reason,before=before,after=after,unchanged=before==after,no_native_step=True)
        emit_bounded(row,case=self.case,tick=self.tick,phase="DENIED_REPLAY")
        expected=((proposal.source_id,proposal.owner,proposal.material,"CONTENDED"),)
        if (reason not in ("STALE_SOURCE","ALREADY_RESOLVED") or before!=after or prior!=expected
                or self.own[i].outcome!="CONTENDED"):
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
        own=self.own
        # Both independent choices from their own separate immutable packets.
        choices=(select(own[0]),select(own[1]))
        selected=tuple(c.action for c in choices)
        assert self.l is l and self.own is own and whash(w)==before
        if prefix:
            if any(cmd not in (FORWARD[i],"H") for i,cmd in enumerate(selected)):
                stop("INVALID_PREFIX_POLICY",case=self.case,tick=self.tick,choices=choices)
        else:
            if not any(cmd=="COLLECT_ONE" for cmd in selected):
                return False
            if any(cmd not in ("H","COLLECT_ONE") for cmd in selected):
                stop("INVALID_SUFFIX_POLICY",case=self.case,tick=self.tick,choices=choices)
        proposals=tuple(source(l,own[i],c.channel) if c.action=="COLLECT_ONE" else None
                        for i,c in enumerate(choices))
        # Independent validation against SAME immutable PRE-cut, no allocation.
        validations=tuple(check_collect(p,l,own[i],self.local) if p is not None else "NO_OWN_CLAIM"
                          for i,p in enumerate(proposals))
        if any(p is not None and validations[i]!="ACCEPT" for i,p in enumerate(proposals)):
            stop("INVALID_PRECOMMIT_SOURCE",case=self.case,tick=self.tick,validations=validations)
        assert self.l is l and snapshot(l)["adjudicated"]==l.adjudicated
        request=w.model_copy(deep=True)
        for idx,cmd in zip(OWNER_INDICES,selected,strict=True):
            request.objects[idx].motion=[Keyframe(time=0,velocity=COMMANDS[cmd])]
            request.objects[idx].motion_start=self.tick*DT
        a,b=value(w),value(request)
        for idx in OWNER_INDICES:
            a["objects"][idx]["motion"]=b["objects"][idx]["motion"]
            a["objects"][idx]["motion_start"]=b["objects"][idx]["motion_start"]
        assert a==b and raw(w)==raw(request)
        req=whash(request)
        pre=dict(kind="precommit",case=self.case,tick=self.tick+1,phase="PREFIX" if prefix else "COLLECT",
                 source_sha256=before,request_sha256=req,ledger_sha256=ledger_hash(l),
                 old_ledger=snapshot(l),own_sha256=[h(own_data(p)) for p in own],
                 choices=[c._asdict() for c in choices],collect=[None if p is None else p._asdict() for p in proposals],
                 prevalidations=validations,accepted_tracks=tracks(request),
                 pre_reach=self.local,time_hex=float(self.tick*DT).hex())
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
        actual_travel=[]
        clears=[]
        unimpeded=[]
        for i,idx in enumerate(OWNER_INDICES):
            old,new=w.objects[idx],result.objects[idx]
            v=COMMANDS[selected[i]]
            expected=tuple(old.position[j]+v[j]*DT for j in range(3))
            unimpeded.append(new.position==expected and new.velocity==v)
            actual_travel.append(sum(abs(new.position[j]-old.position[j]) for j in (0,1))/Q)
            clears.append(tuple(float(swept_gap(old,new,w.objects[k],result.objects[k])).hex()
                                for k in range(len(IDS)) if k!=idx))
        checks=dict(native_source=result is not w and result is not request and whash(w)==before
                    and whash(request)==req and equal_except_pv(request,result),
                    owners_unimpeded=all(unimpeded),
                    owners_swept_clear=all(float.fromhex(v)>0 for band in clears for v in band),
                    owner_travel=all(actual_travel[i]==(4 if selected[i]==FORWARD[i] else 0) for i in range(2)),
                    material_unchanged=tuple(raw(result)[idx] for idx in MATERIAL_INDICES)==self.initial_materials,
                    old_ledger_unchanged=self.l is l)
        try:
            post_rays=actual_rays(result)
            post_local=reach(result,post_rays)
        except AssertionError:
            self.invalid_return(result,req,before,"INVALID_ACTUAL_RAY_ORIGIN_OR_RETURN",
                                dict(checks=checks,swept_gap_hex=clears))
        self.ray_count+=12
        revalidated=[]
        for i,p in enumerate(proposals):
            if p is None:
                revalidated.append(True)
                continue
            j=CHANNELS.index(p.channel)
            pre_gate=self.local[i][j]
            post_gate=post_local[i][j]
            old,new=w.objects[OWNER_INDICES[i]],result.objects[OWNER_INDICES[i]]
            # Each selected claim revalidates actual same source independently.
            # No staged stock read or debit until ALL revalidation has finished.
            revalidated.append(check_collect(p,l,own[i],self.local)=="ACCEPT"
                               and pre_gate["eligible"] and post_gate["eligible"]
                               and pre_gate["authorized_material"]==post_gate["authorized_material"]==p.material
                               and old.position==new.position and old.velocity==new.velocity==ZERO)
        checks["all_independent_collect_revalidation"]=all(revalidated)
        if not all(checks.values()):
            self.invalid_return(result,req,before,"PHYSICAL_OR_AUTHORITY_CHECK",
                                dict(checks=checks,post_rays=post_rays,post_reach=post_local,swept_gap_hex=clears))
        remaining=list(l.remaining)
        inventories=list(l.inventories)
        adjudicated=list(l.adjudicated)
        events=[]
        outcomes=["NO_OWN_COLLECT","NO_OWN_COLLECT"]
        # Deterministic documented A then B staging after single real H solve.
        # Both prevalidated from positive SAME OLD stock; no intermediate packet.
        for i,p in enumerate(proposals):
            if p is None:
                continue
            assert validations[i]=="ACCEPT" and revalidated[i]
            j=MATERIALS.index(p.material)
            assert l.remaining[j]>0 and l.inventories[i]<1
            assert all(p.source_id!=r[0] for r in adjudicated)
            old_stock,old_inv=remaining[j],inventories[i]
            if old_stock>0:
                remaining[j]-=1
                inventories[i]+=1
                outcome="GRANTED"
                debit=credit=1
            else:
                outcome="CONTENDED"
                debit=credit=0
                # Old stock positive, but an earlier staged GRANTED exhausted it.
                assert any(e["material"]==p.material and e["outcome"]=="GRANTED" for e in events)
            adjudicated.append((p.source_id,p.owner,p.material,outcome))
            outcomes[i]=outcome
            events.append(dict(owner=p.owner,material=p.material,channel=p.channel,source=p._asdict(),
                               outcome=outcome,pre_cut_stock=l.remaining[j],stage_stock_before=old_stock,
                               stage_stock_after=remaining[j],own_inventory_before=old_inv,
                               own_inventory_after=inventories[i],debit=debit,credit=credit))
        new_l=Ledger(self.tick+1,after,l.initial,tuple(remaining),tuple(inventories),tuple(adjudicated))
        old_snap,new_snap=snapshot(l),snapshot(new_l)
        assert self.l is l and old_snap["total"]==new_snap["total"]
        fresh=tuple(packet(result,new_l,post_rays,post_local,i,selected[i],outcomes[i]) for i in range(2))
        ret=dict(kind="return",case=self.case,tick=self.tick+1,phase="PREFIX" if prefix else "COLLECT",
                 source_sha256=before,request_sha256=req,returned_sha256=after,raw=raw(result),
                 own_receipts=[receipt_data(p) for p in fresh],material_unchanged=checks["material_unchanged"],
                 swept_gap_hex=clears,geometry_gaps=geometry_gaps(result),evaluator_rays=post_rays,
                 post_reach=post_local,old_ledger_sha256=ledger_hash(l),ledger=new_snap,
                 ledger_sha256=ledger_hash(new_l),adjudications=events,checks=checks,
                 travel_delta_q_hex=hexv(actual_travel))
        assert len(canon(ret))+1<=RETURN_BOUND
        # One coherent replacement, no partial ledger or prior stage exposed.
        self.w,self.l,self.tick=result,new_l,self.tick+1
        self.own,self.rays,self.local=fresh,post_rays,post_local
        self.travel=[self.travel[i]+actual_travel[i] for i in range(2)]
        self.events.extend(events)
        if prefix:
            self.prefix.append(self.prefix_record())
        emit(ret,RETURN_BOUND)
        for i,p in enumerate(proposals):
            if p is not None and outcomes[i]=="CONTENDED":
                assert p.owner=="B" and not self.diagnostics
                self.diagnostic(p)
        return True

    def gate(self):
        self.verify_current()
        expected_pv=((-20*Q,0.,1.,0.,0.,0.),(20*Q,0.,1.,0.,0.,0.))
        a,b=self.own
        c0,c1=self.l.initial
        before_hidden=all(all(c["local_status"]=="UNAVAILABLE" and c["local_stock"] is None
                              and c["local_material"] is None for c in json.loads(p)["channels"])
                          for r in self.prefix[:-1] for p in r[1])
        valid=(self.tick==self.serial==5 and len(self.prefix)==6
               and tuple(unpack(p.pv) for p in self.own)==expected_pv
               and all(p.previous=="H" and p.inventory==0 for p in self.own)
               and self.l.remaining==self.l.initial and self.l.inventories==(0,0) and not self.l.adjudicated
               and tuple(raw(self.w)[idx] for idx in MATERIAL_INDICES)==self.initial_materials
               and all(r[4]==self.l.initial and r[5]==(0,0) for r in self.prefix)
               and before_hidden
               and a.channels[0].local_material==b.channels[0].local_material=="C"
               and a.channels[0].local_stock==b.channels[0].local_stock==c0
               and a.channels[0].local_status==b.channels[0].local_status=="AVAILABLE"
               and a.channels[1].local_status=="UNAVAILABLE"
               and b.channels[1].local_material=="D" and b.channels[1].local_stock==c1
               and b.channels[1].local_status==("AVAILABLE" if c1 else "EMPTY"))
        return dict(case=self.case,tick=self.tick,valid=valid,world_sha256=whash(self.w),
                    ledger=snapshot(self.l),ledger_sha256=ledger_hash(self.l),
                    own=[own_data(p) for p in self.own],materials=self.initial_materials,
                    evaluator_rays=self.rays,physical_reach=self.local,before_rest_stock_hidden=before_hidden)

    def close_row(self):
        return dict(kind="case_end",case=self.case,status=self.status,tick=self.tick,actual_steps=self.serial,
                    world_sha256=whash(self.w),ledger=snapshot(self.l),ledger_sha256=ledger_hash(self.l),
                    own=[own_data(p) for p in self.own],
                    materials=tuple(raw(self.w)[idx] for idx in MATERIAL_INDICES),
                    physical_reach=self.local,evaluator_rays=self.rays,diagnostics=self.diagnostics,
                    own_end_choices=self.end_choices,
                    adjudicated_count=len(self.events),actual_rays=self.ray_count,
                    own_travel_q_hex=hexv(self.travel))


def normalized_visible(p):
    """Evaluator gate: remove ONLY current legitimate local stock/status variation."""
    d=own_data(p)
    rows=[]
    for c in d["channels"]:
        row=dict(c)
        if row["local_material"] is not None:
            row["local_status"]="LOCAL_ELIGIBLE"
            row["local_stock"]=None
        rows.append(row)
    d["channels"]=tuple(rows)
    return d


def run():
    emit_bounded(dict(kind="law",q_hex=Q.hex(),dt_hex=DT.hex(),half_hex=hexv(HALF),ray_range_q=64,
                      ray_offsets_q=OFFSETS,channel_order=CHANNELS,owner_forward=FORWARD,flank="Y+",
                      boundary_eps_hex=EPS.hex(),owner_pv_binding=dict(zip(OWNERS,OWNER_INDICES,strict=True)),
                      raw_order=IDS,precommit_own_source="FULL_PACKET_FROM_PREVIOUS_SAME_CASE_MOUNT_OR_RETURN",
                      return_receipt_pv="REJOIN_EXACT_RAW_ROW_BY_OWNER_PV_BINDING",
                      geometry_pair_order=[(IDS[i],IDS[j]) for i,j in PAIR_ORDER],
                      swept_gap_order=[[name for j,name in enumerate(IDS) if j!=idx] for idx in OWNER_INDICES],
                      native_contact="RECONSTRUCTED_AABB_NOT_IMPULSE_RECEIPT",
                      material_order=MATERIALS,deterministic_stage_order=OWNERS,
                      owner_goal_tokens=1,maximum_native_steps=30))
    trials=[Trial(name,stocks) for name,stocks in CASES]
    assert len({id(t.w) for t in trials})==len({id(t.physics) for t in trials})==3
    # All three actual complete approach/brake prefixes before any COLLECT proposal.
    for t in trials:
        while t.tick<HORIZON:
            if all(p.previous=="H" for p in t.own):
                break
            assert t.step(prefix=True)
    gates=[t.gate() for t in trials]
    ref=trials[0]
    prefix_lengths_ok=all(len(t.prefix)==6 for t in trials)
    exact_before_rest=prefix_lengths_ok and all(all(a[:4]==b[:4]
                          for a,b in zip(t.prefix[:5],ref.prefix[:5],strict=True)) for t in trials)
    exact_gate_native=prefix_lengths_ok and all(t.prefix[5][0]==ref.prefix[5][0]
                          and t.prefix[5][2:4]==ref.prefix[5][2:4] for t in trials)
    stock_only=all(tuple(normalized_visible(p) for p in t.own)==tuple(normalized_visible(p) for p in ref.own)
                   for t in trials)
    gate_ok=all(g["valid"] for g in gates) and exact_before_rest and exact_gate_native and stock_only
    for g in gates:
        emit_bounded(dict(kind="prefix_case_gate",**g),case=g["case"],tick=g["tick"])
    emit_bounded(dict(kind="prefix_gate",all_three_approaches_before_collect_proposals=True,
                      actual_steps=sum(t.serial for t in trials),
                      gates=[dict(case=g["case"],valid=g["valid"],world_sha256=g["world_sha256"],
                                  ledger_sha256=g["ledger_sha256"]) for g in gates],
                      exact_native_and_unobservable_own_through4=exact_before_rest,
                      exact_native_and_rays_at5=exact_gate_native,only_legitimate_visible_stock_diff=stock_only,
                      valid=gate_ok))
    if not gate_ok:
        stop("INVALID_PREFIX_GATE",actual_steps=sum(t.serial for t in trials))
    for t in trials:
        while t.tick<HORIZON:
            choices=tuple(select(p) for p in t.own)
            if not any(c.action=="COLLECT_ONE" for c in choices):
                t.end_choices=[c._asdict() for c in choices]
                t.status="BOTH_SATISFIED" if all(p.inventory==p.acquire_goal for p in t.own) else "LOCAL_EXHAUSTED"
                break
            assert t.step(prefix=False)
        if t.status is None:
            t.status="HORIZON_EXHAUSTION"
        emit_bounded(t.close_row(),case=t.case,tick=t.tick)
    counts=[t.serial for t in trials]
    ends=[(t.l.remaining,t.l.inventories,t.status) for t in trials]
    adjudications=sum(len(t.events) for t in trials)
    grants=sum(e["outcome"]=="GRANTED" for t in trials for e in t.events)
    contested=sum(e["outcome"]=="CONTENDED" for t in trials for e in t.events)
    per_cell=tuple(sum(e["outcome"]=="GRANTED" and e["material"]==m for t in trials for e in t.events)
                   for m in MATERIALS)
    diagnostics=[tuple(t.diagnostics) for t in trials]
    patterns=[[ (e["owner"],e["channel"],e["material"],e["outcome"]) for e in t.events] for t in trials]
    expected_patterns=[
        [("A","FORWARD","C","GRANTED"),("B","FORWARD","C","CONTENDED"),("B","FLANK","D","GRANTED")],
        [("A","FORWARD","C","GRANTED"),("B","FORWARD","C","GRANTED")],
        [("A","FORWARD","C","GRANTED"),("B","FORWARD","C","CONTENDED")],
    ]
    material_stable=all(tuple(raw(t.w)[idx] for idx in MATERIAL_INDICES)==t.initial_materials for t in trials)
    pattern=(counts==[7,6,6] and ends==[((0,0),(1,1),"BOTH_SATISFIED"),
                                      ((0,1),(1,1),"BOTH_SATISFIED"),
                                      ((0,0),(1,0),"LOCAL_EXHAUSTED")]
             and adjudications==7 and grants==5 and contested==2 and per_cell==(4,1)
             and diagnostics==[("STALE_SOURCE",),(),("STALE_SOURCE",)]
             and patterns==expected_patterns and material_stable
             and all(t.travel==[16.,16.] for t in trials))
    emit_bounded(dict(kind="summary",result="E61_CONTENDED_MATERIAL_FALLBACK_COMPLETE_PENDING_EXTERNAL_AUDIT",
                      actual_resets=3,actual_steps=sum(counts),prefix_steps=sum(len(t.prefix)-1 for t in trials),
                      owner_precommits=2*sum(counts),fresh_owner_receipts=2*sum(counts),
                      actual_rays=sum(t.ray_count for t in trials),adjudicated=adjudications,
                      grants=grants,contended=contested,per_cell_grants=per_cell,
                      denied_replay_diagnostics=sum(map(len,diagnostics)),all_prefix_gates=True,
                      materials_stable=material_stable,preregistered_pattern=pattern,positive=bool(pattern),
                      case_steps=counts,case_ends=ends,case_adjudications=patterns,case_diagnostics=diagnostics,
                      same_information_baseline="IDENTICAL_DIRECT_LOCAL_FORWARD_FIRST_RULE",
                      B_first_D_comparator="PAPER_ONLY_NOT_RUN",algorithm_adoption=False,
                      learning=False,fairness_superiority=False,global_impossibility=False,
                      formal_authority=False,unchosen_native="NOT_RUN"))
