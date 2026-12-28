"""E113: owner-originated actual retained H and paid-need wake in E105 Session."""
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
IDS=("A","B","C","D","E")
OWNERS=("A","B")
MATERIALS=IDS
CHANNELS=("N","E","S","W")
DIRS={"N":(0.,1.,0.),"E":(1.,0.,0.),"S":(0.,-1.,0.),"W":(-1.,0.,0.)}
COMMANDS={"H":ZERO,"COLLECT_ONE":ZERO,**{k:tuple(2*x for x in v) for k,v in DIRS.items()}}
RAY_RANGE=64*Q
EPS=1e-5
OFFSETS=(-8,0,8)
CAP=2
INITIAL_RESERVES=(2,2)
INITIAL_STOCK=(0,0,1,3,4)
INITIAL_LOCKED=(1,1)
CADENCE=4
HORIZON=24
RAW_CAP=448976
ROW_CAP=8192
PRE_BOUND=8192
RETURN_BOUND=8192
OWNER_BOUND=3072
STEP_BOUND=22528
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
    coords=((0,-20),(-20,0),(0,0),(0,-44),(-44,0))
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
    locked:tuple
    spent:int
    retired:tuple
    paid:tuple
    missed:tuple
    released:tuple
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
    assert len(l.reserves)==len(l.locked)==len(l.retired)==2 and len(l.stocks)==5
    assert all(type(x) is int and x>=0 for x in (*l.reserves,*l.locked,*l.stocks,l.spent))
    assert all(r<=CAP for r in l.reserves)
    assert sum(l.reserves)+sum(l.stocks)+sum(l.locked)+l.spent==14
    assert len(l.paid)==l.spent and len(set(l.paid))==len(l.paid) and len(set(l.missed))==len(l.missed)
    assert len({r[0] for r in l.resolved})==len(l.resolved)
    assert all(len(sid)==64 and o in OWNERS and m in MATERIALS and
               outcome in ("GRANTED","CONTENDED","TERMINAL_DUE_SUPPRESSED","SOURCE_CHANGED_DURING_NATIVE","RESERVE_FULL")
               and 1<=t<=l.tick for sid,o,m,outcome,t in l.resolved)
    for i,o in enumerate(OWNERS):
        terminal=l.retired[i]
        dues=tuple(range(CADENCE,(l.tick if terminal is None else terminal)+1,CADENCE))
        paid=tuple(t for owner,t in l.paid if owner==o)
        missed=tuple(t for owner,t in l.missed if owner==o)
        released=tuple(t for owner,t in l.released if owner==o)
        grants=tuple(t for sid,owner,m,outcome,t in l.resolved if owner==o and outcome=="GRANTED")
        if terminal is None:
            assert paid==dues and not missed and not released and l.stocks[i]==0
        else:
            assert terminal in range(CADENCE,l.tick+1,CADENCE)
            assert paid==dues[:-1] and missed==(terminal,) and l.reserves[i]==0
            assert all(t<terminal for t in grants)
            assert released==tuple(range(terminal+1,min(l.tick,terminal+INITIAL_LOCKED[i])+1))
        assert l.reserves[i]==INITIAL_RESERVES[i]+len(grants)-len(paid)
        assert l.locked[i]+len(released)==INITIAL_LOCKED[i]
    for i,m in enumerate(MATERIALS):
        releases=sum(o==m for o,t in l.released)
        debits=sum(r[2]==m and r[3]=="GRANTED" for r in l.resolved)
        assert l.stocks[i]+debits==INITIAL_STOCK[i]+releases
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
            material_role=candidate is not None and (candidate not in OWNERS or not roles[OWNERS.index(candidate)])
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

class RestIntent(NamedTuple):
    owner:str
    source_tick:int
    own_sha256:str
    action:str
    reason:str


def owner_decide(p):
    # Genuine owner-private call; the scheduler never originates this intent.
    choice=select(p)
    intent=None
    if choice.action=="H" and choice.reason=="FULL" and p.alive and p.reserve==p.cap and unpack(p.pv)[3:]==ZERO:
        intent=RestIntent(p.owner,p.tick,h(own_data(p)),"H","FULL_STATIONARY")
    return choice,intent


def require_zero_track(track):
    owner,start,motion=track
    assert owner in OWNERS and type(start) in (float,int) and len(motion)==1
    frame=motion[0]
    assert frame["time"]==0 and frame["targets"]=={} and tuple(frame["velocity"])==ZERO


def track_for(w,i):
    (track,)=tracks(w,tuple(j==i for j in range(2)))
    return track


def monitor_rest(p,lease,track):
    # Only actual current own source and previously accepted own track.
    assert p.alive and p.reserve==p.cap==CAP and unpack(p.pv)[3:]==ZERO and p.previous=="H"
    assert lease["lease_id"]==h(lease["source"])
    src=lease["source"]
    assert src["owner"]==p.owner and src["accepted_tick"]<=p.tick
    assert h(track)==src["track_sha256"] and canon(track)==canon(src["track"])
    require_zero_track(track)


def rest_wake(lease,p,world_sha,ledger_sha,due):
    assert p.alive and p.reserve==CAP-1 and p.maintenance=="PAID" and unpack(p.pv)[3:]==ZERO
    assert due==(p.owner,"PAID",CAP,CAP-1,1)
    body=dict(kind="WAKE_PAID",lease_id=lease["lease_id"],owner=p.owner,tick=p.tick,
              world_sha256=world_sha,ledger_sha256=ledger_sha,own_sha256=h(own_data(p)),due_sha256=h(due))
    return dict(body,event_sha256=h(body))


def settle_rest(w,l,own,choices,intents,committed,new_l,fresh,leases,due_events):
    # Stage only after genuine native/ledger settlement and the single fresh
    # projection; caller commits lease state only after all row checks.
    new_leases=list(leases);events=[]
    for i,p in enumerate(fresh):
        old=leases[i];intent=intents[i]
        if p is None:
            assert old is None and intent is None
            continue
        due=next((e for e in due_events if e[0]==p.owner),None)
        if intent is not None:
            assert old is None and choices[i]==Choice("H",None,"FULL")
            prior=own[i]
            assert intent==RestIntent(prior.owner,prior.tick,h(own_data(prior)),"H","FULL_STATIONARY")
            assert prior.alive and prior.reserve==prior.cap==CAP and unpack(prior.pv)[3:]==ZERO
            track=track_for(committed,i);require_zero_track(track)
            assert track[1]==l.tick*DT and unpack(p.pv)[3:]==ZERO
            src=dict(schema="E113-rest-lease-v1",owner=prior.owner,source_tick=l.tick,
                source_world_sha256=whash(w),source_ledger_sha256=ledger_hash(l),
                source_own_sha256=h(own_data(prior)),intent_sha256=h(intent._asdict()),
                action="H",accepted_tick=p.tick,track=track,track_sha256=h(track),
                return_world_sha256=whash(committed),return_ledger_sha256=ledger_hash(new_l),
                return_own_sha256=h(own_data(p)),phase="COHERENT_H_RETURN")
            lease=dict(source=src,lease_id=h(src))
            events.append(dict(kind="REST_ACCEPTED",lease=lease))
            if p.alive and p.reserve==CAP:
                assert p.maintenance=="NOT_DUE" and due is None
                new_leases[i]=lease
            else:
                # Genuine same-cut paid need: accepted entry, immediate wake,
                # no retained slot or fabricated future rest.
                events.append(rest_wake(lease,p,whash(committed),ledger_hash(new_l),due))
                new_leases[i]=None
        elif old is not None:
            assert choices[i] is None
            if not p.alive:
                assert p.maintenance=="MISSED_TERMINAL" and due is not None and due[1]=="MISSED_TERMINAL"
                body=dict(kind="REST_TERMINAL_CLEAR",lease_id=old["lease_id"],owner=p.owner,tick=p.tick,
                          world_sha256=whash(committed),ledger_sha256=ledger_hash(new_l),
                          own_sha256=h(own_data(p)),due_sha256=h(due))
                events.append(dict(body,event_sha256=h(body)))
                new_leases[i]=None
            else:
                track=track_for(committed,i)
                assert canon(track)==canon(old["source"]["track"]) and unpack(p.pv)[3:]==ZERO
                if p.reserve==CAP:
                    assert p.maintenance=="NOT_DUE" and due is None
                    monitor_rest(p,old,track)
                else:
                    events.append(rest_wake(old,p,whash(committed),ledger_hash(new_l),due))
                    new_leases[i]=None
    return tuple(new_leases),events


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

class Session:
    """One bounded actual coherent native world; no future actions in status()."""
    def __init__(self):
        self.w=make_world()
        self.physics=ReferencePhysics()
        self.tick=self.native_calls=self.callbacks=self.receipts=self.ray_count=0
        self.terminal_receipts=0
        self.leases=(None,None)
        self.track_writes=self.ordinary_acks=self.passive_observations=0
        self.rest_entries=self.rest_wakes=self.retained_slots=0
        self.action_counts={}
        self.outcome_counts={}
        self.role_patches=[]
        self.terminal_raw={}
        self.initial_passive=raw(self.w)[2:]
        self.l=Ledger(0,whash(self.w),INITIAL_RESERVES,INITIAL_STOCK,INITIAL_LOCKED,0,
                      (None,None),(),(),(),())
        admit(self.w,(True,True))
        snapshot(self.l)
        self.rays=actual_rays(self.w,(True,True))
        self.ray_count=24
        self.local=reach(self.w,self.rays,(True,True))
        self.own=tuple(packet(self.w,self.l,self.rays,self.local,i,"INIT","NONE","NONE") for i in range(2))
        emit_bounded(dict(kind="mount",tick=0,world=value(self.w),raw=raw(self.w),
                          world_sha256=whash(self.w),ledger=snapshot(self.l),ledger_sha256=ledger_hash(self.l),
                          own_sha256=[h(own_data(p)) for p in self.own],geometry_gaps=geometry_gaps(self.w)))
        for i in range(2):
            emit_bounded(self.owner_row(0,i,self.own[i],self.rays[i],self.local[i],self.local[i]),owner=OWNERS[i])

    @staticmethod
    def owner_row(tick,i,p,rays,native_local,committed_local,delivery="INIT",lease_id=None):
        kind="owner_observation" if delivery=="PASSIVE_OBSERVATION" else "owner_receipt"
        return dict(kind=kind,tick=tick,owner=OWNERS[i],own_sha256=h(own_data(p)),
                    own=receipt_data(p),rays=rays,native_reach=native_local,committed_reach=committed_local,
                    delivery=delivery,retained_lease_id=lease_id)

    def read_guard(self):
        return (self.tick,self.native_calls,self.callbacks,self.receipts,self.ray_count,self.terminal_receipts,
                whash(self.w),ledger_hash(self.l),tuple(h(own_data(p)) for p in self.own),self.rest_guard())

    def rest_guard(self):
        return (tuple(None if lease is None else (lease["lease_id"],h(lease["source"])) for lease in self.leases),
                self.track_writes,self.ordinary_acks,self.passive_observations,
                self.rest_entries,self.rest_wakes,self.retained_slots)

    def phase(self):
        # Source-qualified scheduler only: current admitted world/ledger, not
        # expected prefix hashes, actor input, harness cap, or root label.
        l,w=self.l,self.w
        active=tuple(alive(l,i) for i in range(2))
        admit(w,active)
        snapshot(l)
        assert self.tick==self.native_calls==l.tick and l.world_sha256==whash(w)
        assert all(raw(w)[i]==pv for i,pv in self.terminal_raw.items())
        pending=tuple((OWNERS[i],l.retired[i],l.locked[i]) for i in range(2)
                      if l.retired[i] is not None and l.locked[i]>0)
        # The exact E70 world family has no other scheduled work: admission
        # excludes inactive motion/agents, motors/joints, gravity and ground;
        # require every retained body actually at rest before declaring idle.
        inert=not any(active) and all(o.velocity==ZERO and o.angular_velocity==ZERO
                                     and o.agent is None and not o.motion for o in w.objects)
        if self.tick==HORIZON:
            reason="HORIZON_PENDING" if pending else "HORIZON"
        elif any(active):
            reason="ACTIVE"
        elif pending:
            reason="NO_LIVE_PENDING"
        elif inert:
            reason="WORLD_IDLE"
        else:
            reason="NO_LIVE_UNRESOLVED"
        return active,pending,inert,reason

    def status(self):
        # No sensing or actor calls; read immutable coherent identifiers/counters.
        before=self.read_guard()
        active,pending,inert,reason=self.phase()
        row=dict(kind="status",tick=self.tick,active=active,world_sha256=before[6],ledger_sha256=before[7],
                 own_sha256=before[8],native_calls=self.native_calls,callbacks=self.callbacks,
                 receipts=self.receipts,ray_count=self.ray_count,terminal_receipts=self.terminal_receipts,
                 rest_guard=before[9],reason=reason,pending=pending,inert=inert,
                 due_on_next_cut=pending if self.tick<HORIZON else (),
                 balances=[self.l.reserves,self.l.stocks,self.l.locked,self.l.spent,self.l.retired])
        assert self.read_guard()==before
        row["read_only"]=True
        emit_bounded(row)
        return row["reason"]

    def advance(self,budget):
        assert budget in (1,4,8)
        start=self.tick
        if budget in (4,8):
            # Original live advance behavior, final prerequisite chunk capped at
            # four by the driver so unexpected survival cannot exceed prereg.
            while self.tick<min(start+budget,HORIZON) and any(alive(self.l,i) for i in range(2)):
                self.step()
        else:
            # Frozen single pending cut / idle probe. No special tick or outer
            # cap; phase() admits actual current retired obligations and inert state.
            before=self.read_guard()
            active,pending,inert,reason=self.phase()
            assert self.read_guard()==before and not any(active)
            if reason=="NO_LIVE_PENDING":
                assert pending and self.tick<HORIZON
                self.step()
            else:
                assert reason in ("WORLD_IDLE","HORIZON","HORIZON_PENDING","NO_LIVE_UNRESOLVED")
                assert self.read_guard()==before
        return self.tick-start

    def invalid(self,native,req,before,reason):
        emit(dict(kind="invalid_native_return",tick=self.native_calls,source_sha256=before,
                  request_sha256=req,native_return_sha256=whash(native),raw=raw(native),
                  old_ledger_sha256=ledger_hash(self.l),no_coherent_commit=True,reason=reason),RETURN_BOUND)
        stop("INVALID_RETURN",actual_native_calls=self.native_calls,last_committed_tick=self.tick)

    def step(self):
        assert self.tick==self.native_calls==self.l.tick<HORIZON
        w,l,own=self.w,self.l,self.own
        active=tuple(alive(l,i) for i in range(2))
        admit(w,active)
        snapshot(l)
        assert l.world_sha256==whash(w)
        assert self.local==reach(w,self.rays,active)
        for i,p in enumerate(own):
            if active[i]:
                assert p==packet(w,l,self.rays,self.local,i,p.previous,p.maintenance,p.grant)
            else:
                assert raw(w)[i]==self.terminal_raw[i]
        before=whash(w)
        # Reserve full bounded pre/return/all owner rows before any native call.
        reserve(STEP_BOUND,tick=self.tick+1)
        # No invocation for retained physical-live owner. Validate all
        # existing lease sources before genuinely invoking ordinary owners.
        rest_before=self.rest_guard()
        lease_before=rest_before[0]
        retained=[]
        for i,p in enumerate(own):
            lease=self.leases[i]
            if lease is not None:
                assert active[i]
                monitor_rest(p,lease,track_for(w,i))
                retained.append(dict(owner=p.owner,lease_id=lease["lease_id"],
                    track_sha256=lease["source"]["track_sha256"],source_tick=l.tick,
                    world_sha256=before,ledger_sha256=ledger_hash(l),own_sha256=h(own_data(p))))
        decisions=tuple(owner_decide(p) if active[i] and self.leases[i] is None else (None,None)
                        for i,p in enumerate(own))
        choices=tuple(c for c,_ in decisions)
        intents=tuple(intent for _,intent in decisions)
        assert sum(c is not None for c in choices)+len(retained)==sum(active)
        proposals=tuple(source(l,own[i],c.direction) if c is not None and c.action=="COLLECT_ONE" else None
                        for i,c in enumerate(choices))
        try:
            for i,p in enumerate(proposals):
                if p:check_claim(p,l,own[i],self.local)
        except AssertionError:
            stop("INVALID_PRECOMMIT_SOURCE",tick=self.tick+1,source_sha256=before,ledger_sha256=ledger_hash(l),
                 claims=[p._asdict() if p else None for p in proposals])
        assert self.l is l and self.own is own and whash(w)==before
        request=w.model_copy(deep=True)
        for i,c in enumerate(choices):
            if c:
                assert active[i]
                request.objects[i].motion=[Keyframe(time=0,velocity=COMMANDS[c.action])]
                request.objects[i].motion_start=self.tick*DT
        a,b=value(w),value(request)
        for i,c in enumerate(choices):
            if c is not None:
                for k in ("motion","motion_start"):a["objects"][i][k]=b["objects"][i][k]
        assert a==b and raw(w)==raw(request)
        req=whash(request)
        pre=dict(kind="precommit",tick=self.tick+1,source_sha256=before,request_sha256=req,
                 old_ledger_sha256=ledger_hash(l),active=active,time_hex=float(self.tick*DT).hex(),
                 own_sha256=[h(own_data(p)) if active[i] else None for i,p in enumerate(own)],
                 choices=[c._asdict() if c else None for c in choices],
                 claims=[p._asdict() if p else None for p in proposals],
                 accepted_tracks=tracks(request,active),
                 new_track_owners=[OWNERS[i] for i,c in enumerate(choices) if c is not None],
                 rest_intents=[x._asdict() if x else None for x in intents],retained=retained,rest_guard=rest_before)
        assert len(canon(pre))+1<=PRE_BOUND
        emit(pre,PRE_BOUND)
        invoked=sum(c is not None for c in choices)
        self.callbacks+=invoked
        self.track_writes+=invoked
        self.native_calls+=1
        native=self.physics.step(request,self.tick*DT)
        try:
            ret,owner_rows,committed,new_l,fresh,post_rays,post_local,terminals,new_leases,rest_events=self.adjudicate(
                w,l,own,active,before,choices,proposals,request,req,native,intents)
            assert len(canon(ret))+1<=RETURN_BOUND
            assert all(len(canon(row))+1<=OWNER_BOUND for row in owner_rows)
            assert self.rest_guard()[0]==lease_before
        except (AssertionError,ValueError,TypeError,KeyError,IndexError) as e:
            self.invalid(native,req,before,type(e).__name__+":"+str(e)[:160])
        # Coherent actual return and account committed once, after all trace bounds.
        self.w,self.l,self.tick=committed,new_l,self.native_calls
        self.own,self.rays,self.local=fresh,post_rays,post_local
        self.leases=new_leases
        self.ordinary_acks+=invoked
        self.passive_observations+=len(retained)
        self.retained_slots+=len(retained)
        self.rest_entries+=sum(e["kind"]=="REST_ACCEPTED" for e in rest_events)
        self.rest_wakes+=sum(e["kind"]=="WAKE_PAID" for e in rest_events)
        self.receipts+=sum(p is not None for p in fresh)
        self.ray_count+=12*sum(active)
        self.terminal_receipts+=len(terminals)
        for i in terminals:self.terminal_raw[i]=raw(committed)[i]
        if ret["role_patch"]:self.role_patches.extend(ret["role_patch"])
        for i,c in enumerate(choices):
            if c:self.action_counts[c.reason]=self.action_counts.get(c.reason,0)+1
        for e in ret["grant_events"]:
            k=e[3]
            self.outcome_counts[k]=self.outcome_counts.get(k,0)+1
        emit(ret,RETURN_BOUND)
        for row in owner_rows:emit(row,OWNER_BOUND)

    def adjudicate(self,w,l,own,active,before,choices,proposals,request,req,native,intents):
        native_sha=whash(native)
        admit(native,active)
        clears=[]
        unimpeded=[]
        for i,c in enumerate(choices):
            old,new=w.objects[i],native.objects[i]
            v=ZERO if c is None else COMMANDS[c.action]
            expected=tuple(old.position[j]+v[j]*DT for j in range(3))
            unimpeded.append(new.position==expected and new.velocity==v)
            clears.append(tuple(float(swept_gap(old,new,w.objects[k],native.objects[k])).hex()
                                for k in range(len(IDS)) if k!=i))
        checks=dict(native_source=native is not w and native is not request and whash(w)==before
                    and whash(request)==req and equal_except_pv(request,native),
                    owners_unimpeded=all(unimpeded),
                    owners_swept_clear=all(float.fromhex(v)>0 for band in clears for v in band),
                    passive_unchanged=raw(native)[2:]==self.initial_passive,
                    retired_unchanged=all(raw(native)[i]==pv for i,pv in self.terminal_raw.items()),
                    old_ledger_unchanged=self.l is l,
                    pair_positive=all(float.fromhex(g)>0 for g in geometry_gaps(native)))
        if not all(checks.values()):raise ValueError("PHYSICAL_CHECK:"+str(checks))
        post_rays=actual_rays(native,active)
        native_local=reach(native,post_rays,active)
        revalidated=[]
        for i,p in enumerate(proposals):
            if p is None:
                revalidated.append(None)
                continue
            check_claim(p,l,own[i],self.local)
            j=CHANNELS.index(p.direction)
            gate=native_local[i][j]
            revalidated.append(bool(gate[-1] and gate[0]==p.material and raw(w)[i]==raw(native)[i]
                                    and raw(w)[IDS.index(p.material)]==raw(native)[IDS.index(p.material)]))
        next_tick=self.tick+1
        reserves=list(l.reserves)
        stocks=list(l.stocks)
        locked=list(l.locked)
        retired=list(l.retired)
        spent=l.spent
        paid=list(l.paid)
        missed=list(l.missed)
        released=list(l.released)
        resolved=list(l.resolved)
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
        # All due results before any stock changes.
        grant_events=[]
        for i,p in enumerate(proposals):
            if not p:continue
            k=IDS.index(p.material)
            old_stock,old_reserve=stocks[k],reserves[i]
            debit=0
            if retired[i] is not None:outcome="TERMINAL_DUE_SUPPRESSED"
            elif not revalidated[i]:outcome="SOURCE_CHANGED_DURING_NATIVE"
            elif reserves[i]>=CAP:outcome="RESERVE_FULL"
            elif stocks[k]==0:
                assert l.stocks[k]>0 and any(e[2]==p.material and e[3]=="GRANTED" for e in grant_events)
                outcome="CONTENDED"
            else:
                assert l.stocks[k]>0 and stocks[k]>0
                stocks[k]-=1
                reserves[i]+=1
                debit=1
                outcome="GRANTED"
            grants[i]=outcome
            resolved.append((p.source_id,p.owner,p.material,outcome,next_tick))
            grant_events.append((p.source_id,p.owner,p.material,outcome,revalidated[i],old_stock,stocks[k],
                                 old_reserve,reserves[i],debit,debit))
        committed,role_patch=retire_roles(native,terminals)
        committed_roles=tuple(t is None for t in retired)
        admit(committed,committed_roles)
        assert raw(native)==raw(committed)
        release_events=[]
        for i in range(2):
            if l.retired[i] is not None and locked[i]>0:
                old_locked,old_stock=locked[i],stocks[i]
                locked[i]-=1
                stocks[i]+=1
                released.append((OWNERS[i],next_tick))
                release_events.append((OWNERS[i],l.retired[i],old_locked,locked[i],old_stock,stocks[i]))
        after=whash(committed)
        new_l=Ledger(next_tick,after,tuple(reserves),tuple(stocks),tuple(locked),spent,tuple(retired),
                     tuple(paid),tuple(missed),tuple(released),tuple(resolved))
        snapshot(new_l)
        post_local=reach(committed,post_rays,committed_roles)
        fresh=tuple(packet(committed,new_l,post_rays,post_local,i,c.action if c is not None else "H",maintenance[i],grants[i])
                    if active[i] else None for i,c in enumerate(choices))
        new_leases,rest_events=settle_rest(w,l,own,choices,intents,committed,new_l,fresh,self.leases,due_events)
        ret=dict(kind="return",tick=next_tick,source_sha256=before,request_sha256=req,
                 native_return_sha256=native_sha,committed_world_sha256=after,raw=raw(native),
                 role_patch=role_patch,role_patch_sha256=h(role_patch),active_at_start=active,
                 geometry_gaps=geometry_gaps(native),swept_gap_hex=clears,checks=checks,
                 old_ledger_sha256=ledger_hash(l),ledger_sha256=ledger_hash(new_l),
                 balances=[new_l.reserves,new_l.stocks,new_l.locked,new_l.spent,new_l.retired],
                 due_events=due_events,grant_events=grant_events,release_events=release_events,
                 rest_events=rest_events,lease_ids=[None if lease is None else lease["lease_id"] for lease in new_leases],
                 own_sha256=[h(own_data(p)) if p else None for p in fresh])
        owner_rows=[self.owner_row(next_tick,i,p,post_rays[i],native_local[i],post_local[i],
                        "PASSIVE_OBSERVATION" if choices[i] is None else "ACTIVE_ACK",
                        self.leases[i]["lease_id"] if choices[i] is None else None)
                    for i,p in enumerate(fresh) if p is not None]
        return ret,owner_rows,committed,new_l,fresh,post_rays,post_local,terminals,new_leases,rest_events

def run():
    emit_bounded(dict(kind="law",q_hex=Q.hex(),dt_hex=DT.hex(),raw_order=IDS,
                      owner_pv_binding=dict(zip(OWNERS,range(2),strict=True)),material_order=MATERIALS,
                      ray_channel_order=CHANNELS,ray_offsets_q=OFFSETS,ray_range_q=64,
                      ray_entry=["distance_hex_or_NO_RETURN","nearest_ids"],reach_entry=[
                      "center_unique_candidate_or_null","owner_rest","material_role","material_rest",
                      "distance_ok","signed_gap_hex_or_null","eligible"],
                      initial_reserves=INITIAL_RESERVES,initial_stock=INITIAL_STOCK,initial_locked=INITIAL_LOCKED,
                      cap=CAP,due_every=CADENCE,max_native_steps=HORIZON,max_actual_batch_steps=13,
                      rest_scope="owner_decide actual H FULL stationary request; accepted track retained; actual paid wake",
                      active_vs_passive="no Choice/select/new track/ordinary ACK while retained; native and own projection continue",
                      swept_gap_order=[[name for j,name in enumerate(IDS) if j!=i] for i in range(2)],
                      geometry_pair_order=[(IDS[i],IDS[j]) for i,j in PAIR_ORDER],
                      precommit_source="PRIOR_COMMITTED_WORLD_LEDGER_AND_RECEIPT",
                      receipt_pv="REJOIN_EXACT_RAW_ROW_BY_OWNER_PV_BINDING",
                      ledger_delta_law="Ledger NamedTuple fields from mount; tick/world/balances replace, due_events append paid/missed(owner,tick), grant_events append resolved(source_id,owner,material,outcome,tick), release_events append released(material,tick); source full precommit claim; old and new snapshot hash",
                      balances_order=["reserves","stocks","locked","spent","retired"],
                      due_event_order=["owner","outcome","reserve_before","reserve_after","debit"],
                      grant_event_order=["source_id","owner","material","outcome","physical_revalidated",
                                         "stock_before","stock_after","reserve_after_due_before_grant","reserve_after_grant","debit","credit"],
                      release_event_order=["material","prior_retired_tick","locked_before","locked_after","stock_before","stock_after"]))
    session=Session()
    reason=None
    interrupted=False
    for _ in range(3):
        if not all(alive(session.l,i) for i in range(2)):
            interrupted=True
            break
        advanced=session.advance(4)
        reason=session.status()
        if advanced!=4 or not all(alive(session.l,i) for i in range(2)) or reason!="ACTIVE":
            interrupted=True
            break
    if not interrupted and session.tick==12 and all(alive(session.l,i) for i in range(2)):
        # Exactly one additional live cut, no idle/ownerless advance and no P14.
        session.step()
        reason=session.status()
    guard=session.read_guard()
    l=session.l
    active=tuple(alive(l,i) for i in range(2))
    coherent=bool(session.tick==session.native_calls==l.tick and 0<session.tick<=13
                  and l.world_sha256==whash(session.w) and session.receipts==session.ordinary_acks+session.passive_observations
                  and session.callbacks==session.track_writes==session.ordinary_acks and session.read_guard()==guard)
    bounded_live=bool(coherent and session.tick==13 and not interrupted and all(active) and reason=="ACTIVE" and HORIZON>session.tick)
    expected_paid=tuple((o,t) for t in (4,8,12) for o in OWNERS)
    expected_claims=(("A","C","GRANTED",5),("B","C","CONTENDED",5),("B","E","GRANTED",8),("B","E","GRANTED",9),
                     ("A","D","GRANTED",11),("A","D","GRANTED",13),("B","E","GRANTED",13))
    expected_actions=dict(FULL=5,LOCAL_AVAILABLE=7,FINITE_CLEAR_CENTER=2,BRAKE_DIRECTION_CHANGE=2)
    final_pose=tuple((o.position,o.velocity) for o in session.w.objects[:2])
    expected_pose=(((0.,-24*Q,1.),ZERO),((-24*Q,0.,1.),ZERO))
    hand_gate=bool(bounded_live and guard[:6]==(13,13,16,26,336,0)
                   and session.rest_guard()==((None,None),16,16,10,5,5,10)
                   and (l.reserves,l.stocks,l.locked,l.spent,l.retired)==((2,2),(0,0,0,1,1),(1,1),6,(None,None))
                   and l.paid==expected_paid and not l.missed and not l.released
                   and tuple(r[1:] for r in l.resolved)==expected_claims
                   and session.action_counts==expected_actions and session.outcome_counts==dict(GRANTED=6,CONTENDED=1)
                   and final_pose==expected_pose and not session.role_patches and not session.terminal_raw
                   and raw(session.w)[2:]==session.initial_passive and session.read_guard()==guard)
    emit_bounded(dict(kind="summary",result="E113_OWNER_DRIVEN_REST_WAKE_RESULT_PENDING_EXTERNAL_AUDIT",
                      reason=reason,stop_reason="RIGHT_CENSORED_ACTIVE" if bounded_live else "INCOMPLETE",
                      active=active,coherent_prefix=coherent,hand_final_gate=hand_gate,
                      actual_native_steps=session.native_calls,actual_selects=session.callbacks,
                      track_writes=session.track_writes,ordinary_acks=session.ordinary_acks,
                      passive_observations=session.passive_observations,retained_slots=session.retained_slots,
                      rest_entries=session.rest_entries,rest_wakes=session.rest_wakes,
                      fresh_owner_projections=session.receipts,terminal_receipts=session.terminal_receipts,actual_rays=session.ray_count,
                      action_branch_counts=session.action_counts,grant_outcome_counts=session.outcome_counts,
                      paid=len(l.paid),missed=len(l.missed),releases=len(l.released),resolved=len(l.resolved),
                      final_pose=final_pose,final_ledger=snapshot(l),final_ledger_sha256=ledger_hash(l),
                      scope="actual owner-origin rest/retention/paid wake; all projections continue; no sleep, watts or efficacy claim"))
