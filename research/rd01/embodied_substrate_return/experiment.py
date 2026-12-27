"""E73 actual prior-retired locked substrate manifestation and consumption."""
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
from genesis_lite.world.timeline import digest, diff, apply

Q=1/64
DT=1/32
HALF=(8*Q,)*3
ZERO=(0.,0.,0.)
IDS=("A","B","C")
OWNERS=("A","B")
MATERIALS=("C",)
CHANNELS=("N","E","S","W")
DIRS={"N":(0.,1.,0.),"E":(1.,0.,0.),"S":(0.,-1.,0.),"W":(-1.,0.,0.)}
COMMANDS={"H":ZERO,"COLLECT_ONE":ZERO,**{k:tuple(2*x for x in v) for k,v in DIRS.items()}}
RAY_RANGE=64*Q
EPS=1e-5
OFFSETS=(-8,0,8)
CAP=2
INITIAL_RESERVES=(0,2)
INITIAL_STOCK=(0,)
CADENCE=4
HORIZON=12
RAW_CAP=448976
ROW_CAP=8192
PRE_BOUND=4096
RETURN_BOUND=8192
OWNER_BOUND=4096
STEP_BOUND=20480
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
    return {o.id:hexv((*o.position,*o.velocity)) for o in w.objects}


def make_world():
    coords=((0,-12),(20,-40))
    return World(definitions={"box":Definition(parts=[Part(id="body",primitive="box",half=HALF)])},
        objects=[Object(id=name,kind="box",position=(x*Q,y*Q,1.),velocity=ZERO,
                        mass=1,restitution=0,dynamic=True,drive_acceleration=64,
                        agent=AgentState(mode="idle") if i<2 else None)
                 for i,(name,(x,y)) in enumerate(zip(OWNERS,coords,strict=True))],
        dt=DT,environment=Environment(gravity=ZERO,ground_enabled=False))


def admit(w,roles):
    assert w.version==2 and w.dt==DT and w.environment.gravity==ZERO and not w.environment.ground_enabled
    assert tuple(w.definitions)==("box",)
    ids=tuple(o.id for o in w.objects)
    assert ids[:2]==OWNERS and ids==tuple(i for i in IDS if i in ids) and len(set(ids))==len(ids)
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
    return tuple((a.id,b.id,float(signed_gap(a,b)).hex()) for i,a in enumerate(w.objects) for b in w.objects[i+1:])


class Channel(NamedTuple):
    direction:str
    rays:tuple  # ordered offsets known from law; actual distances only
    material:str | None
    stock:int | None
    status:str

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
    reserves:tuple
    stocks:tuple
    locked:int
    spent:int
    retired:tuple
    paid:tuple
    missed:tuple
    manifested:tuple  # material,anchor_owner,death_tick,tick,payload_sha256,native_sha256
    consumed:tuple  # material,owner,tick,source_id,payload_sha256,native_sha256
    resolved:tuple  # source_id,owner,material,outcome,tick

class Claim(NamedTuple):
    owner:str
    material:str
    direction:str
    action:str
    source_tick:int
    world_sha256:str
    ledger_sha256:str
    own_sha256:str
    source_id:str

class Choice(NamedTuple):
    action:str
    direction:str | None
    reason:str

def alive(l,i):
    return l.retired[i] is None

def snapshot(l):
    assert 0<=l.tick<=HORIZON and len(l.world_sha256)==64
    assert len(l.reserves)==len(l.retired)==2 and len(l.stocks)==1
    assert all(type(x) is int and x>=0 for x in (*l.reserves,*l.stocks,l.locked,l.spent))
    assert all(r<=CAP for r in l.reserves) and l.stocks[0] in (0,1) and l.locked in (0,1)
    assert sum(l.reserves)+sum(l.stocks)+l.locked+l.spent==3
    assert len(l.paid)==l.spent and len(set(l.paid))==len(l.paid) and len(set(l.missed))==len(l.missed)
    assert len({r[0] for r in l.resolved})==len(l.resolved)
    assert all(len(sid)==64 and o in OWNERS and m=="C" and
               outcome in ("GRANTED","CONTENDED","TERMINAL_DUE_SUPPRESSED","SOURCE_CHANGED_DURING_NATIVE","RESERVE_FULL")
               and 1<=t<=l.tick for sid,o,m,outcome,t in l.resolved)
    for i,o in enumerate(OWNERS):
        terminal=l.retired[i]
        dues=tuple(range(CADENCE,(l.tick if terminal is None else terminal)+1,CADENCE))
        paid=tuple(t for owner,t in l.paid if owner==o)
        missed=tuple(t for owner,t in l.missed if owner==o)
        grants=tuple(t for sid,owner,m,outcome,t in l.resolved if owner==o and outcome=="GRANTED")
        if terminal is None:assert paid==dues and not missed
        else:
            assert terminal in range(CADENCE,l.tick+1,CADENCE)
            assert paid==dues[:-1] and missed==(terminal,) and l.reserves[i]==0
            assert all(t<terminal for t in grants)
        assert l.reserves[i]==INITIAL_RESERVES[i]+len(grants)-len(paid)
    assert len(l.manifested)<=1 and len(l.consumed)<=1
    assert l.locked+len(l.manifested)==1 and l.stocks[0]+len(l.consumed)==len(l.manifested)
    for m,o,death,t,ph,nh in l.manifested:
        assert m=="C" and o=="A" and l.retired[0]==death and death<t<=l.tick and len(ph)==len(nh)==64
    for m,o,t,sid,ph,nh in l.consumed:
        assert m=="C" and o in OWNERS and len(sid)==len(ph)==len(nh)==64 and l.manifested[0][3]<t<=l.tick
        assert l.manifested[0][4]==ph
    assert tuple((sid,o,m,"GRANTED",t) for m,o,t,sid,ph,nh in l.consumed)==tuple(r for r in l.resolved if r[3]=="GRANTED")
    return l._asdict()

def roster_check(w,l):
    assert tuple(o.id for o in w.objects)==OWNERS+tuple(m for i,m in enumerate(MATERIALS) if l.stocks[i])

def ledger_hash(l):
    return h(snapshot(l))

def own_data(p):
    if p is None:return None
    d=p._asdict()
    d["channels"]=tuple(c._asdict() for c in p.channels)
    return d

def receipt_data(p):
    d=own_data(p)
    if d is not None:del d["pv"]
    return d

def actual_rays(w,active):
    before=whash(w)
    geo=ReferenceGeometry()
    surfaces=[]
    for o in w.objects:
        s,=geo.surfaces(o,w.definitions[o.kind])
        assert s.primitive=="box" and s.visible and s.collision
        assert np.isfinite(s.center).all() and np.isfinite(s.half).all() and (s.half>0).all()
        surfaces.append((o.id,s))
    output=[]
    for i,enabled in enumerate(active):
        if not enabled:
            output.append(None)
            continue
        origin=np.asarray(w.objects[i].position,dtype=float)
        channels=[]
        for direction in CHANNELS:
            vector=np.array([DIRS[direction]],dtype=float)
            lateral=0 if direction in ("N","S") else 1
            band=[]
            for offset in OFFSETS:
                point=origin.copy()
                point[lateral]+=offset*Q
                distances=[]
                for name,s in surfaces:
                    if name==OWNERS[i]:continue
                    assert not (np.abs((point-s.center)@s.rotation)<=s.half+EPS).all()
                    t,_,_=ReferenceRenderer.hit(s,point,vector)
                    d=float(t[0])
                    assert not math.isnan(d) and d>EPS
                    distances.append((name,d))
                nearest=min(d for name,d in distances)
                if nearest<=RAY_RANGE:
                    ids=tuple(name for name,d in distances if d==nearest)
                    reading=float(nearest).hex()
                else:
                    ids=()
                    reading="NO_RETURN"
                band.append((reading,ids))
            channels.append(tuple(band))
        output.append(tuple(channels))
    assert whash(w)==before
    return tuple(output)

def reach(w,rays,roles):
    # Compact law: candidate, owner_rest, material_role, material_rest,
    # distance_ok, signed_gap_hex, eligible. Unique center from exact ray ids.
    output=[]
    for i,bands in enumerate(rays):
        if bands is None:
            output.append(None)
            continue
        body=w.objects[i]
        records=[]
        for band in bands:
            reading,ids=band[1]
            candidate=ids[0] if len(ids)==1 else None
            material_role=candidate in MATERIALS
            dist_ok=reading!="NO_RETURN" and 8*Q<float.fromhex(reading)<=12*Q
            gap=None
            rest=False
            if candidate is not None:
                target=next(o for o in w.objects if o.id==candidate)
                gap=signed_gap(body,target)
                rest=target.velocity==ZERO
            body_rest=body.velocity==ZERO
            eligible=body_rest and material_role and rest and dist_ok and gap is not None and gap>0
            records.append((candidate,body_rest,material_role,rest,dist_ok,None if gap is None else float(gap).hex(),bool(eligible)))
        output.append(tuple(records))
    return tuple(output)

def packet(w,l,rays,local,i,previous,maintenance,grant):
    assert l.world_sha256==whash(w) and rays[i] is not None
    channels=[]
    for direction,band,gate in zip(CHANNELS,rays[i],local[i],strict=True):
        m=gate[0] if gate[-1] else None
        stock=l.stocks[MATERIALS.index(m)] if m is not None else None
        status="UNAVAILABLE" if m is None else "AVAILABLE" if stock else "EMPTY"
        channels.append(Channel(direction,tuple(b[0] for b in band),m,stock,status))
    return Own(OWNERS[i],l.tick,raw(w)[OWNERS[i]],alive(l,i),l.reserves[i],CAP,
               tuple(channels),previous,maintenance,grant)

def wide(c):
    return all(r=="NO_RETURN" or 12*Q<float.fromhex(r)<=RAY_RANGE for r in c.rays)

def select(p):
    assert type(p) is Own and p.alive and p.cap==CAP and 0<=p.reserve<=CAP
    assert tuple(c.direction for c in p.channels)==CHANNELS
    velocity=unpack(p.pv)[3:]
    assert velocity in COMMANDS.values()
    if (p.tick+1)%CADENCE==0 and p.reserve==0:
        return Choice("H",None,"ZERO_AT_NEXT_DUE")
    if p.reserve==CAP:
        return Choice("H",None,"FULL")
    if velocity==ZERO:
        for c in p.channels:
            if c.status=="AVAILABLE":
                assert c.material in MATERIALS and c.stock>0
                return Choice("COLLECT_ONE",c.direction,"LOCAL_AVAILABLE")
    clear=[c for c in p.channels if wide(c)]
    if not clear:return Choice("H",None,"NO_WIDTH_CLEAR")
    # Choose nearest finite center range, then fixed declared channel order.
    chosen=min(clear,key=lambda c:(float("inf") if c.rays[1]=="NO_RETURN" else float.fromhex(c.rays[1]),
                                   CHANNELS.index(c.direction)))
    desired=COMMANDS[chosen.direction]
    if velocity!=ZERO and velocity!=desired:
        return Choice("H",None,"BRAKE_DIRECTION_CHANGE")
    return Choice(chosen.direction,chosen.direction,"FINITE_CLEAR_CENTER" if chosen.rays[1]!="NO_RETURN" else "BOUNDED_MISS_CLEAR")

def source(l,p,direction):
    c=p.channels[CHANNELS.index(direction)]
    d=dict(owner=p.owner,material=c.material,direction=direction,action="COLLECT_ONE",source_tick=l.tick,
           world_sha256=l.world_sha256,ledger_sha256=ledger_hash(l),own_sha256=h(own_data(p)))
    return Claim(**d,source_id=h(d))

def check_claim(claim,l,p,local):
    assert claim.owner==p.owner and p.owner in OWNERS and claim.action=="COLLECT_ONE" and p.alive
    assert claim==source(l,p,claim.direction)
    assert all(r[0]!=claim.source_id for r in l.resolved)
    i=OWNERS.index(p.owner)
    j=CHANNELS.index(claim.direction)
    c=p.channels[j]
    assert alive(l,i) and p.reserve==l.reserves[i]<CAP and c.status=="AVAILABLE"
    assert local[i][j][-1] and local[i][j][0]==claim.material==c.material
    assert c.stock==l.stocks[MATERIALS.index(c.material)]>0

def tracks(w,active):
    data=value(w)["objects"]
    return tuple((IDS[i],data[i]["motion_start"],data[i]["motion"]) for i in range(2) if active[i])

def equal_except_pv(before,after):
    a,b=value(before),value(after)
    for x,y in zip(a["objects"],b["objects"],strict=True):
        x["position"],x["velocity"]=y["position"],y["velocity"]
    return a==b

def retire_roles(native,terminals):
    if not terminals:return native,()
    committed=native.model_copy(deep=True)
    before=value(native)
    patches=[]
    for i in terminals:
        obj=committed.objects[i]
        assert obj.velocity==ZERO and obj.agent is not None
        obj.agent=None
        obj.motion=[]
        obj.motion_start=0
    after=value(committed)
    for i in terminals:
        patch={k:[before["objects"][i][k],after["objects"][i][k]] for k in ("agent","motion","motion_start")}
        patches.append(dict(owner=OWNERS[i],fields=patch))
        for k in patch:before["objects"][i][k]=after["objects"][i][k]
    assert before==after and raw(native)==raw(committed)
    return committed,tuple(patches)


def remove_units(native,consumed):
    """Existing pure Timeline diff/apply, exact native object identity removal."""
    if not consumed:return native,None
    old=value(native)
    expected_raw=value(native)
    expected_raw["objects"]=[o for o in expected_raw["objects"] if o["id"] not in consumed]
    expected=World.model_validate(expected_raw)
    assert value(expected)==expected_raw
    patch=diff(native,expected,size=1.0)
    assert set(patch)=={"upsert","remove","order","definitions","delete_definitions","globals","regions"}
    assert patch["remove"]==sorted(consumed) and patch["order"]==[o["id"] for o in expected_raw["objects"]]
    assert not any(patch[k] for k in ("upsert","definitions","delete_definitions","globals"))
    result=apply(native,patch)
    assert value(native)==old and value(result)==expected_raw
    assert raw(result)=={k:v for k,v in raw(native).items() if k not in consumed}
    return result,patch


class UnsupportedPlacement(ValueError):
    pass

def template():
    # Exact predeclared passive payload law; position is NOT initialized as a
    # native object and is supplied only by a later actual retained corpse.
    p=Object(id="C",kind="box",position=(0.,0.,1.),velocity=ZERO,mass=1,restitution=0,
             dynamic=True,drive_acceleration=64,agent=None).model_dump(mode="json")
    del p["position"]
    return p

def manifest_unit(base,anchor,template_payload):
    assert tuple(o.id for o in base.objects)==OWNERS and base.objects[0].agent is None
    assert raw(base)["A"]==anchor and base.objects[0].velocity==ZERO
    pos=tuple(base.objects[0].position[j]+(20*Q if j==0 else 0.) for j in range(3))
    payload=dict(template_payload,position=list(pos))
    expected_raw=value(base)
    expected_raw["objects"].append(payload)
    expected=World.model_validate(expected_raw)
    assert value(expected)==expected_raw and expected.objects[-1].id=="C"
    c=expected.objects[-1]
    gaps=tuple((o.id,float(signed_gap(o,c)).hex()) for o in base.objects)
    if not all(float.fromhex(g)>0 for _,g in gaps):
        raise UnsupportedPlacement(canon(dict(anchor_raw=anchor,proposed_position=pos,gaps=gaps)).decode())
    patch=diff(base,expected,size=1.0)
    assert set(patch)=={"upsert","remove","order","definitions","delete_definitions","globals","regions"}
    assert patch["upsert"]=={"C":payload} and patch["order"]==["A","B","C"]
    assert not any(patch[k] for k in ("remove","definitions","delete_definitions","globals"))
    result=apply(base,patch)
    assert value(result)==expected_raw and raw(base)=={k:v for k,v in raw(result).items() if k!="C"}
    admit(result,tuple(o.agent is not None for o in result.objects[:2]))
    return result,patch,payload,gaps

class Trial:
    def __init__(self):
        self.w=make_world()
        self.physics=ReferencePhysics()
        self.tick=self.native_calls=self.callbacks=self.receipts=0
        self.ray_count=0
        self.template=canon(template())
        self.manifest_payload=None
        self.archive=()  # immutable canonical bytes for exact consumed native payload
        self.terminal_raw={}
        self.retirement_lineage=None
        self.sense_change=None
        self.l=Ledger(0,whash(self.w),INITIAL_RESERVES,INITIAL_STOCK,1,0,(None,None),(),(),(),(),())
        admit(self.w,(True,True))
        roster_check(self.w,self.l)
        snapshot(self.l)
        self.rays=actual_rays(self.w,(True,True))
        self.ray_count=24
        self.local=reach(self.w,self.rays,(True,True))
        self.own=tuple(packet(self.w,self.l,self.rays,self.local,i,"INIT","NONE","NONE") for i in range(2))
        emit_bounded(dict(kind="mount",tick=0,world=value(self.w),raw=raw(self.w),
                          world_sha256=whash(self.w),ledger=snapshot(self.l),ledger_sha256=ledger_hash(self.l),
                          reserved_template=json.loads(self.template),template_sha256=sha256(self.template).hexdigest(),
                          reserved_lineage=dict(owner="A",unit="C",locked=1,placement_offset_q=[20,0,0]),
                          own_sha256=[h(own_data(p)) for p in self.own],geometry_gaps=geometry_gaps(self.w)))
        for i,p in enumerate(self.own):
            row=self.owner_row(0,i,p,self.rays[i],self.local[i],self.rays[i],self.local[i],False)
            assert len(canon(row))+1<=OWNER_BOUND
            emit_bounded(row)

    @staticmethod
    def owner_row(tick,i,p,native_rays,native_local,committed_rays,committed_local,recomputed):
        return dict(kind="owner_receipt",tick=tick,owner=OWNERS[i],own_sha256=h(own_data(p)),
                    own=receipt_data(p),native_rays=native_rays,native_reach=native_local,
                    committed_rays=committed_rays if recomputed else None,
                    committed_rays_recomputed=recomputed,committed_reach=committed_local)

    def verify_current(self):
        w,l=self.w,self.l
        active=tuple(alive(l,i) for i in range(2))
        assert self.tick==self.native_calls==l.tick and l.world_sha256==whash(w)
        admit(w,active)
        snapshot(l)
        roster_check(w,l)
        assert bool(self.manifest_payload)==bool(l.manifested)
        if l.manifested:
            assert sha256(self.manifest_payload).hexdigest()==l.manifested[0][4]
        assert tuple((m,sha256(data).hexdigest()) for m,data in self.archive)==tuple((r[0],r[4]) for r in l.consumed)
        assert self.local==reach(w,self.rays,active)
        for i,p in enumerate(self.own):
            if active[i]:assert p==packet(w,l,self.rays,self.local,i,p.previous,p.maintenance,p.grant)
            else:assert raw(w)[OWNERS[i]]==self.terminal_raw[OWNERS[i]]
        return active

    def invalid(self,native,req,before,reason,kind="INVALID_RETURN"):
        emit(dict(kind="invalid_native_return",tick=self.native_calls,source_sha256=before,
                  request_sha256=req,native_return_sha256=whash(native),raw=raw(native),
                  old_ledger=snapshot(self.l),old_ledger_sha256=ledger_hash(self.l),
                  no_coherent_commit=True,reason=reason),RETURN_BOUND)
        stop(kind,actual_native_calls=self.native_calls,last_committed_tick=self.tick,
             original_locked=self.l.locked)

    def step(self):
        active=self.verify_current()
        assert self.tick<HORIZON and any(active)
        w,l,own=self.w,self.l,self.own
        before=whash(w)
        reserve(STEP_BOUND,tick=self.tick+1)
        choices=tuple(select(p) if active[i] else None for i,p in enumerate(own))
        proposals=tuple(source(l,own[i],c.direction) if c and c.action=="COLLECT_ONE" else None
                        for i,c in enumerate(choices))
        try:
            for i,p in enumerate(proposals):
                if p:check_claim(p,l,own[i],self.local)
        except AssertionError:
            stop("INVALID_PRECOMMIT_SOURCE",tick=self.tick+1,claims=[p._asdict() if p else None for p in proposals])
        assert self.l is l and self.own is own and whash(w)==before
        request=w.model_copy(deep=True)
        for i,c in enumerate(choices):
            if c:
                request.objects[i].motion=[Keyframe(time=0,velocity=COMMANDS[c.action])]
                request.objects[i].motion_start=self.tick*DT
        a,b=value(w),value(request)
        for i,enabled in enumerate(active):
            if enabled:
                for k in ("motion","motion_start"):a["objects"][i][k]=b["objects"][i][k]
        assert a==b and raw(w)==raw(request)
        req=whash(request)
        pre=dict(kind="precommit",tick=self.tick+1,source_sha256=before,request_sha256=req,
                 old_ledger_sha256=ledger_hash(l),active=active,time_hex=float(self.tick*DT).hex(),
                 own_sha256=[h(own_data(p)) if active[i] else None for i,p in enumerate(own)],
                 choices=[c._asdict() if c else None for c in choices],
                 claims=[p._asdict() if p else None for p in proposals],accepted_tracks=tracks(request,active))
        assert len(canon(pre))+1<=PRE_BOUND
        emit(pre,PRE_BOUND)
        self.callbacks+=sum(active)
        self.native_calls+=1
        native=self.physics.step(request,self.tick*DT)
        try:
            ret,rows,committed,new_l,fresh,post_rays,post_local,terminals,archive,manifest_payload=self.adjudicate(
                w,l,own,active,before,choices,proposals,request,req,native)
            assert len(canon(ret))+1<=RETURN_BOUND and all(len(canon(row))+1<=OWNER_BOUND for row in rows)
        except UnsupportedPlacement as e:
            self.invalid(native,req,before,str(e)[:1600],"UNSUPPORTED_MANIFEST_PLACEMENT")
        except (AssertionError,ValueError,TypeError,KeyError,IndexError) as e:
            self.invalid(native,req,before,type(e).__name__+":"+str(e)[:160])
        self.w,self.l,self.tick=committed,new_l,self.native_calls
        self.own,self.rays,self.local=fresh,post_rays,post_local
        self.archive=archive
        self.manifest_payload=manifest_payload
        self.receipts+=sum(p is not None for p in fresh)
        self.ray_count+=12*sum(active)*(2 if ret["removal_patch"] is not None or ret["manifest_patch"] is not None else 1)
        for i in terminals:
            self.terminal_raw[OWNERS[i]]=raw(committed)[OWNERS[i]]
            if i==0:
                assert self.retirement_lineage is None
                self.retirement_lineage=dict(owner="A",death_tick=self.tick,raw=self.terminal_raw["A"],
                                             native_return_sha256=ret["native_return_sha256"],
                                             committed_world_sha256=ret["committed_world_sha256"],
                                             role_patch=ret["role_patch"],role_patch_sha256=ret["role_patch_sha256"])
        if ret["b_manifest_sense_change"] is not None:self.sense_change=ret["b_manifest_sense_change"]
        emit(ret,RETURN_BOUND)
        for row in rows:emit(row,OWNER_BOUND)

    def adjudicate(self,w,l,own,active,before,choices,proposals,request,req,native):
        native_sha=whash(native)
        admit(native,active)
        roster_check(native,l)
        clears=[]
        unimpeded=[]
        for i,c in enumerate(choices):
            old,new=w.objects[i],native.objects[i]
            v=ZERO if c is None else COMMANDS[c.action]
            expected=tuple(old.position[j]+v[j]*DT for j in range(3))
            unimpeded.append(new.position==expected and new.velocity==v)
            clears.append(tuple((other.id,float(swept_gap(old,new,w.objects[k],other)).hex())
                                for k,other in enumerate(native.objects) if k!=i))
        native_raw=raw(native)
        native_payload={o["id"]:o for o in value(native)["objects"]}
        checks=dict(native_source=native is not w and native is not request and whash(w)==before
                    and whash(request)==req and equal_except_pv(request,native),
                    owners_unimpeded=all(unimpeded),
                    owners_swept_clear=all(float.fromhex(v)>0 for band in clears for _,v in band),
                    passive_unchanged=("C" not in native_payload or canon(native_payload["C"])==self.manifest_payload),
                    retired_unchanged=all(native_raw[m]==pv for m,pv in self.terminal_raw.items()),
                    old_ledger_unchanged=self.l is l,
                    pair_positive=all(float.fromhex(g)>0 for _,_,g in geometry_gaps(native)))
        if not all(checks.values()):raise ValueError("PHYSICAL_CHECK:"+str(checks))
        native_rays=actual_rays(native,active)
        native_local=reach(native,native_rays,active)
        revalidated=[]
        for i,p in enumerate(proposals):
            if p is None:
                revalidated.append(None)
                continue
            check_claim(p,l,own[i],self.local)
            gate=native_local[i][CHANNELS.index(p.direction)]
            revalidated.append(bool(gate[-1] and gate[0]==p.material and p.material in native_raw
                                    and raw(w)[OWNERS[i]]==native_raw[OWNERS[i]]
                                    and raw(w)[p.material]==native_raw[p.material]))
        next_tick=self.tick+1
        reserves=list(l.reserves)
        stocks=list(l.stocks)
        locked=l.locked
        retired=list(l.retired)
        spent=l.spent
        paid=list(l.paid)
        missed=list(l.missed)
        resolved=list(l.resolved)
        manifested=list(l.manifested)
        consumed=list(l.consumed)
        archive=list(self.archive)
        manifest_payload=self.manifest_payload
        maintenance=["NOT_DUE" if enabled else None for enabled in active]
        grants=["NO_OWN_COLLECT" if enabled else None for enabled in active]
        due_events=[]
        terminals=[]
        for i,enabled in enumerate(active):
            if not enabled or next_tick%CADENCE:continue
            if l.reserves[i]>0:
                reserves[i]-=1
                spent+=1
                paid.append((OWNERS[i],next_tick))
                maintenance[i]="PAID"
            else:
                retired[i]=next_tick
                missed.append((OWNERS[i],next_tick))
                terminals.append(i)
                maintenance[i]="MISSED_TERMINAL"
            due_events.append((OWNERS[i],maintenance[i],l.reserves[i],reserves[i],int(maintenance[i]=="PAID")))
        grant_events=[]
        removals=[]
        custody=[]
        for i,p in enumerate(proposals):
            if not p:continue
            k=MATERIALS.index(p.material)
            old_stock,old_reserve=stocks[k],reserves[i]
            debit=0
            if retired[i] is not None:outcome="TERMINAL_DUE_SUPPRESSED"
            elif not revalidated[i]:outcome="SOURCE_CHANGED_DURING_NATIVE"
            elif reserves[i]>=CAP:outcome="RESERVE_FULL"
            elif stocks[k]==0:
                assert l.stocks[k]>0 and p.material in removals
                outcome="CONTENDED"
            else:
                assert l.stocks[k]==stocks[k]==1 and p.material in native_payload and p.material not in removals
                stocks[k]-=1
                reserves[i]+=1
                debit=1
                outcome="GRANTED"
                payload=native_payload[p.material]
                ph=h(payload)
                assert manifest_payload==canon(payload)
                archive.append((p.material,canon(payload)))
                consumed.append((p.material,p.owner,next_tick,p.source_id,ph,native_sha))
                removals.append(p.material)
                custody.append(dict(material=p.material,owner=p.owner,tick=next_tick,source_id=p.source_id,
                                    native_return_sha256=native_sha,payload_sha256=ph,
                                    manifest_tick=l.manifested[0][3],native_raw=native_raw[p.material],
                                    native_object_payload=payload))
            grants[i]=outcome
            resolved.append((p.source_id,p.owner,p.material,outcome,next_tick))
            grant_events.append((p.source_id,p.owner,p.material,outcome,revalidated[i],old_stock,stocks[k],
                                 old_reserve,reserves[i],debit,debit))
        topology,removal_patch=remove_units(native,tuple(removals))
        role_world,role_patch=retire_roles(topology,terminals)
        committed_roles=tuple(t is None for t in retired)
        admit(role_world,committed_roles)
        assert raw(topology)==raw(role_world)
        committed=role_world
        manifest_patch=None
        manifest_event=None
        if l.retired[0] is not None and l.locked==1:
            assert not l.manifested and not l.consumed and l.stocks==(0,) and stocks==[0]
            assert self.retirement_lineage is not None and self.retirement_lineage["death_tick"]==l.retired[0]<next_tick
            assert raw(role_world)["A"]==self.retirement_lineage["raw"]==self.terminal_raw["A"]
            committed,manifest_patch,payload,gaps=manifest_unit(role_world,self.terminal_raw["A"],json.loads(self.template))
            manifest_payload=canon(payload)
            ph=h(payload)
            manifested.append(("C","A",l.retired[0],next_tick,ph,native_sha))
            locked=0
            stocks[0]=1
            manifest_event=dict(material="C",tick=next_tick,anchor_lineage=self.retirement_lineage,
                                offset_q=[20,0,0],template_sha256=sha256(self.template).hexdigest(),
                                native_return_sha256=native_sha,base_sha256=whash(role_world),
                                manifested_world_sha256=whash(committed),payload_sha256=ph,
                                payload=payload,raw=raw(committed)["C"],placement_gap_hex=gaps,
                                locked_before=1,locked_after=0,stock_before=0,stock_after=1)
        after=whash(committed)
        new_l=Ledger(next_tick,after,tuple(reserves),tuple(stocks),locked,spent,tuple(retired),
                     tuple(paid),tuple(missed),tuple(manifested),tuple(consumed),tuple(resolved))
        snapshot(new_l)
        roster_check(committed,new_l)
        recomputed=bool(removals or manifest_patch)
        post_rays=actual_rays(committed,active) if recomputed else native_rays
        post_local=reach(committed,post_rays,committed_roles)
        fresh=tuple(packet(committed,new_l,post_rays,post_local,i,c.action,maintenance[i],grants[i])
                    if active[i] else None for i,c in enumerate(choices))
        sense_change=None
        if manifest_patch and active[1]:
            j=CHANNELS.index("N")
            n=native_rays[1][j][1]
            p=post_rays[1][j][1]
            sense_change=dict(tick=next_tick,native_center=n,committed_center=p,
                              actual_recomputed=recomputed,owner="B",
                              miss_to_unique_c=n[0]=="NO_RETURN" and n[1]==() and len(p[1])==1 and p[1][0]=="C"
                              and p[0]!="NO_RETURN")
        ret=dict(kind="return",tick=next_tick,source_sha256=before,request_sha256=req,
                 native_return_sha256=native_sha,topology_world_sha256=whash(topology),
                 role_world_sha256=whash(role_world),committed_world_sha256=after,
                 raw=native_raw,native_roster=[o.id for o in native.objects],
                 committed_roster=[o.id for o in committed.objects],
                 removal_patch=removal_patch,removal_patch_sha256=h(removal_patch),custody=custody,
                 role_patch=role_patch,role_patch_sha256=h(role_patch),active_at_start=active,
                 manifest_patch=manifest_patch,manifest_patch_sha256=h(manifest_patch),manifest_event=manifest_event,
                 geometry_gaps=geometry_gaps(native),swept_gap_hex=clears,checks=checks,
                 ledger=snapshot(new_l),old_ledger_sha256=ledger_hash(l),ledger_sha256=ledger_hash(new_l),
                 due_events=due_events,grant_events=grant_events,own_sha256=[h(own_data(p)) if p else None for p in fresh],
                 b_manifest_sense_change=sense_change)
        rows=[self.owner_row(next_tick,i,p,native_rays[i],native_local[i],post_rays[i],post_local[i],recomputed)
              for i,p in enumerate(fresh) if p is not None]
        return ret,rows,committed,new_l,fresh,post_rays,post_local,terminals,tuple(archive),manifest_payload

def run():
    emit_bounded(dict(kind="law",q_hex=Q.hex(),dt_hex=DT.hex(),owner_ids=OWNERS,material_ids=MATERIALS,
                      raw_binding="stable native object ID; committed raw from exact topology and role patches",
                      ray_channel_order=CHANNELS,ray_offsets_q=OFFSETS,ray_range_q=64,
                      ray_entry=["distance_hex_or_NO_RETURN","nearest_ids"],reach_entry=[
                      "center_unique_candidate_or_null","owner_rest","material_role","material_rest",
                      "distance_ok","signed_gap_hex_or_null","eligible"],
                      initial_reserves=INITIAL_RESERVES,initial_stock=INITIAL_STOCK,initial_locked=1,
                      cap=CAP,due_every=4,max_native_steps=HORIZON,receipt_pv="REJOIN_RAW_BY_OWNER_ID",
                      same_geometry_ray_join="committed_rays=null iff no material topology change; rejoin native rays",
                      due_event_order=["owner","outcome","reserve_before","reserve_after","debit"],
                      grant_event_order=["source_id","owner","material","outcome","physical_revalidated",
                                         "stock_before","stock_after","reserve_after_due_before_grant","reserve_after_grant","debit","credit"],
                      manifested_order=["material","anchor_owner","death_tick","tick","payload_sha256","native_return_sha256"],
                      consumed_order=["material","owner","tick","source_id","payload_sha256","native_return_sha256"]))
    t=Trial()
    while t.tick<HORIZON and any(alive(t.l,i) for i in range(2)):t.step()
    l=t.l
    m=l.manifested[0] if l.manifested else None
    c=l.consumed[0] if l.consumed else None
    positive=bool(m and c and c[1]=="B" and l.retired[0]==m[2]<m[3]<c[2] and
                  t.sense_change and t.sense_change["miss_to_unique_c"] and t.sense_change["actual_recomputed"]
                  and t.sense_change["tick"]==m[3] and "C" not in raw(t.w) and l.locked==l.stocks[0]==0)
    emit_bounded(dict(kind="summary",result="E73_EMBODIED_SUBSTRATE_COMPLETE_PENDING_EXTERNAL_AUDIT",
                      positive=positive,actual_native_steps=t.native_calls,callbacks=t.callbacks,
                      fresh_receipts=t.receipts,actual_rays=t.ray_count,b_manifest_sense_change=t.sense_change,
                      final_roster=[o.id for o in t.w.objects],ledger=snapshot(l),ledger_sha256=ledger_hash(l)))
