"""E68 research-only all due before shared stock allocation."""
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
HORIZON=5
CAP=2
CASES=(("BOTH_PAID",(1,1)),("FIRST_TERMINAL",(0,1)))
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
    initial:tuple  # actual initial body reserves
    remaining:tuple
    inventories:tuple  # body reserves
    spent:int
    retired:tuple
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
    d["channels"]=tuple(c._asdict() for c in p.channels)
    return d


def receipt_data(p):
    if p is None:return None
    d=own_data(p)
    del d["pv"]
    return d


def snapshot(l):
    assert type(l) is Ledger and l.initial in ((1,1),(0,1))
    assert 0<=l.tick<=HORIZON and len(l.world_sha256)==64
    assert len(l.remaining)==len(l.inventories)==len(l.retired)==2
    assert all(type(x) is int and x>=0 for x in (*l.remaining,*l.inventories,l.spent))
    assert all(r<=CAP for r in l.inventories)
    assert sum(l.remaining)+sum(l.inventories)+l.spent==2+sum(l.initial)
    assert l.spent==len(l.paid) and len(set(l.paid))==len(l.paid)
    assert len(set(l.missed))==len(l.missed)
    assert all(len(sid)==64 and o in OWNERS and m in MATERIALS and
               outcome in ("GRANTED","CONTENDED","SOURCE_CHANGED_DURING_NATIVE","TERMINAL_DUE_SUPPRESSED")
               and 1<=tick<=l.tick for sid,o,m,outcome,tick in l.adjudicated)
    assert len({r[0] for r in l.adjudicated})==len(l.adjudicated)
    for i,o in enumerate(OWNERS):
        retirement=l.retired[i]
        paid=tuple(t for name,t in l.paid if name==o)
        missed=tuple(t for name,t in l.missed if name==o)
        grant_ticks=[r[4] for r in l.adjudicated if r[1]==o and r[3]=="GRANTED"]
        assert retirement in (None,4) and (retirement is None)==(not missed)
        assert paid in ((),(4,)) and missed in ((),(4,)) and not (paid and missed)
        assert (l.tick>=4)==bool(paid or missed)
        if retirement:
            assert l.inventories[i]==0 and all(t<retirement for t in grant_ticks)
        assert l.inventories[i]==l.initial[i]-len(paid)+len(grant_ticks)
    debits=tuple(sum(r[2]==m and r[3]=="GRANTED" for r in l.adjudicated) for m in MATERIALS)
    assert tuple(l.remaining[i]+debits[i] for i in range(2))==(1,1)
    return dict(tick=l.tick,world_sha256=l.world_sha256,initial_reserves=l.initial,
                materials=MATERIALS,remaining=l.remaining,reserves=l.inventories,spent=l.spent,
                total=2+sum(l.initial),cap=CAP,alive=tuple(r is None for r in l.retired),retired=l.retired,
                paid=l.paid,missed=l.missed,grant_debits=debits,adjudicated=l.adjudicated)

def ledger_hash(l):
    return h(snapshot(l))


def make_world():
    coords=((-28,0),(0,0),(28,0),(18,20))
    return World(definitions={"box":Definition(parts=[Part(id="body",primitive="box",half=HALF)])},
        objects=[Object(id=name,kind="box",position=(x*Q,y*Q,1.),velocity=ZERO,
                        mass=1,restitution=0,dynamic=True,drive_acceleration=64,
                        agent=AgentState(mode="idle") if i in OWNER_INDICES else None)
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
    for i,o in enumerate(w.objects):
        assert o.kind=="box" and o.dynamic and o.mass==1 and o.restitution==0
        assert o.position[2]==1 and o.velocity[2]==0 and o.scale==(1.,)*3
        assert o.rotation==o.angular_velocity==ZERO and not o.motion_loop and not o.motors
        assert o.drive_acceleration==64 and not o.part_materials and not o.morph_weights
        assert all(math.isfinite(float(v)) for v in (*o.position,*o.velocity))
        assert all(abs(float(v))<=2 for v in (*o.position[:2],*o.velocity[:2]))
        if i in OWNER_INDICES and roles[OWNER_INDICES.index(i)]:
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


def actual_rays(w,roles):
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
        if not roles[i]:
            all_rays.append(())
            continue
        origin=np.asarray(w.objects[idx].position,dtype=float)
        owner=[]
        for label,direction in zip(CHANNELS[:1] if i==0 else CHANNELS,(FORWARD[i],) if i==0 else (FORWARD[i],"Y+"),strict=True):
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


def packet(w,l,rays,local,i,previous,outcome,maintenance="NO_DUE"):
    assert l.world_sha256==whash(w)
    if not rays[i]:return None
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
    return Own(OWNERS[i],l.tick,raw(w)[OWNER_INDICES[i]],FORWARD[i],l.retired[i] is None,CAP,l.inventories[i],
               tuple(channels),previous,outcome,maintenance)


def width_clear(channel):
    assert tuple(x[0] for x in channel.rays)==OFFSETS
    return all(reading=="NO_RETURN" or 12*Q<float.fromhex(reading)<=RAY_RANGE
               for offset,reading in channel.rays)


def select(p):
    assert type(p) is Own and p.alive and p.acquire_goal==CAP
    assert 0<=p.inventory<=CAP and p.forward in FORWARD
    if p.inventory==CAP:
        return Choice("H",None,"OWN_CAP_SATISFIED")
    for c in p.channels:
        if c.local_status=="AVAILABLE":
            assert c.local_stock>0 and c.local_material in MATERIALS
            return Choice("COLLECT_ONE",c.label,"OWN_CURRENT_FORWARD_FIRST_ELSE_FLANK")
    if width_clear(p.channels[0]):
        return Choice(p.forward,None,"OWN_FORWARD_WIDTH_CLEAR")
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
    assert p.alive and l.retired[i] is None and p.inventory==l.inventories[i]
    return "ACCEPT"


def tracks(w):
    data=value(w)["objects"]
    return tuple((IDS[i],data[i]["motion_start"],data[i]["motion"]) for i in OWNER_INDICES)


def equal_except_pv(before,after):
    a,b=value(before),value(after)
    for x,y in zip(a["objects"],b["objects"],strict=True):
        x["position"],x["velocity"]=y["position"],y["velocity"]
    return a==b



def retire_roles(native,terminals):
    if not any(terminals):return native,None
    committed=native.model_copy(deep=True)
    before=value(native)
    patches=[]
    for i,term in enumerate(terminals):
        if not term:continue
        idx=OWNER_INDICES[i]
        o=committed.objects[idx]
        assert o.velocity==ZERO
        o.agent=None
        o.motion=[]
        o.motion_start=0
        patches.append((idx,OWNERS[i]))
    after=value(committed)
    records=[]
    for idx,owner in patches:
        changes={k:[before["objects"][idx][k],after["objects"][idx][k]]
                 for k in ("agent","motion","motion_start")}
        records.append(dict(owner=owner,fields=changes))
        for k in changes:before["objects"][idx][k]=after["objects"][idx][k]
    assert before==after and raw(native)==raw(committed)
    return committed,dict(changes=records,native_sha256=whash(native),committed_sha256=whash(committed))

class Trial:
    def __init__(self,case,reserves):
        self.case=case
        self.physics=ReferencePhysics()
        self.w=make_world()
        self.tick=self.serial=0
        self.owner_calls=0
        self.receipts=0
        self.events=[]
        admit(self.w,(True,True))
        self.l=Ledger(0,whash(self.w),reserves,(1,1),reserves,0,(None,None),(),(),())
        self.rays=actual_rays(self.w,(True,True))
        self.local=reach(self.w,self.rays)
        self.own=tuple(packet(self.w,self.l,self.rays,self.local,i,"INIT","NONE") for i in range(2))
        self.initial_raw=raw(self.w)
        self.prefix=[self.record()]
        emit_bounded(dict(kind="mount",case=case,tick=0,world=value(self.w),raw=raw(self.w),
                          world_sha256=whash(self.w),ledger=snapshot(self.l),ledger_sha256=ledger_hash(self.l),
                          own=[own_data(p) for p in self.own],evaluator_rays=self.rays,
                          physical_reach=self.local,geometry_gaps=geometry_gaps(self.w)))

    def record(self):
        return (raw(self.w),whash(self.w),canon(own_data(self.own[1])),canon(self.rays[1]))

    def verify_current(self):
        assert self.tick==self.serial==self.l.tick and self.l.world_sha256==whash(self.w)
        snapshot(self.l)
        roles=tuple(t is None for t in self.l.retired)
        admit(self.w,roles)
        for i,p in enumerate(self.own):
            if roles[i]:
                assert p==packet(self.w,self.l,self.rays,self.local,i,p.previous,p.outcome,p.maintenance)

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
        roles=tuple(t is None for t in l.retired)
        before=whash(w)
        choices=tuple(select(p) if roles[i] else None for i,p in enumerate(own))
        proposals=tuple(source(l,own[i],c.channel) if c is not None and c.action=="COLLECT_ONE" else None
                        for i,c in enumerate(choices))
        validations=tuple(check_collect(p,l,own[i],self.local) if p else "NO_OWN_CLAIM"
                          for i,p in enumerate(proposals))
        if any(p and validations[i]!="ACCEPT" for i,p in enumerate(proposals)):
            stop("INVALID_PRECOMMIT_SOURCE",case=self.case,tick=self.tick,validations=validations)
        request=w.model_copy(deep=True)
        active=tuple((idx,c) for idx,c in zip(OWNER_INDICES,choices,strict=True) if c is not None)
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
                 own_sha256=[h(own_data(p)) if roles[i] else None for i,p in enumerate(own)],
                 choices=[c._asdict() if c else None for c in choices],
                 collect=[p._asdict() if p else None for p in proposals],prevalidations=validations,
                 accepted_tracks=tuple(t for i,t in enumerate(tracks(request)) if roles[i]),
                 pre_reach=tuple(self.local[i] if roles[i] else () for i in range(2)),
                 time_hex=float(self.tick*DT).hex())
        npre=len(canon(pre))+1
        assert npre<=ROW_CAP
        reserve(npre+RETURN_BOUND,case=self.case,tick=self.tick+1)
        emit(pre)
        self.owner_calls+=len(active)
        self.serial+=1
        result=self.physics.step(request,self.tick*DT)
        try:
            ret,committed,new_l,fresh,post_rays,post_local,events=self.adjudicate(
                w,l,own,roles,before,choices,proposals,validations,request,req,result)
            assert len(canon(ret))+1<=RETURN_BOUND
        except Exception as e:
            self.invalid_return(result,req,before,"POST_NATIVE_ADMISSION_OR_ACCOUNT",dict(error=type(e).__name__,message=str(e)[:160]))
        # Immutable coherent replacement only after validated return/account.
        self.w,self.l,self.tick=committed,new_l,self.serial
        self.own,self.rays,self.local=fresh,post_rays,post_local
        self.receipts+=sum(p is not None for p in fresh)
        self.events.extend(events)
        if self.tick<=3:self.prefix.append(self.record())
        emit(ret,RETURN_BOUND)

    def adjudicate(self,w,l,own,roles,before,choices,proposals,validations,request,req,result):
        native_sha=whash(result)
        admit(result,roles)
        clears=tuple(tuple(float(swept_gap(w.objects[idx],result.objects[idx],w.objects[k],result.objects[k])).hex()
                           for k in range(len(IDS)) if k!=idx) for idx in OWNER_INDICES)
        xabs,vabs=((24,2),(20,2),(20,0),(20,0),(20,0))[self.serial-1]
        checks=dict(native_source=result is not w and result is not request and whash(w)==before
                    and whash(request)==req and equal_except_pv(request,result),
                    owners_native_expected=all(result.objects[idx].position==(sign*xabs*Q,0.,1.)
                       and result.objects[idx].velocity==(-sign*float(vabs),0.,0.)
                       for sign,idx in zip((-1,1),OWNER_INDICES,strict=True)),
                    pair_positive=all(float.fromhex(g)>0 for g in geometry_gaps(result)),
                    swept_clear=all(float.fromhex(v)>0 for band in clears for v in band),
                    passive_unchanged=all(raw(result)[i]==self.initial_raw[i] for i in MATERIAL_INDICES),
                    old_ledger_unchanged=self.l is l)
        post_rays=actual_rays(result,roles)
        post_local=reach(result,post_rays)
        if not all(checks.values()):
            raise ValueError("PHYSICAL_CHECK:"+str(checks))
        # Every authentic proposal physically revalidated against SAME old cut,
        # prior to any due/allocation effects. Keep actual booleans independently.
        revalidated=[]
        for i,p in enumerate(proposals):
            if p is None:revalidated.append(None);continue
            j=CHANNELS.index(p.channel)
            pre_gate=self.local[i][j]
            post_gate=post_local[i][j]
            assert validations[i]=="ACCEPT" and check_collect(p,l,own[i],self.local)=="ACCEPT"
            assert pre_gate["eligible"] and pre_gate["authorized_material"]==p.material
            same_rest=raw(w)[OWNER_INDICES[i]]==raw(result)[OWNER_INDICES[i]]
            revalidated.append(bool(same_rest and post_gate["eligible"] and post_gate["authorized_material"]==p.material))
        remaining=list(l.remaining)
        reserves=list(l.inventories)
        retired=list(l.retired)
        spent=l.spent
        paid=list(l.paid)
        missed=list(l.missed)
        dues=[]
        # Settle both independent actual due events entirely before allocation.
        for i,o in enumerate(OWNERS):
            if not roles[i]:
                dues.append(None)
                continue
            due="NO_DUE"
            if self.serial%4==0:
                if l.inventories[i]>0:
                    reserves[i]-=1
                    spent+=1
                    paid.append((o,self.serial))
                    due="PAID"
                else:
                    retired[i]=self.serial
                    missed.append((o,self.serial))
                    due="MISSED_TERMINAL"
            dues.append(dict(owner=o,actual_tick=self.serial,outcome=due,
                             reserve_before=l.inventories[i],reserve_after_due=reserves[i],
                             debit=int(due=="PAID"),alive_after_due=retired[i] is None))
        reserve_after_due=tuple(reserves)
        adjudicated=list(l.adjudicated)
        events=[]
        outcomes=["NO_OWN_COLLECT"]*2
        # Only living, physically legitimate authentic claims may consume stage stock.
        for i,p in enumerate(proposals):
            if p is None:continue
            j=CHANNELS.index(p.channel)
            k=MATERIALS.index(p.material)
            old_stock=remaining[k]
            debit=credit=0
            if retired[i] is not None:
                outcome="TERMINAL_DUE_SUPPRESSED"
            elif not revalidated[i]:
                outcome="SOURCE_CHANGED_DURING_NATIVE"
            elif old_stock==0:
                assert any(e["material"]==p.material and e["outcome"]=="GRANTED" for e in events)
                outcome="CONTENDED"
            else:
                assert reserves[i]<CAP and old_stock>0
                remaining[k]-=1
                reserves[i]+=1
                debit=credit=1
                outcome="GRANTED"
            outcomes[i]=outcome
            adjudicated.append((p.source_id,p.owner,p.material,outcome,self.serial))
            events.append(dict(source=p._asdict(),owner=p.owner,material=p.material,outcome=outcome,
                               same_actual_material_revalidated=revalidated[i],pre_gate=self.local[i][j],
                               post_gate=post_local[i][j],debit=debit,credit=credit,
                               pre_cut_stock=l.remaining[k],stage_stock_before=old_stock,stage_stock_after=remaining[k],
                               reserve_after_due=reserve_after_due[i],reserve_after_grant=reserves[i]))
        terminals=tuple(roles[i] and retired[i] is not None for i in range(2))
        committed,patch=retire_roles(result,terminals)
        admit(committed,tuple(r is None for r in retired))
        after=whash(committed)
        new_l=Ledger(self.serial,after,l.initial,tuple(remaining),tuple(reserves),spent,tuple(retired),
                     tuple(paid),tuple(missed),tuple(adjudicated))
        old_snap,new_snap=snapshot(l),snapshot(new_l)
        assert old_snap["total"]==new_snap["total"]
        fresh=tuple(packet(committed,new_l,post_rays,post_local,i,c.action,outcomes[i],dues[i]["outcome"])
                    if roles[i] else None for i,c in enumerate(choices))
        ret=dict(kind="return",case=self.case,tick=self.serial,source_sha256=before,request_sha256=req,
                 native_return_sha256=native_sha,committed_world_sha256=after,role_patch=patch,
                 raw=raw(result),own_receipts=[receipt_data(o) for o in fresh],geometry_gaps=geometry_gaps(result),
                 swept_gap_hex=clears,evaluator_rays=post_rays,post_native_reach=post_local,
                 checks=checks,old_ledger_sha256=ledger_hash(l),ledger=new_snap,ledger_sha256=ledger_hash(new_l),
                 dues=dues,reserves_after_all_due=reserve_after_due,spent_after_all_due=spent,adjudications=events)
        return ret,committed,new_l,fresh,post_rays,post_local,events

def run():
    emit_bounded(dict(kind="law",q_hex=Q.hex(),dt_hex=DT.hex(),raw_order=IDS,
                      owner_pv_binding=dict(zip(OWNERS,OWNER_INDICES,strict=True)),material_order=MATERIALS,
                      ray_offsets_q=OFFSETS,channel_order=CHANNELS,ray_range_q=64,cap=CAP,due_every=4,
                      swept_gap_order=[[name for i,name in enumerate(IDS) if i!=idx] for idx in OWNER_INDICES],
                      geometry_pair_order=[(IDS[i],IDS[j]) for i,j in PAIR_ORDER],max_native_steps=10,
                      precommit_own_source="PREVIOUS_SAME_CASE_MOUNT_OR_RETURN",
                      return_receipt_pv="REJOIN_RAW_BY_OWNER_BINDING"))
    trials=[Trial(*c) for c in CASES]
    assert len({id(t.w) for t in trials})==len({id(t.physics) for t in trials})==2
    for tick in (1,2,3):
        for t in trials:t.step()
    matched=trials[0].prefix==trials[1].prefix
    gate=matched and all(t.tick==3 and all(p.channels[0].local_material=="C" and
             p.channels[0].local_stock==1 for p in t.own) and
             t.own[1].channels[1].local_material=="D" and t.own[1].channels[1].local_stock==1
             and not t.l.adjudicated for t in trials)
    emit_bounded(dict(kind="prefix_gate",all_actual_t3_before_t4=all(t.tick==3 for t in trials),
                      exact_b_prefix=matched,valid=gate,actual_steps=sum(t.serial for t in trials)))
    if not gate:stop("INVALID_PREFIX_GATE")
    for t in trials:t.step()
    emit_bounded(dict(kind="due_gate",all_actual_t4_before_t5=all(t.tick==4 for t in trials),
                      ledgers=[snapshot(t.l) for t in trials],actual_steps=sum(t.serial for t in trials)))
    for t in trials:t.step()
    patterns=[[(e["owner"],e["material"],e["outcome"]) for e in t.events] for t in trials]
    expected=[[("A","C","GRANTED"),("B","C","CONTENDED"),("B","D","GRANTED")],
              [("A","C","TERMINAL_DUE_SUPPRESSED"),("B","C","GRANTED"),("B","D","GRANTED")]]
    final=[(t.l.remaining,t.l.inventories,t.l.spent,t.l.retired) for t in trials]
    actual_all_revalidated=all(e["same_actual_material_revalidated"] for t in trials for e in t.events)
    positive=patterns==expected and final==[((0,0),(1,1),2,(None,None)),((0,0),(0,2),1,(4,None))] and actual_all_revalidated
    emit_bounded(dict(kind="summary",result="E68_TERMINAL_CLAIM_ALLOCATION_COMPLETE_PENDING_EXTERNAL_AUDIT",
                      positive=positive,actual_steps=sum(t.serial for t in trials),
                      live_precommits=sum(t.owner_calls for t in trials),fresh_receipts=sum(t.receipts for t in trials),
                      proposals=sum(len(t.events) for t in trials),grants=sum(e["credit"] for t in trials for e in t.events),
                      paid=sum(len(t.l.paid) for t in trials),missed=sum(len(t.l.missed) for t in trials),
                      all_actual_physical_revalidation=actual_all_revalidated,patterns=patterns,
                      final_ledgers=[snapshot(t.l) for t in trials]))
