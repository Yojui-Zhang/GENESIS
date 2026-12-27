"""E71 actual active side sensing and opportunity cost."""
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
IDS=("A","E","D")
OWNERS=("A",)
MATERIALS=IDS
CHANNELS=("N","E","S","W")
DIRS={"N":(0.,1.,0.),"E":(1.,0.,0.),"S":(0.,-1.,0.),"W":(-1.,0.,0.)}
COMMANDS={"H":ZERO,"COLLECT_ONE":ZERO,**{k:tuple(2*x for x in v) for k,v in DIRS.items()}}
RAY_RANGE=64*Q
EPS=1e-5
OFFSETS=(-8,0,8)
CAP=2
INITIAL_RESERVES=(1,)
CASES=(("SIDE","P",(0,1,0)),("SIDE","C",(0,1,0)),("FORWARD","P",(0,0,1)),("FORWARD","C",(0,0,1)))
CADENCE=4
HORIZON=8
RAW_CAP=448976
ROW_CAP=8192
PRE_BOUND=2048
RETURN_BOUND=4096
OWNER_BOUND=2048
STEP_BOUND=8192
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


def make_world():
    coords=((0,0),(20,10),(0,40))
    return World(definitions={"box":Definition(parts=[Part(id="body",primitive="box",half=HALF)])},
        objects=[Object(id=name,kind="box",position=(x*Q,y*Q,1.),velocity=ZERO,
                        mass=1,restitution=0,dynamic=True,drive_acceleration=64,
                        agent=AgentState(mode="idle") if i==0 else None)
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
    assert len(roles)==1
    for i,o in enumerate(w.objects):
        assert o.kind=="box" and o.dynamic and o.mass==1 and o.restitution==0
        assert o.position[2]==1 and o.velocity[2]==0 and o.scale==(1.,)*3
        assert o.rotation==o.angular_velocity==ZERO and not o.motion_loop and not o.motors
        assert o.drive_acceleration==64 and not o.part_materials and not o.morph_weights
        assert all(math.isfinite(float(v)) for v in (*o.position,*o.velocity))
        assert all(abs(float(v))<=2 for v in (*o.position[:2],*o.velocity[:2]))
        if i==0 and roles[i]:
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
    initial_stock:tuple
    spent:int
    retired:tuple
    paid:tuple
    missed:tuple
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
    assert l.initial_stock in ((0,1,0),(0,0,1))
    assert len(l.reserves)==len(l.retired)==1 and len(l.stocks)==3
    assert all(type(x) is int and x>=0 for x in (*l.reserves,*l.stocks,l.spent))
    assert l.reserves[0]<=CAP and sum(l.reserves)+sum(l.stocks)+l.spent==2
    assert len(l.paid)==l.spent and len(set(l.paid))==len(l.paid) and len(set(l.missed))==len(l.missed)
    assert len({r[0] for r in l.resolved})==len(l.resolved)
    assert all(len(sid)==64 and o=="A" and m in ("E","D") and
               outcome in ("GRANTED","TERMINAL_DUE_SUPPRESSED","SOURCE_CHANGED_DURING_NATIVE","RESERVE_FULL")
               and 1<=t<=l.tick for sid,o,m,outcome,t in l.resolved)
    terminal=l.retired[0]
    dues=tuple(range(CADENCE,(l.tick if terminal is None else terminal)+1,CADENCE))
    paid=tuple(t for owner,t in l.paid if owner=="A")
    missed=tuple(t for owner,t in l.missed if owner=="A")
    grants=tuple(t for sid,owner,m,outcome,t in l.resolved if owner=="A" and outcome=="GRANTED")
    if terminal is None:assert paid==dues and not missed
    else:
        assert terminal in range(CADENCE,l.tick+1,CADENCE)
        assert paid==dues[:-1] and missed==(terminal,) and l.reserves[0]==0
        assert all(t<terminal for t in grants)
    assert l.reserves[0]==INITIAL_RESERVES[0]+len(grants)-len(paid)
    for i,m in enumerate(MATERIALS):
        assert l.stocks[i]+sum(r[2]==m and r[3]=="GRANTED" for r in l.resolved)==l.initial_stock[i]
    return l._asdict()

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
            material_role=candidate in ("E","D")
            dist_ok=reading!="NO_RETURN" and 8*Q<float.fromhex(reading)<=12*Q
            gap=None
            rest=False
            if candidate is not None:
                target=w.objects[IDS.index(candidate)]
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
        stock=l.stocks[IDS.index(m)] if m is not None else None
        status="UNAVAILABLE" if m is None else "AVAILABLE" if stock else "EMPTY"
        channels.append(Channel(direction,tuple(b[0] for b in band),m,stock,status))
    return Own(OWNERS[i],l.tick,raw(w)[i],alive(l,i),l.reserves[i],CAP,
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
    assert c.stock==l.stocks[IDS.index(c.material)]>0

def tracks(w,active):
    data=value(w)["objects"]
    return tuple((IDS[i],data[i]["motion_start"],data[i]["motion"]) for i in range(1) if active[i])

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


def close_center(c):
    r=c.rays[1]
    return r!="NO_RETURN" and 8*Q<float.fromhex(r)<=12*Q

def probe_select(p,previous,latch):
    """P: exact current direct rule, except one real new perpendicular close query."""
    assert len(latch)==4 and all(type(x) is bool for x in latch)
    near=tuple(close_center(c) for c in p.channels)
    next_latch=tuple(x and n for x,n in zip(latch,near,strict=True))
    direct=select(p)
    velocity=unpack(p.pv)[3:]
    if (previous is not None and velocity!=ZERO and p.reserve<CAP and not
            ((p.tick+1)%CADENCE==0 and p.reserve==0)):
        assert previous.owner==p.owner and previous.tick==p.tick-1
        direction,=tuple(d for d in CHANNELS if COMMANDS[d]==velocity)
        vector=DIRS[direction]
        for j,c in enumerate(p.channels):
            perpendicular=sum(x*y for x,y in zip(vector,DIRS[c.direction],strict=True))==0
            if perpendicular and near[j] and not close_center(previous.channels[j]) and not next_latch[j]:
                updated=list(next_latch)
                updated[j]=True
                return Choice("H",c.direction,"ACTIVE_NEW_PERPENDICULAR_QUERY"),tuple(updated)
    return direct,next_latch

class Trial:
    def __init__(self,root,arm,stocks):
        self.root,self.arm=root,arm
        self.case=root+"_"+arm
        self.w=make_world()
        self.physics=ReferencePhysics()
        self.tick=self.native_calls=self.callbacks=self.receipts=0
        self.initial_passive=raw(self.w)[1:]
        self.l=Ledger(0,whash(self.w),INITIAL_RESERVES,stocks,stocks,0,(None,),(),(),())
        admit(self.w,(True,))
        snapshot(self.l)
        self.rays=actual_rays(self.w,(True,))
        self.local=reach(self.w,self.rays,(True,))
        self.own=packet(self.w,self.l,self.rays,self.local,0,"INIT","NONE","NONE")
        self.previous=None
        self.latch=(False,)*4
        self.probes=[]
        self.actions=[]
        self.grants=[]
        self.prefix=[self.prefix_record()]
        emit_bounded(dict(kind="mount",case=self.case,tick=0,world=value(self.w),raw=raw(self.w),
                          world_sha256=whash(self.w),ledger=snapshot(self.l),ledger_sha256=ledger_hash(self.l),
                          own_sha256=h(own_data(self.own)),geometry_gaps=geometry_gaps(self.w)))
        row=self.owner_row(0,self.own,self.rays[0],self.local[0],self.local[0])
        assert len(canon(row))+1<=OWNER_BOUND
        emit_bounded(row)

    def prefix_record(self):
        return (raw(self.w),whash(self.w),canon(own_data(self.own)),canon(self.rays),canon(self.local))

    def owner_row(self,tick,p,rays,native_local,committed_local):
        return dict(kind="owner_receipt",case=self.case,tick=tick,owner="A",own_sha256=h(own_data(p)),
                    own=receipt_data(p),rays=rays,native_reach=native_local,committed_reach=committed_local)

    def invalid(self,native,req,before,reason):
        emit(dict(kind="invalid_native_return",case=self.case,tick=self.native_calls,source_sha256=before,
                  request_sha256=req,native_return_sha256=whash(native),raw=raw(native),
                  old_ledger=snapshot(self.l),old_ledger_sha256=ledger_hash(self.l),
                  no_coherent_commit=True,reason=reason),RETURN_BOUND)
        stop("INVALID_RETURN",case=self.case,actual_native_calls=self.native_calls,last_committed_tick=self.tick)

    def step(self):
        assert self.tick==self.native_calls==self.l.tick<HORIZON and alive(self.l,0)
        w,l,own=self.w,self.l,self.own
        admit(w,(True,))
        snapshot(l)
        assert l.world_sha256==whash(w)
        assert own==packet(w,l,self.rays,self.local,0,own.previous,own.maintenance,own.grant)
        before=whash(w)
        reserve(STEP_BOUND,case=self.case,tick=self.tick+1)
        if self.arm=="P":
            c,new_latch=probe_select(own,self.previous,self.latch)
            policy_state=dict(previous_own_sha256=h(own_data(self.previous)) if self.previous else None,
                              latch_before=self.latch,latch_after=new_latch)
        else:
            c,new_latch=select(own),self.latch
            policy_state=None
        claim=source(l,own,c.direction) if c.action=="COLLECT_ONE" else None
        try:
            if claim:check_claim(claim,l,own,self.local)
        except AssertionError:
            stop("INVALID_PRECOMMIT_SOURCE",case=self.case,tick=self.tick+1,claim=claim._asdict())
        assert self.l is l and self.own is own and whash(w)==before
        request=w.model_copy(deep=True)
        request.objects[0].motion=[Keyframe(time=0,velocity=COMMANDS[c.action])]
        request.objects[0].motion_start=self.tick*DT
        a,b=value(w),value(request)
        for k in ("motion","motion_start"):a["objects"][0][k]=b["objects"][0][k]
        assert a==b and raw(w)==raw(request)
        req=whash(request)
        pre=dict(kind="precommit",case=self.case,tick=self.tick+1,source_sha256=before,request_sha256=req,
                 old_ledger_sha256=ledger_hash(l),time_hex=float(self.tick*DT).hex(),
                 own_sha256=h(own_data(own)),choice=c._asdict(),policy_state=policy_state,
                 claim=claim._asdict() if claim else None,accepted_tracks=tracks(request,(True,)))
        assert len(canon(pre))+1<=PRE_BOUND
        emit(pre,PRE_BOUND)
        self.callbacks+=1
        self.native_calls+=1
        native=self.physics.step(request,self.tick*DT)
        try:
            ret,owner_row,committed,new_l,fresh,post_rays,post_local=self.adjudicate(
                w,l,own,before,c,claim,request,req,native)
            assert len(canon(ret))+1<=RETURN_BOUND and len(canon(owner_row))+1<=OWNER_BOUND
        except (AssertionError,ValueError,TypeError,KeyError,IndexError) as e:
            self.invalid(native,req,before,type(e).__name__+":"+str(e)[:160])
        self.w,self.l,self.tick=committed,new_l,self.native_calls
        self.previous,self.own=own,fresh
        self.rays,self.local=post_rays,post_local
        self.latch=new_latch
        self.receipts+=1
        self.actions.append(c.action)
        if c.reason=="ACTIVE_NEW_PERPENDICULAR_QUERY":
            channel=fresh.channels[CHANNELS.index(c.direction)]
            self.probes.append(dict(tick=self.tick,direction=c.direction,action=c.action,
                                    source_tick=own.tick,source_own_sha256=h(own_data(own)),
                                    fresh_own_sha256=h(own_data(fresh)),
                                    fresh_rest=unpack(fresh.pv)[3:]==ZERO,
                                    status=channel.status,material=channel.material,stock=channel.stock))
        if ret["grant_event"]:self.grants.append(ret["grant_event"])
        if self.tick==1:self.prefix.append(self.prefix_record())
        emit(ret,RETURN_BOUND)
        emit(owner_row,OWNER_BOUND)

    def adjudicate(self,w,l,own,before,c,claim,request,req,native):
        native_sha=whash(native)
        admit(native,(True,))
        old,new=w.objects[0],native.objects[0]
        v=COMMANDS[c.action]
        expected=tuple(old.position[j]+v[j]*DT for j in range(3))
        clears=tuple(float(swept_gap(old,new,w.objects[k],native.objects[k])).hex()
                     for k in range(1,len(IDS)))
        checks=dict(native_source=native is not w and native is not request and whash(w)==before
                    and whash(request)==req and equal_except_pv(request,native),
                    owner_unimpeded=new.position==expected and new.velocity==v,
                    swept_clear=all(float.fromhex(v)>0 for v in clears),
                    passive_unchanged=raw(native)[1:]==self.initial_passive,
                    old_ledger_unchanged=self.l is l,
                    pair_positive=all(float.fromhex(g)>0 for g in geometry_gaps(native)))
        if not all(checks.values()):raise ValueError("PHYSICAL_CHECK:"+str(checks))
        post_rays=actual_rays(native,(True,))
        native_local=reach(native,post_rays,(True,))
        revalidated=None
        if claim:
            check_claim(claim,l,own,self.local)
            gate=native_local[0][CHANNELS.index(claim.direction)]
            revalidated=bool(gate[-1] and gate[0]==claim.material and raw(w)[0]==raw(native)[0]
                             and raw(w)[IDS.index(claim.material)]==raw(native)[IDS.index(claim.material)])
        tick=self.tick+1
        reserve0=l.reserves[0]
        r=reserve0
        spent=l.spent
        retired=l.retired[0]
        paid=l.paid
        missed=l.missed
        resolved=l.resolved
        stocks=list(l.stocks)
        maintenance="NOT_DUE"
        if tick%CADENCE==0:
            if r>0:
                r-=1
                spent+=1
                paid=(*paid,("A",tick))
                maintenance="PAID"
            else:
                retired=tick
                missed=(*missed,("A",tick))
                maintenance="MISSED_TERMINAL"
        due_event=(maintenance,reserve0,r,int(maintenance=="PAID"))
        grant_event=None
        grant="NO_OWN_COLLECT"
        if claim:
            k=IDS.index(claim.material)
            old_stock,old_r=stocks[k],r
            debit=0
            if retired is not None:grant="TERMINAL_DUE_SUPPRESSED"
            elif not revalidated:grant="SOURCE_CHANGED_DURING_NATIVE"
            elif r>=CAP:grant="RESERVE_FULL"
            else:
                assert stocks[k]>0 and l.stocks[k]>0
                stocks[k]-=1
                r+=1
                debit=1
                grant="GRANTED"
            resolved=(*resolved,(claim.source_id,"A",claim.material,grant,tick))
            grant_event=(claim.source_id,claim.material,grant,revalidated,old_stock,stocks[k],old_r,r,debit,debit)
        committed,patch=retire_roles(native,(0,) if retired is not None else ())
        committed_roles=(retired is None,)
        admit(committed,committed_roles)
        assert raw(native)==raw(committed)
        after=whash(committed)
        new_l=Ledger(tick,after,(r,),tuple(stocks),l.initial_stock,spent,(retired,),paid,missed,resolved)
        snapshot(new_l)
        post_local=reach(committed,post_rays,committed_roles)
        fresh=packet(committed,new_l,post_rays,post_local,0,c.action,maintenance,grant)
        owner_row=self.owner_row(tick,fresh,post_rays[0],native_local[0],post_local[0])
        ret=dict(kind="return",case=self.case,tick=tick,source_sha256=before,request_sha256=req,
                 native_return_sha256=native_sha,committed_world_sha256=after,raw=raw(native),
                 role_patch=patch,role_patch_sha256=h(patch),geometry_gaps=geometry_gaps(native),
                 swept_gap_hex=clears,checks=checks,old_ledger_sha256=ledger_hash(l),
                 ledger=snapshot(new_l),ledger_sha256=ledger_hash(new_l),
                 due_event=due_event,grant_event=grant_event,own_sha256=h(own_data(fresh)))
        return ret,owner_row,committed,new_l,fresh,post_rays,post_local

def run():
    emit_bounded(dict(kind="law",q_hex=Q.hex(),dt_hex=DT.hex(),raw_order=IDS,
                      owner_pv_binding={"A":0},material_order=MATERIALS,ray_channel_order=CHANNELS,
                      ray_offsets_q=OFFSETS,ray_range_q=64,cap=CAP,due_every=4,max_native_steps=32,
                      ray_entry=["distance_hex_or_NO_RETURN","nearest_ids"],reach_entry=[
                      "center_unique_candidate_or_null","owner_rest","material_role","material_rest",
                      "distance_ok","signed_gap_hex_or_null","eligible"],
                      swept_gap_order=("E","D"),geometry_pair_order=[(IDS[i],IDS[j]) for i,j in PAIR_ORDER],
                      receipt_pv="REJOIN_EXACT_RAW_BY_OWNER_BINDING",
                      probe_state="P prior actual own receipt SHA and close-interval latch; C current-only",
                      due_event_order=["outcome","reserve_before","reserve_after","debit"],
                      grant_event_order=["source_id","material","outcome","physical_revalidated",
                                         "stock_before","stock_after","reserve_after_due_before_grant","reserve_after_grant","debit","credit"]))
    trials=[Trial(*c) for c in CASES]
    assert len({id(t.w) for t in trials})==len({id(t.physics) for t in trials})==4
    for t in trials:t.step()
    matched=all(t.prefix==trials[0].prefix and t.actions==trials[0].actions for t in trials)
    emit_bounded(dict(kind="prefix_gate",all_actual_t1_before_t2=all(t.tick==1 for t in trials),
                      exact_common_private_native_prefix=matched,actual_steps=sum(t.native_calls for t in trials)))
    if not matched:stop("INVALID_PREFIX_GATE")
    for t in trials:
        while t.tick<HORIZON and alive(t.l,0):t.step()
    ends=[dict(case=t.case,tick=t.tick,alive=alive(t.l,0),reserve=t.l.reserves[0],
               actual_steps=t.native_calls,actions=t.actions,probe_events=t.probes,grant_events=t.grants,
               ledger=snapshot(t.l),ledger_sha256=ledger_hash(t.l)) for t in trials]
    # No paper prediction as a transition assertion. Compare actual finite survival,
    # with reserve as transparent secondary outcome if both still alive.
    scores=[(alive(t.l,0),t.l.reserves[0] if alive(t.l,0) else 0) for t in trials]
    comparisons=[(scores[i]>scores[i+1],scores[i]>=scores[i+1]) for i in (0,2)]
    qualification=[]
    for p,c in zip(trials[::2],trials[1::2],strict=True):
        event=p.probes[0] if p.probes else None
        k=event["tick"]-1 if event else -1
        qualification.append(bool(event and event["source_tick"]==1 and event["tick"]==2 and
                                  k<len(c.actions) and
                                  p.actions[k]==event["action"]=="H" and c.actions[k]!="H" and
                                  event["fresh_rest"] and event["status"] in ("AVAILABLE","EMPTY") and
                                  event["material"] in ("E","D") and event["stock"] is not None))
    qualified=all(qualification)
    adopt=qualified and all(x[1] for x in comparisons) and any(x[0] for x in comparisons)
    emit_bounded(dict(kind="summary",result="E71_ACTIVE_SIDE_SENSING_COMPLETE_PENDING_EXTERNAL_AUDIT",
                      actual_steps=sum(t.native_calls for t in trials),callbacks=sum(t.callbacks for t in trials),
                      fresh_receipts=sum(t.receipts for t in trials),actual_probe_qualified=qualified,
                      per_root_probe_qualification=qualification,
                      comparisons=comparisons,verdict="CONDITIONAL_BOUNDED_ADOPTION" if adopt else "NO_UNIVERSAL_ADOPTION",
                      ends=ends))
