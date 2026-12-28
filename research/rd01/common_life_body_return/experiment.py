"""E126: common finite life-world with source-bound body return and E71 query."""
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
CHANNELS=("N","E","S","W")
DIRS={"N":(0.,1.,0.),"E":(1.,0.,0.),"S":(0.,-1.,0.),"W":(-1.,0.,0.)}
COMMANDS={"H":ZERO,"COLLECT_ONE":ZERO,"BIRTH_CONSENT":ZERO,**{k:tuple(2*x for x in v) for k,v in DIRS.items()}}
RAY_RANGE=64*Q
EPS=1e-5
OFFSETS=(-8,0,8)
CAP=4
CADENCE=4
HORIZON=24
BATCH_CAP=16
POP_CAP=3
MATERIALS=("L","R")
INITIAL_RESERVE_TOKENS=(("A0","A1","A2"),("B0","B1"))
INITIAL_LOCKED_TOKENS=(("LA0","LA1"),("LB0","LB1"))
INITIAL_AVAILABLE=(tuple("L"+str(i) for i in range(6)),tuple("R"+str(i) for i in range(3)))
TOKENS=tuple(v for seq in INITIAL_RESERVE_TOKENS+INITIAL_LOCKED_TOKENS+INITIAL_AVAILABLE for v in seq)
K_TOTAL=2
RAW_CAP=448976
ROW_CAP=8192
PRE_BOUND=4096
RETURN_BOUND=8192
OWNER_BOUND=4096
STEP_BOUND=24576
FINAL_RESERVE=8192
META_CAP=32768
raw_bytes=meta_bytes=0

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


def meta(row):
    global meta_bytes
    n=len(canon(row))+1
    assert meta_bytes+n<=META_CAP
    emit_bounded(row);meta_bytes+=n

def owner_id(ordinal):
    assert 0<=ordinal<POP_CAP
    return chr(ord("A")+ordinal)

def make_body(name,position,organism):
    return Object(id=name,kind="box",position=position,velocity=ZERO,mass=1,restitution=0,dynamic=True,
                  drive_acceleration=64,agent=AgentState(mode="idle") if organism else None)

def make_world():
    initial=((owner_id(0),(-10,0),True),(owner_id(1),(10,0),True),("L",(-30,0),False),("R",(30,0),False))
    return World(definitions={"box":Definition(parts=[Part(id="body",primitive="box",half=HALF)])},
        objects=[make_body(name,(x*Q,y*Q,1.),organism) for name,(x,y),organism in initial],
        dt=DT,environment=Environment(gravity=ZERO,ground_enabled=False))

def ids(w):return tuple(o.id for o in w.objects)
def object_index(w,name):return ids(w).index(name)
def body(w,name):return w.objects[object_index(w,name)]
def body_raw(w,name):return raw(w)[object_index(w,name)]
def owner_names(l):return tuple(x.owner for x in l.roster)
def material_names(l):return MATERIALS+owner_names(l)
def active_roles(l):return tuple(x.retired is None for x in l.roster)
def alive(l,i):return l.roster[i].retired is None
def due_in(l,i):
    life=l.roster[i];return CADENCE-(l.tick-life.phase)%CADENCE
def is_due(l,i,t):
    life=l.roster[i];return t>life.phase and (t-life.phase)%CADENCE==0

def admit(w,l):
    assert w.version==2 and w.dt==DT and w.environment.gravity==ZERO and not w.environment.ground_enabled
    names=owner_names(l);roles=active_roles(l)
    assert 2<=len(names)<=POP_CAP and names==tuple(owner_id(i) for i in range(len(names)))
    assert tuple(w.definitions)==("box",) and ids(w)==names[:2]+MATERIALS+names[2:]
    d=w.definitions["box"]
    assert len(d.parts)==1 and not d.joints and not d.emotion_motors
    p=d.parts[0]
    assert p.id=="body" and p.primitive=="box" and p.visible and p.collision and p.half==HALF
    assert p.offset==p.rotation==ZERO and p.joint is p.mesh is p.sdf is None
    for o in w.objects:
        assert o.kind=="box" and o.dynamic and o.mass==1 and o.restitution==0
        assert o.position[2]==1 and o.velocity[2]==0 and o.scale==(1.,)*3
        assert o.rotation==o.angular_velocity==ZERO and not o.motion_loop and not o.motors
        assert o.drive_acceleration==64 and not o.part_materials and not o.morph_weights
        assert all(math.isfinite(float(v)) and (float(v)/Q).is_integer() for v in (*o.position,*o.velocity))
        assert all(abs(float(v))<=2 for v in (*o.position[:2],*o.velocity[:2]))
        if o.id in names and roles[names.index(o.id)]:
            assert o.agent is not None and o.agent.mode=="idle" and not o.agent.memory
            assert o.agent.decisions==0 and o.agent.distance==0
            if o.motion:
                track,=o.motion
                assert track.time==0 and not track.targets and track.velocity in COMMANDS.values()
                assert o.motion_start/DT in range(HORIZON)
        else:
            assert o.agent is None and not o.motion and o.motion_start==0 and o.velocity==ZERO
        if o.id in MATERIALS:
            assert o.position==((-30 if o.id=="L" else 30)*Q,0.,1.)
    return True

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

def pairs(w):return tuple((i,j) for i in range(len(w.objects)) for j in range(i+1,len(w.objects)))
def geometry_gaps(w):return tuple(float(signed_gap(w.objects[i],w.objects[j])).hex() for i,j in pairs(w))

class Channel(NamedTuple):
    direction:str
    rays:tuple
    material:str|None
    stock:int|None
    status:str
    peer:bool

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
    continuation:str
    due_in:int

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

class Consent(NamedTuple):
    owner:str
    direction:str
    peer:str  # evaluator actual center source, absent from actor Own
    action:str
    source_tick:int
    world_sha256:str
    ledger_sha256:str
    own_sha256:str
    source_id:str

class Choice(NamedTuple):
    action:str
    direction:str|None
    reason:str

class Life(NamedTuple):
    owner:str
    born:int
    phase:int
    retired:int|None

class Paid(NamedTuple):
    source:str
    payer:str
    token:str
    tick:int
    location:str

class Grant(NamedTuple):
    claim:str
    source:str
    owner:str
    material:str
    token:str
    tick:int

class Process(NamedTuple):
    source:str
    tick:int
    entries:tuple
    old_waste:tuple

class Pending(NamedTuple):
    process:str
    due:int
    entries:tuple

class Release(NamedTuple):
    source:str
    process:str
    tick:int
    tokens:tuple

class Birth(NamedTuple):
    source:str
    tick:int
    parents:tuple
    consents:tuple
    owner:str
    site_q:tuple
    donated:tuple
    locked:tuple
    reserve:tuple

class Retirement(NamedTuple):
    source:str
    owner:str
    tick:int
    pv:tuple
    patch_sha256:str

class BodyRelease(NamedTuple):
    source:str
    owner:str
    token:str
    tick:int
    retired_tick:int
    retirement_source:str
    pv:tuple

class Ledger(NamedTuple):
    tick:int
    world_sha256:str
    roster:tuple
    reserve_tokens:tuple
    locked_tokens:tuple
    available:tuple
    waste:tuple
    offsite:tuple
    pending:Pending|None
    k_remaining:int
    k_used:int
    paid:tuple
    missed:tuple
    resolved:tuple
    grants:tuple
    process:Process|None
    release:Release|None
    births:tuple
    original_locked:tuple
    retirements:tuple
    body_releases:tuple

    @property
    def reserves(self):return tuple(len(seq) for seq in self.reserve_tokens)
    @property
    def stocks(self):return tuple(len(seq) for seq in self.available)

def hexid(s):return type(s) is str and len(s)==64 and all(c in "0123456789abcdef" for c in s)
def order(p):return (p.tick,p.source)

def snapshot(l):
    assert type(l) is Ledger and 0<=l.tick<=BATCH_CAP and hexid(l.world_sha256)
    names=owner_names(l);n=len(names)
    assert 2<=n<=POP_CAP and names==tuple(owner_id(i) for i in range(n))
    assert len(l.reserve_tokens)==len(l.locked_tokens)==len(l.original_locked)==n and len(l.available)==2+n
    assert len(l.births)==n-2<=1
    assert all(type(x) is Life and type(x.born) is int and x.born==x.phase and 0<=x.born<=l.tick and
               (x.retired is None or type(x.retired) is int and x.born<x.retired<=l.tick) for x in l.roster)
    assert all(x.born==0 for x in l.roster[:2]) and l.original_locked[:2]==INITIAL_LOCKED_TOKENS
    if l.births:
        b=l.births[0]
        assert type(b) is Birth and hexid(b.source) and b.owner==names[2] and b.tick==l.roster[2].born>0
        assert len(b.parents)==2 and set(b.parents)==set(names[:2]) and len(b.consents)==2 and all(hexid(x) for x in b.consents)
        assert len(b.site_q)==2 and all(type(x) is int and abs(x)<=128 for x in b.site_q)
        assert len(b.donated)==2 and all(len(x)==3 for x in b.donated)
        assert len(set(x for seq in b.donated for x in seq))==6
        assert b.locked==tuple(seq[0] for seq in b.donated)==l.original_locked[2]
        assert b.reserve==tuple(x for seq in b.donated for x in seq[1:]) and len(b.reserve)==4
        assert all(l.roster[names.index(o)].retired is None or l.roster[names.index(o)].retired>b.tick for o in b.parents)
    assert all(len(seq)<=CAP for seq in l.reserve_tokens) and all(len(seq)==2 for seq in l.original_locked)
    assert len(l.retirements)<=POP_CAP and len(l.body_releases)<=2*POP_CAP
    assert tuple((r.owner,r.tick) for r in l.retirements)==l.missed
    assert len(set(r.owner for r in l.retirements))==len(l.retirements)
    for r in l.retirements:
        assert type(r) is Retirement and hexid(r.source) and hexid(r.patch_sha256) and r.owner in names
        assert r.tick==l.roster[names.index(r.owner)].retired and len(r.pv)==6 and unpack(r.pv)[3:]==ZERO
    assert tuple(sorted(l.body_releases,key=lambda r:(r.tick,names.index(r.owner))))==l.body_releases
    for i,life in enumerate(l.roster):
        records=tuple(r for r in l.body_releases if r.owner==life.owner)
        prior=tuple(r for r in l.retirements if r.owner==life.owner)
        used=tuple(r.token for r in records)
        if life.retired is None:
            assert not records and not prior and not l.available[2+i]
        else:
            r,=prior
            assert len(records)==min(2,l.tick-life.retired)
            for ix,release in enumerate(records):
                assert type(release) is BodyRelease and hexid(release.source)
                assert release.retired_tick==r.tick and release.retirement_source==r.source and release.pv==r.pv
                assert release.tick==r.tick+ix+1 and release.tick<=l.tick
        assert used==l.original_locked[i][:len(used)] and l.locked_tokens[i]==l.original_locked[i][len(used):]
        g=tuple(g for g in l.grants if g.material==life.owner)
        assert tuple(x.token for x in g)==used[:len(g)]
        assert all(x.tick>r.tick for x,r in zip(g,records))
        assert l.available[2+i]==used[len(g):]
    assert all(r.owner in names for r in l.body_releases)
    pend=() if l.pending is None else l.pending.entries
    part=tuple(v for seq in l.reserve_tokens+l.locked_tokens+l.available for v in seq)+tuple(p.token for p in l.waste+l.offsite+pend)
    assert len(part)==18 and len(set(part))==18 and set(part)==set(TOKENS)
    assert type(l.k_remaining) is int and type(l.k_used) is int and l.k_remaining in (0,2) and l.k_used in (0,2)
    assert l.k_remaining+l.k_used==K_TOTAL
    assert len(l.paid)<=11 and len(l.grants)<=17 and len(l.resolved)<=48
    assert all(type(p) is Paid and hexid(p.source) and p.payer in names and p.token in TOKENS and p.location in ("L","OFFSITE")
               and l.roster[names.index(p.payer)].born<p.tick<=l.tick for p in l.paid)
    assert all(type(g) is Grant and hexid(g.claim) and hexid(g.source) and g.owner in names and g.material in material_names(l)
               and g.token in TOKENS and l.roster[names.index(g.owner)].born<g.tick<=l.tick for g in l.grants)
    assert len({r[0] for r in l.resolved})==len(l.resolved)
    assert all(hexid(sid) and o in names and m in material_names(l) and outcome in
               ("GRANTED","CONTENDED","TERMINAL_DUE_SUPPRESSED","SOURCE_CHANGED_DURING_NATIVE","RESERVE_FULL")
               and l.roster[names.index(o)].born<t<=l.tick and
               (l.roster[names.index(o)].retired is None or t<=l.roster[names.index(o)].retired)
               for sid,o,m,outcome,t in l.resolved)
    assert all(m in MATERIALS or any(r.owner==m and r.tick<t for r in l.body_releases)
               for sid,o,m,outcome,t in l.resolved)
    for i,life in enumerate(l.roster):
        terminal=life.retired
        dues=tuple(range(life.phase+CADENCE,(l.tick if terminal is None else terminal)+1,CADENCE))
        paid=tuple(p.tick for p in l.paid if p.payer==life.owner)
        missed=tuple(t for o,t in l.missed if o==life.owner)
        grants=tuple(g.tick for g in l.grants if g.owner==life.owner)
        assert grants==tuple(sorted(set(grants)))
        if terminal is None:assert paid==dues and not missed
        else:
            assert terminal in dues and paid==dues[:-1] and missed==(terminal,) and not l.reserve_tokens[i] and all(t<terminal for t in grants)
        initial=(len(INITIAL_RESERVE_TOKENS[i]) if i<2 else 4)
        donation=3 if l.births and life.owner in l.births[0].parents else 0
        assert l.reserves[i]==initial+len(grants)-len(paid)-donation
    assert tuple((g.claim,g.owner,g.material,"GRANTED",g.tick) for g in l.grants)==tuple(r for r in l.resolved if r[3]=="GRANTED")
    assert tuple(sorted(l.waste,key=order))==l.waste and all(p in l.paid and p.location=="L" for p in l.waste+pend)
    assert l.offsite==tuple(p for p in l.paid if p.location=="OFFSITE")
    sources=[p.source for p in l.paid]+[r[0] for r in l.resolved]+[g.source for g in l.grants]
    for b in l.births:sources.extend((b.source,*b.consents))
    sources.extend(r.source for r in l.retirements)
    sources.extend(r.source for r in l.body_releases)
    if l.process is None:
        assert l.k_remaining==2 and l.pending is l.release is None
    else:
        p=l.process
        assert type(p) is Process and hexid(p.source) and 0<p.tick<=l.tick and l.k_used==2
        assert len(p.entries)==2 and len({e.token for e in p.entries})==2 and len({e.source for e in p.entries})==2
        assert tuple(sorted(p.old_waste,key=order))==p.old_waste and len(p.old_waste)>=2
        assert len({e.source for e in p.old_waste})==len(p.old_waste)
        assert all(e in l.paid and e.location=="L" and e.tick<p.tick for e in p.old_waste)
        assert p.entries==p.old_waste[:2] and all(e not in l.waste for e in p.entries)
        sources.append(p.source)
        if l.pending is not None:
            assert type(l.pending) is Pending and l.release is None and l.pending.process==p.source
            assert l.pending.entries==p.entries and l.pending.due==p.tick+1==l.tick+1
        else:
            r=l.release
            assert type(r) is Release and hexid(r.source) and r.process==p.source and r.tick==p.tick+1<=l.tick
            assert r.tokens==tuple(e.token for e in p.entries);sources.append(r.source)
    assert len(set(sources))==len(sources)
    return l._asdict()

def ledger_hash(l):return h(snapshot(l))

def locations(l):
    return dict(roster=l.roster,reserve=l.reserve_tokens,locked=l.locked_tokens,available=l.available,
                waste=tuple(p.token for p in l.waste),offsite=tuple(p.token for p in l.offsite),
                pending=None if l.pending is None else (l.pending.process,l.pending.due,tuple(p.token for p in l.pending.entries)),
                k_remaining=l.k_remaining,k_used=l.k_used)

def own_data(p):
    if p is None:return None
    d=p._asdict();d["channels"]=tuple(c._asdict() for c in p.channels);return d

def receipt_data(p):
    d=own_data(p)
    if d is not None:del d["pv"]
    return d

def actual_rays(w,l,emit_roles):
    before=whash(w);geo=ReferenceGeometry();surfaces=[]
    for o in w.objects:
        z,=geo.surfaces(o,w.definitions[o.kind])
        assert z.primitive=="box" and z.visible and z.collision
        assert np.array_equal(z.center,np.asarray(o.position)) and np.array_equal(z.rotation,np.eye(3)) and np.array_equal(z.half,np.asarray(HALF))
        surfaces.append((o.id,z))
    out=[]
    for i,enabled in enumerate(emit_roles):
        if not enabled:out.append(None);continue
        name=l.roster[i].owner;origin=np.asarray(body(w,name).position,dtype=float)
        channels=[]
        for direction in CHANNELS:
            vector=np.array([DIRS[direction]],dtype=float);lateral=0 if direction in ("N","S") else 1;band=[]
            for offset in OFFSETS:
                point=origin.copy();point[lateral]+=offset*Q;distances=[]
                for target,z in surfaces:
                    if target==name:continue
                    assert not (np.abs((point-z.center)@z.rotation)<=z.half+EPS).all()
                    t,_,_=ReferenceRenderer.hit(z,point,vector);v=float(t[0])
                    assert not math.isnan(v) and v>EPS
                    distances.append((target,v))
                nearest=min(v for _,v in distances)
                band.append((float(nearest).hex(),tuple(target for target,v in distances if v==nearest)) if nearest<=RAY_RANGE else ("NO_RETURN",()))
            channels.append(tuple(band))
        out.append(tuple(channels))
    assert whash(w)==before
    return tuple(out)

def reach(w,l,rays):
    names=owner_names(l);out=[]
    for i,bands in enumerate(rays):
        if bands is None:out.append(None);continue
        o=body(w,names[i]);rows=[]
        for band in bands:
            reading,found=band[1];target=found[0] if len(found)==1 else None
            material=target in MATERIALS or (target in names and not alive(l,names.index(target)))
            peer=alive(l,i) and target in names and alive(l,names.index(target))
            dist_ok=reading!="NO_RETURN" and 8*Q<float.fromhex(reading)<=12*Q
            gap=None;rest=False
            if target is not None:
                other=body(w,target);gap=signed_gap(o,other);rest=other.velocity==ZERO
            own_rest=o.velocity==ZERO
            qualified=own_rest and rest and dist_ok and gap is not None and gap>0
            rows.append((target,own_rest,material,peer,rest,dist_ok,None if gap is None else float(gap).hex(),
                         bool(qualified and material),bool(qualified and peer)))
        out.append(tuple(rows))
    return tuple(out)

def packet(w,l,rays,local,i,previous,maintenance,grant,continuation):
    assert l.world_sha256==whash(w) and rays[i] is not None
    channels=[]
    for direction,band,gate in zip(CHANNELS,rays[i],local[i],strict=True):
        m=gate[0] if gate[-2] else None
        stock=l.stocks[material_names(l).index(m)] if m is not None else None
        status="UNAVAILABLE" if m is None else "AVAILABLE" if stock else "EMPTY"
        channels.append(Channel(direction,tuple(b[0] for b in band),m,stock,status,gate[-1]))
    return Own(l.roster[i].owner,l.tick,body_raw(w,l.roster[i].owner),alive(l,i),l.reserves[i],CAP,
               tuple(channels),previous,maintenance,grant,continuation,due_in(l,i))

def wide(c):
    return all(r=="NO_RETURN" or 12*Q<float.fromhex(r)<=RAY_RANGE for r in c.rays)

def select(p):
    """Same seeded current-only policy for each active identity and age."""
    assert type(p) is Own and p.alive and p.cap==CAP and 0<=p.reserve<=CAP
    assert tuple(c.direction for c in p.channels)==CHANNELS
    velocity=unpack(p.pv)[3:]
    assert velocity in COMMANDS.values() and type(p.due_in) is int and 0<p.due_in<=CADENCE
    if p.due_in==1 and p.reserve==0:return Choice("H",None,"ZERO_AT_NEXT_DUE")
    if p.reserve==CAP:
        if p.due_in>1 and velocity==ZERO:
            for c in p.channels:
                if c.peer:return Choice("BIRTH_CONSENT",c.direction,"LOCAL_PEER_CONTINUATION")
        return Choice("H",None,"FULL")
    if velocity==ZERO:
        for c in p.channels:
            if c.status=="AVAILABLE":
                assert c.material is not None and c.stock>0
                return Choice("COLLECT_ONE",c.direction,"LOCAL_AVAILABLE")
    clear=[c for c in p.channels if wide(c)]
    if not clear:return Choice("H",None,"NO_WIDTH_CLEAR")
    chosen=min(clear,key=lambda c:(float("inf") if c.rays[1]=="NO_RETURN" else float.fromhex(c.rays[1]),CHANNELS.index(c.direction)))
    desired=COMMANDS[chosen.direction]
    if velocity!=ZERO and velocity!=desired:return Choice("H",None,"BRAKE_DIRECTION_CHANGE")
    return Choice(chosen.direction,chosen.direction,"FINITE_CLEAR_CENTER" if chosen.rays[1]!="NO_RETURN" else "BOUNDED_MISS_CLEAR")

def close_center(c):
    r=c.rays[1]
    return r!="NO_RETURN" and 8*Q<float.fromhex(r)<=12*Q

def probe_select(p,previous,latch):
    """E71 generic distance-only newly close perpendicular query."""
    assert len(latch)==4 and all(type(x) is bool for x in latch)
    near=tuple(close_center(c) for c in p.channels)
    next_latch=tuple(x and n for x,n in zip(latch,near,strict=True))
    direct=select(p)
    velocity=unpack(p.pv)[3:]
    if previous is not None:
        assert previous.owner==p.owner and previous.alive and previous.tick==p.tick-1
    if (previous is not None and velocity!=ZERO and p.reserve<CAP and not
            (p.due_in==1 and p.reserve==0)):
        direction,=tuple(d for d in CHANNELS if COMMANDS[d]==velocity)
        vector=DIRS[direction]
        for j,c in enumerate(p.channels):
            perpendicular=sum(x*y for x,y in zip(vector,DIRS[c.direction],strict=True))==0
            if perpendicular and near[j] and not close_center(previous.channels[j]) and not next_latch[j]:
                updated=list(next_latch)
                updated[j]=True
                return Choice("H",c.direction,"ACTIVE_NEW_PERPENDICULAR_QUERY"),tuple(updated)
    return direct,next_latch

def claim_source(l,p,direction):
    c=p.channels[CHANNELS.index(direction)]
    d=dict(owner=p.owner,material=c.material,direction=direction,action="COLLECT_ONE",source_tick=l.tick,
           world_sha256=l.world_sha256,ledger_sha256=ledger_hash(l),own_sha256=h(own_data(p)))
    return Claim(**d,source_id=h(d))

def check_claim(claim,l,p,local):
    names=owner_names(l);i=names.index(p.owner);j=CHANNELS.index(claim.direction);c=p.channels[j]
    assert p.alive and claim.owner==p.owner and claim.action=="COLLECT_ONE" and claim==claim_source(l,p,claim.direction)
    assert all(r[0]!=claim.source_id for r in l.resolved)
    assert p.tick==l.tick and p.due_in==due_in(l,i) and alive(l,i) and p.reserve==l.reserves[i]<CAP and c.status=="AVAILABLE"
    assert local[i][j][-2] and local[i][j][0]==claim.material==c.material and c.stock==l.stocks[material_names(l).index(c.material)]>0

def consent_source(l,p,local,direction):
    i=owner_names(l).index(p.owner);j=CHANNELS.index(direction)
    d=dict(owner=p.owner,direction=direction,peer=local[i][j][0],action="BIRTH_CONSENT",source_tick=l.tick,
           world_sha256=l.world_sha256,ledger_sha256=ledger_hash(l),own_sha256=h(own_data(p)))
    return Consent(**d,source_id=h(d))

def check_consent(consent,l,p,local):
    names=owner_names(l);i=names.index(p.owner);j=CHANNELS.index(consent.direction);c=p.channels[j]
    assert p.alive and consent.owner==p.owner and consent.action=="BIRTH_CONSENT" and consent==consent_source(l,p,local,consent.direction)
    assert p.tick==l.tick and p.due_in==due_in(l,i)>1 and alive(l,i) and p.reserve==l.reserves[i]==CAP
    assert unpack(p.pv)[3:]==ZERO and c.peer and local[i][j][-1] and local[i][j][0]==consent.peer
    assert consent.peer in names and consent.peer!=p.owner and alive(l,names.index(consent.peer))
    assert all(consent.source_id not in b.consents for b in l.births)

def tracks(w,l):
    return tuple((name,value(w)["objects"][object_index(w,name)]["motion_start"],
                  value(w)["objects"][object_index(w,name)]["motion"]) for i,name in enumerate(owner_names(l)) if alive(l,i))

def equal_except_pv(before,after):
    a,b=value(before),value(after)
    for x,y in zip(a["objects"],b["objects"],strict=True):x["position"],x["velocity"]=y["position"],y["velocity"]
    return a==b

def retire_roles(native,terminals):
    if not terminals:return native,()
    committed=native.model_copy(deep=True);before=value(native);patches=[]
    for name in terminals:
        obj=body(committed,name)
        assert obj.velocity==ZERO and obj.agent is not None
        obj.agent=None;obj.motion=[];obj.motion_start=0
    after=value(committed)
    for name in terminals:
        i=object_index(committed,name)
        patch={k:[before["objects"][i][k],after["objects"][i][k]] for k in ("agent","motion","motion_start")}
        patches.append(dict(owner=name,fields=patch))
        for k in patch:before["objects"][i][k]=after["objects"][i][k]
    assert before==after and raw(native)==raw(committed)
    return committed,tuple(patches)

def station_evidence(w):
    o=body(w,"L");d=w.definitions[o.kind]
    assert o.position==(-30*Q,0.,1.) and o.velocity==o.angular_velocity==ZERO and o.agent is None and not o.motion and o.motion_start==0
    z,=ReferenceGeometry().surfaces(o,d)
    assert z.primitive=="box" and z.visible and z.collision and np.array_equal(z.center,np.asarray(o.position))
    assert np.array_equal(z.rotation,np.eye(3)) and np.array_equal(z.half,np.asarray(HALF))
    assert all(signed_gap(o,p)>0 for p in w.objects if p.id!="L")
    return dict(id="L",pv=body_raw(w,"L"),object_sha256=h(value(w)["objects"][object_index(w,"L")]),
                definition_sha256=h(value(w)["definitions"]["box"]),stationary=True,passive=True)

def captured_at_L(w,native,pre,post,i,name):
    if body_raw(w,name)!=body_raw(native,name) or body(w,name).velocity!=ZERO or body(native,name).velocity!=ZERO:return None
    for j,(a,b) in enumerate(zip(pre[i],post[i],strict=True)):
        if a[-2] and b[-2] and a[0]==b[0]=="L":return CHANNELS[j]
    return None

def pair_site(w,first,second):
    """Pure actual geometry placement; no stock, roles, age or identity priority."""
    a,b=body(w,first.owner),body(w,second.owner)
    assert a.velocity==b.velocity==ZERO and first.peer==second.owner and second.peer==first.owner
    ax=0 if first.direction in ("E","W") else 1
    if a.position[1-ax]!=b.position[1-ax]:return None
    low,high=sorted((a,b),key=lambda x:x.position[ax])
    assert low.position[ax]<high.position[ax]
    axis=(1,0) if ax==0 else (0,1);perp=(-axis[1],axis[0])
    for anchor,outward in ((low,-1),(high,1)):
        for lateral in (1,-1):
            pos=tuple(anchor.position[j]+20*Q*(outward*axis[j]+lateral*perp[j]) for j in (0,1))+(1.,)
            if not all(abs(x)<=2 and (x/Q).is_integer() for x in pos[:2]):continue
            # Same actual half extents; only analytic candidate geometry, no
            # uncommitted sensor, solver, stock oracle or preview actor.
            if all(max(abs(pos[j]-o.position[j])-2*HALF[j] for j in (0,1))>0 for o in w.objects):
                return (low.id,high.id),tuple(int(x/Q) for x in pos[:2])
    return None

class Session:
    def __init__(self):
        self.w=make_world();self.physics=ReferencePhysics();self.tick=self.native_calls=self.callbacks=0
        self.receipts=self.ray_count=self.terminal_receipts=self.born_init=0
        self.terminal_raw={};self.action_counts={};self.continuation_counts={}
        self.initial_passive=tuple(body_raw(self.w,m) for m in MATERIALS)
        self.l=Ledger(0,whash(self.w),tuple(Life(owner_id(i),0,0,None) for i in range(2)),
                      INITIAL_RESERVE_TOKENS,INITIAL_LOCKED_TOKENS,INITIAL_AVAILABLE+((),()),(),(),None,2,0,(),(),(),(),None,None,(),
                      INITIAL_LOCKED_TOKENS,(),())
        admit(self.w,self.l);snapshot(self.l)
        self.rays=actual_rays(self.w,self.l,active_roles(self.l));self.ray_count=24
        self.local=reach(self.w,self.l,self.rays)
        self.own=tuple(packet(self.w,self.l,self.rays,self.local,i,"INIT","NONE","NONE","NONE") for i in range(2))
        self.previous=(None,None);self.latches=((False,)*4,)*2
        self.receipts=2
        gaps=geometry_gaps(self.w);assert all(float.fromhex(g)>0 for g in gaps)
        meta(dict(kind="mount",tick=0,world=value(self.w),raw=raw(self.w),world_sha256=whash(self.w),
                  ledger=snapshot(self.l),ledger_sha256=ledger_hash(self.l),order=ids(self.w),
                  own_sha256=[h(own_data(p)) for p in self.own],geometry_gaps=gaps,station=station_evidence(self.w)))
        for i,p in enumerate(self.own):
            meta(self.owner_row(0,p,self.rays[i],None,None,self.local[i],True))

    @staticmethod
    def owner_row(t,p,rays,native_rays,native_local,committed_local,init):
        return dict(kind="owner_receipt",tick=t,owner=p.owner,init=init,own_sha256=h(own_data(p)),own=receipt_data(p),
                    rays=rays,native_rays=native_rays,native_reach=native_local,committed_reach=committed_local)

    def invalid(self,native,req,before,reason):
        emit(dict(kind="invalid_native_return",tick=self.native_calls,source_sha256=before,request_sha256=req,
                  native_return_sha256=whash(native),raw=raw(native),order=ids(native),old_ledger_sha256=ledger_hash(self.l),
                  no_coherent_commit=True,reason=reason),RETURN_BOUND)
        stop("INVALID_RETURN",actual_native_calls=self.native_calls,last_committed_tick=self.tick)

    def step(self):
        assert self.tick==self.native_calls==self.l.tick<BATCH_CAP<HORIZON
        w,l,own=self.w,self.l,self.own;names=owner_names(l);active=active_roles(l)
        assert any(active) and len(own)==len(names)==len(self.rays)==len(self.previous)==len(self.latches)
        admit(w,l);snapshot(l)
        assert l.world_sha256==whash(w) and self.local==reach(w,l,self.rays)
        for i,p in enumerate(own):
            name=names[i]
            if active[i]:
                assert p==packet(w,l,self.rays,self.local,i,p.previous,p.maintenance,p.grant,p.continuation)
                if p.tick==l.roster[i].born:
                    assert self.previous[i] is None and self.latches[i]==(False,)*4 and p.previous=="INIT"
                else:
                    assert self.previous[i] is not None and self.previous[i].tick==p.tick-1
                    assert self.previous[i].owner==p.owner and self.previous[i].alive
            else:
                assert self.previous[i] is self.latches[i] is None
                assert body_raw(w,name)==self.terminal_raw[name]
                if l.roster[i].retired==l.tick:assert p is not None and not p.alive and p.tick==l.tick
                else:assert p is None and self.rays[i] is None and self.local[i] is None
        before=whash(w);reserve(STEP_BOUND,tick=self.tick+1)
        decisions=tuple(probe_select(p,self.previous[i],self.latches[i]) if active[i] else (None,None)
                        for i,p in enumerate(own))
        choices=tuple(c for c,_ in decisions)
        next_latches=tuple(v for _,v in decisions)
        probe_sources=tuple((None if self.previous[i] is None else (self.previous[i].tick,h(own_data(self.previous[i])),
                              tuple(close_center(c) for c in self.previous[i].channels)),
                             tuple(close_center(c) for c in p.channels),self.latches[i],next_latches[i])
                            if active[i] else None for i,p in enumerate(own))
        claims=tuple(claim_source(l,own[i],c.direction) if c is not None and c.action=="COLLECT_ONE" else None
                     for i,c in enumerate(choices))
        consents=tuple(consent_source(l,own[i],self.local,c.direction) if c is not None and c.action=="BIRTH_CONSENT" else None
                       for i,c in enumerate(choices))
        try:
            for i,c in enumerate(choices):
                if c is None:continue
                assert c.action in COMMANDS
                if c.action in CHANNELS:
                    assert c.direction==c.action and wide(own[i].channels[CHANNELS.index(c.direction)])
                    assert unpack(own[i].pv)[3:] in (ZERO,COMMANDS[c.action])
                if c.action=="H":
                    if c.reason=="ACTIVE_NEW_PERPENDICULAR_QUERY":
                        assert c.direction in CHANNELS and self.previous[i] is not None
                        assert probe_select(own[i],self.previous[i],self.latches[i])==(c,next_latches[i])
                    else:assert c.direction is None
                if claims[i] is not None:check_claim(claims[i],l,own[i],self.local)
                if consents[i] is not None:check_consent(consents[i],l,own[i],self.local)
        except AssertionError:
            stop("INVALID_PRECOMMIT_SOURCE",tick=self.tick+1,source_sha256=before,ledger_sha256=ledger_hash(l),
                 claims=[p._asdict() if p else None for p in claims],consents=[p._asdict() if p else None for p in consents])
        assert self.l is l and self.own is own and whash(w)==before
        request=w.model_copy(deep=True)
        for i,c in enumerate(choices):
            if c:
                assert active[i]
                o=body(request,names[i])
                o.motion=[Keyframe(time=0,velocity=COMMANDS[c.action])];o.motion_start=self.tick*DT
        a,b=value(w),value(request)
        for i,enabled in enumerate(active):
            if enabled:
                j=object_index(w,names[i])
                for k in ("motion","motion_start"):a["objects"][j][k]=b["objects"][j][k]
        assert a==b and raw(w)==raw(request)
        req=whash(request)
        pre=dict(kind="precommit",tick=self.tick+1,source_sha256=before,request_sha256=req,old_ledger_sha256=ledger_hash(l),
                 owner_order=names,active=active,time_hex=float(self.tick*DT).hex(),
                 own_sha256=[h(own_data(p)) if active[i] else None for i,p in enumerate(own)],
                 choices=[c._asdict() if c else None for c in choices],claims=[p._asdict() if p else None for p in claims],
                 consents=[p._asdict() if p else None for p in consents],accepted_tracks=tracks(request,l),
                 probe_sources=probe_sources)
        assert len(canon(pre))+1<=PRE_BOUND
        emit(pre,PRE_BOUND)
        self.callbacks+=sum(active);self.native_calls+=1
        try:native=self.physics.step(request,self.tick*DT)
        except Exception as exc:
            emit(dict(kind="native_exception",tick=self.native_calls,source_sha256=before,request_sha256=req,reason=type(exc).__name__),RETURN_BOUND);raise
        try:
            ret,rows,life_row,committed,new_l,fresh,post_rays,post_local,terminals,born,native_rays_count,topology_rays_count=self.adjudicate(
                w,l,own,active,before,choices,claims,consents,request,req,native)
            assert len(canon(ret))+1<=RETURN_BOUND and all(len(canon(row))+1<=OWNER_BOUND for row in rows)
            life_size=0 if life_row is None else len(canon(life_row))+1
            assert life_size<=ROW_CAP and meta_bytes+life_size<=META_CAP
            assert raw_bytes+len(canon(ret))+1+sum(len(canon(row))+1 for row in rows)+life_size+FINAL_RESERVE<=RAW_CAP
        except (AssertionError,ValueError,TypeError,KeyError,IndexError) as e:
            self.invalid(native,req,before,type(e).__name__+":"+str(e)[:160])
        self.w,self.l,self.tick=committed,new_l,self.native_calls
        self.own,self.rays,self.local=fresh,post_rays,post_local
        self.previous=tuple(own[i] if alive(new_l,i) else None for i in range(len(names)))+((None,) if born else ())
        self.latches=tuple(next_latches[i] if alive(new_l,i) else None for i in range(len(names)))+(((False,)*4,) if born else ())
        self.receipts+=sum(p is not None for p in fresh)
        self.ray_count+=native_rays_count+topology_rays_count
        self.terminal_receipts+=len(terminals);self.born_init+=int(born)
        for name in terminals:self.terminal_raw[name]=body_raw(committed,name)
        for c in choices:
            if c:self.action_counts[c.reason]=self.action_counts.get(c.reason,0)+1
        for ev in ret["consent_events"]:
            reason=ev[2];self.continuation_counts[reason]=self.continuation_counts.get(reason,0)+1
        emit(ret,RETURN_BOUND)
        if life_row is not None:meta(life_row)
        for row in rows:emit(row,OWNER_BOUND)

    def adjudicate(self,w,l,own,active,before,choices,claims,consents,request,req,native):
        native_sha=whash(native);names=owner_names(l);admit(native,l)
        assert ids(native)==ids(w)
        unimpeded=[]
        for old,new in zip(w.objects,native.objects,strict=True):
            i=names.index(old.id) if old.id in names else None
            action=choices[i].action if i is not None and active[i] else "H"
            v=COMMANDS[action];expected=tuple(old.position[j]+v[j]*DT for j in range(3))
            unimpeded.append(new.position==expected and new.velocity==v)
        clears=tuple(float(swept_gap(w.objects[i],native.objects[i],w.objects[j],native.objects[j])).hex() for i,j in pairs(w))
        endpoints=geometry_gaps(native)
        checks=dict(native_source=native is not w and native is not request and whash(w)==before and whash(request)==req and equal_except_pv(request,native),
                    unimpeded=all(unimpeded),swept_clear=all(float.fromhex(v)>0 for v in clears),
                    pair_positive=all(float.fromhex(v)>0 for v in endpoints),
                    passive_unchanged=tuple(body_raw(native,m) for m in MATERIALS)==self.initial_passive,
                    retired_unchanged=all(body_raw(native,name)==raw6 for name,raw6 in self.terminal_raw.items()),
                    old_ledger_unchanged=self.l is l)
        if not all(checks.values()):raise ValueError("PHYSICAL_CHECK:"+str(checks))
        native_rays=actual_rays(native,l,active);native_local=reach(native,l,native_rays)
        revalidated=[]
        for i,p in enumerate(claims):
            if p is None:revalidated.append(None);continue
            check_claim(p,l,own[i],self.local)
            gate=native_local[i][CHANNELS.index(p.direction)]
            revalidated.append(bool(gate[-2] and gate[0]==p.material and body_raw(w,p.owner)==body_raw(native,p.owner)
                                    and body_raw(w,p.material)==body_raw(native,p.material)))
        consent_ok=[]
        for i,q in enumerate(consents):
            if q is None:consent_ok.append(None);continue
            check_consent(q,l,own[i],self.local)
            gate=native_local[i][CHANNELS.index(q.direction)]
            consent_ok.append(bool(gate[-1] and gate[0]==q.peer and body_raw(w,q.owner)==body_raw(native,q.owner)
                                   and body_raw(w,q.peer)==body_raw(native,q.peer)))
        station_pre=station_evidence(w);station_post=station_evidence(native)
        assert station_pre==station_post
        checks["station_passive_unchanged"]=True
        station=(h(station_pre),h(station_post))
        t=self.tick+1;old_hash=ledger_hash(l)
        roster=list(l.roster);reserves=[list(seq) for seq in l.reserve_tokens];locked=[list(seq) for seq in l.locked_tokens]
        original_locked=list(l.original_locked);retirements=list(l.retirements);body_releases=list(l.body_releases)
        available=[list(seq) for seq in l.available];paid=list(l.paid);missed=list(l.missed);resolved=list(l.resolved);grants=list(l.grants)
        waste=list(l.waste);offsite=list(l.offsite);pending,process,release=l.pending,l.process,l.release
        remaining,used=l.k_remaining,l.k_used;births=list(l.births)
        maintenance=["NOT_DUE" if enabled else None for enabled in active]
        grant_status=["NO_OWN_COLLECT" if enabled else None for enabled in active]
        continuation=["NONE" if enabled else None for enabled in active]
        due_events=[];terminals=[]
        for i,enabled in enumerate(active):
            if not enabled or not is_due(l,i,t):continue
            name=names[i];p=None;channel=captured_at_L(w,native,self.local,native_local,i,name)
            if l.reserves[i]>0:
                token=reserves[i].pop(0);location="L" if channel is not None else "OFFSITE"
                sid=h(("PAID",t,name,token,location,channel,before,req,native_sha,old_hash,h(own_data(own[i])),
                       h(self.local[i]),h(native_local[i])))
                p=Paid(sid,name,token,t,location);paid.append(p)
                (waste if location=="L" else offsite).append(p);maintenance[i]="PAID"
            else:
                life=roster[i];roster[i]=Life(life.owner,life.born,life.phase,t)
                missed.append((name,t));terminals.append(name);maintenance[i]="MISSED_TERMINAL"
            due_events.append((name,maintenance[i],l.reserves[i],len(reserves[i]),int(p is not None),p,channel))
        grant_events=[]
        for i,p in enumerate(claims):
            if p is None:continue
            k=material_names(l).index(p.material);old_stock=len(available[k]);old_reserve=len(reserves[i]);debit=0;g=None
            if roster[i].retired is not None:outcome="TERMINAL_DUE_SUPPRESSED"
            elif not revalidated[i]:outcome="SOURCE_CHANGED_DURING_NATIVE"
            elif len(reserves[i])>=CAP:outcome="RESERVE_FULL"
            elif not available[k]:
                assert l.stocks[k]>0 and any(e[2]==p.material and e[3]=="GRANTED" for e in grant_events)
                outcome="CONTENDED"
            else:
                assert l.stocks[k]>0 and available[k][0] in l.available[k]
                token=available[k].pop(0);reserves[i].append(token)
                sid=h(("GRANT",p.source_id,t,native_sha,token));g=Grant(p.source_id,sid,p.owner,p.material,token,t)
                grants.append(g);debit=1;outcome="GRANTED"
            grant_status[i]=outcome;resolved.append((p.source_id,p.owner,p.material,outcome,t))
            grant_events.append((p.source_id,p.owner,p.material,outcome,revalidated[i],old_stock,len(available[k]),
                                 old_reserve,len(reserves[i]),debit,debit,g))
        committed,role_patch=retire_roles(native,terminals)
        assert raw(native)==raw(committed) and station_evidence(committed)==station_post
        consent_reason={q.owner:"UNMATCHED" for q in consents if q is not None}
        by_owner={q.owner:q for q in consents if q is not None}
        mutual=[(q,by_owner[q.peer]) for q in by_owner.values() if q.peer in by_owner and
                by_owner[q.peer].peer==q.owner and names.index(q.owner)<names.index(q.peer)]
        assert len(mutual)<=1
        born=False;birth_object=None;birth_event=None
        if mutual:
            q,z=mutual[0];i,j=names.index(q.owner),names.index(z.owner)
            assert consent_ok[i] and consent_ok[j]
            assert choices[i].action==choices[j].action=="BIRTH_CONSENT"
            assert body(native,q.owner).velocity==body(native,z.owner).velocity==ZERO
            reason="NOT_APPLIED"
            if len(roster)>=POP_CAP:reason="LIFETIME_CAP"
            elif roster[i].retired is not None or roster[j].retired is not None or min(len(reserves[i]),len(reserves[j]))<4:
                reason="INSUFFICIENT_CURRENT_RESERVE"
            else:
                site=pair_site(committed,q,z)
                if site is None:reason="NO_ADMISSIBLE_SITE"
                else:
                    parent_order,site_q=site
                    parent_indices=tuple(names.index(name) for name in parent_order)
                    ordered_consents=tuple(by_owner[name].source_id for name in parent_order)
                    donated=tuple(tuple(reserves[k][:3]) for k in parent_indices)
                    assert all(len(x)==3 for x in donated) and len(set(x for seq in donated for x in seq))==6
                    for k,seq in zip(parent_indices,donated,strict=True):
                        assert len(reserves[k])>=4 and tuple(reserves[k][:3])==seq
                        del reserves[k][:3]
                        assert len(reserves[k])>=1
                    child=owner_id(len(roster));assert child not in ids(committed)
                    child_locked=tuple(x[0] for x in donated)
                    child_reserve=tuple(v for x in donated for v in x[1:])
                    assert len(child_locked)==2 and len(child_reserve)==4
                    sid=h(("BIRTH",t,parent_order,ordered_consents,child,site_q,donated,child_locked,child_reserve,
                           before,req,native_sha,old_hash,h(due_events),h(grant_events)))
                    birth_event=Birth(sid,t,parent_order,ordered_consents,child,site_q,donated,child_locked,child_reserve)
                    new_world=committed.model_copy(deep=True)
                    new_world.objects.append(make_body(child,(site_q[0]*Q,site_q[1]*Q,1.),True))
                    a,b=value(committed),value(new_world);birth_object=b["objects"].pop()
                    assert a==b and raw(new_world)[:-1]==raw(committed)
                    committed=new_world
                    roster.append(Life(child,t,t,None));reserves.append(list(child_reserve));locked.append(list(child_locked))
                    original_locked.append(child_locked);available.append([])
                    births.append(birth_event);born=True;reason="APPLIED"
            consent_reason[q.owner]=consent_reason[z.owner]=reason
        consent_events=[]
        for q in consents:
            if q is None:continue
            reason=consent_reason[q.owner]
            continuation[names.index(q.owner)]="APPLIED" if reason=="APPLIED" else "NOT_APPLIED"
            consent_events.append((q.source_id,q.owner,reason,consent_ok[names.index(q.owner)]))
        # Original finite L processor acts on OLD waste only and releases
        # OLD pending material after normal grants (and any actual birth).
        environment_events=[]
        if l.pending is None and len(l.waste)>=2 and l.k_remaining>=2:
            entries=tuple(sorted(l.waste,key=order)[:2])
            assert len(entries)==2 and all(p.tick<t and p in l.paid and p in waste and p.location=="L" for p in entries)
            sid=h(("PROCESS2",t,before,req,native_sha,old_hash,station,entries))
            assert process is None and release is None and remaining==2 and used==0
            for p in entries:waste.remove(p)
            remaining-=2;used+=2;process=Process(sid,t,entries,l.waste);pending=Pending(sid,t+1,entries)
            environment_events.append(("PROCESS2",process,pending.due,remaining,used))
        if l.pending is not None:
            assert pending==l.pending and l.pending.due==t and release is None
            tokens=tuple(p.token for p in l.pending.entries)
            sid=h(("RELEASE",t,before,req,native_sha,old_hash,station,l.pending.process,tokens))
            release=Release(sid,l.pending.process,t,tokens);available[0].extend(tokens);pending=None
            environment_events.append(("RELEASE",release))
        after=whash(committed)
        retirement_events=[];body_events=[]
        for owner in terminals:
            i=names.index(owner)
            patch,=tuple(x for x in role_patch if x["owner"]==owner)
            due,=tuple(x for x in due_events if x[0]==owner)
            assert due[1]=="MISSED_TERMINAL" and l.roster[i].retired is None and roster[i].retired==t
            pv=body_raw(committed,owner);patch_sha=h(patch)
            assert pv==body_raw(native,owner) and unpack(pv)[3:]==ZERO
            assert tuple(locked[i])==original_locked[i]==l.original_locked[i] and not available[2+i]
            sid=h(("RETIRE",t,owner,before,req,native_sha,after,old_hash,h(own_data(own[i])),h(due),patch_sha,pv))
            record=Retirement(sid,owner,t,pv,patch_sha)
            retirements.append(record);retirement_events.append(record)
        for i,owner in enumerate(names):
            if l.roster[i].retired is None or not locked[i]:continue
            prior,=tuple(x for x in l.retirements if x.owner==owner)
            previous_releases=tuple(x for x in l.body_releases if x.owner==owner)
            assert t==prior.tick+len(previous_releases)+1 and roster[i].retired==prior.tick
            assert self.terminal_raw[owner]==prior.pv==body_raw(w,owner)==body_raw(native,owner)==body_raw(committed,owner)
            obj=body(committed,owner)
            assert not active[i] and obj.agent is None and obj.velocity==ZERO and not obj.motion and obj.motion_start==0
            assert tuple(locked[i])==l.locked_tokens[i]==original_locked[i][len(previous_releases):]
            locked0,stock0=len(locked[i]),len(available[2+i])
            token=locked[i].pop(0)
            sid=h(("BODY_RELEASE",t,owner,token,prior.source,prior.tick,prior.pv,before,req,native_sha,after,old_hash))
            released=BodyRelease(sid,owner,token,t,prior.tick,prior.source,prior.pv)
            available[2+i].append(token);body_releases.append(released)
            body_events.append(("BODY_RELEASE",released,locked0,len(locked[i]),stock0,len(available[2+i])))
        new_l=Ledger(t,after,tuple(roster),tuple(tuple(x) for x in reserves),tuple(tuple(x) for x in locked),tuple(tuple(x) for x in available),
                     tuple(sorted(waste,key=order)),tuple(offsite),pending,remaining,used,tuple(paid),tuple(missed),tuple(resolved),tuple(grants),process,release,tuple(births),tuple(original_locked),tuple(retirements),tuple(body_releases))
        snapshot(new_l);admit(committed,new_l);assert station_evidence(committed)==station_post
        committed_gaps=geometry_gaps(committed);assert all(float.fromhex(v)>0 for v in committed_gaps)
        assert raw(committed)[:len(native.objects)]==raw(native)
        # Birth's new physical topology and conserved ledger are validated.
        # Only now obtain actual final topology projections, including the
        # child INIT. Old-roster native rays used for claims are retained
        # separately in the same old owner rows when topology changes.
        emit_roles=active+((True,) if born else ())
        post_rays=actual_rays(committed,new_l,emit_roles) if born else native_rays
        post_local=reach(committed,new_l,post_rays)
        fresh=tuple(packet(committed,new_l,post_rays,post_local,i,choices[i].action,maintenance[i],grant_status[i],continuation[i])
                    if active[i] else None for i in range(len(names)))
        if born:
            fresh+= (packet(committed,new_l,post_rays,post_local,len(names),"INIT","NONE","NONE","NONE"),)
            assert fresh[-1].due_in==CADENCE and fresh[-1].reserve==CAP and fresh[-1].alive and fresh[-1].tick==t
        rows=[]
        for i,p in enumerate(fresh):
            if p is None:continue
            old=i<len(names)
            rows.append(self.owner_row(t,p,post_rays[i],native_rays[i] if born and old else None,
                                       native_local[i] if old else None,post_local[i],not old))
        assert len(rows)==sum(active)+int(born)
        native_count=12*sum(active);topology_count=12*sum(emit_roles) if born else 0
        ret=dict(kind="return",tick=t,source_sha256=before,request_sha256=req,native_return_sha256=native_sha,
                 committed_world_sha256=after,native_order=ids(native),committed_order=ids(committed),raw=raw(native),
                 role_patch=role_patch,role_patch_sha256=h(role_patch),active_at_start=active,geometry_gaps=endpoints,swept_gap_hex=clears,
                 post_birth_geometry_gaps=committed_gaps if born else None,checks=checks,
                 old_ledger_sha256=old_hash,ledger_sha256=ledger_hash(new_l),locations=locations(new_l),
                 station_pre=station_pre,station_post=station_post,due_events=due_events,grant_events=grant_events,
                 consent_events=consent_events,birth=birth_event,birth_object=birth_object,
                 environment_events=environment_events,own_sha256=[h(own_data(p)) if p else None for p in fresh],
                 native_rays=native_count,post_birth_rays=topology_count)
        life_row=None
        if retirement_events or body_events:
            life_row=dict(kind="lifecycle_delta",tick=t,retirements=retirement_events,body_releases=body_events)
            ret["lifecycle_delta_sha256"]=h(life_row)
        return ret,rows,life_row,committed,new_l,fresh,post_rays,post_local,terminals,born,native_count,topology_count


def run():
    meta(dict(kind="law",experiment="E126",q_hex=Q.hex(),dt_hex=DT.hex(),actor_ordinal="A,B,then next unused C",
              material_order="L,R,then stable lifetime owner names; only prior/current retired body can be material locally",ray_channel_order=CHANNELS,ray_offsets_q=OFFSETS,ray_range_q=64,
              initial_reserve=INITIAL_RESERVE_TOKENS,initial_locked=INITIAL_LOCKED_TOKENS,initial_available=INITIAL_AVAILABLE+((),()),
              cap=CAP,cadence=CADENCE,new_owner_phase="actual birth cut; first due born+4",lifetime_cap=POP_CAP,max_steps=BATCH_CAP,K=K_TOTAL,
              raw_order="actual native_order; child append only on committed Birth",raw_pv="per object six exact hex f64",
              pair_order="all i<j in corresponding actual ordered objects; old-native endpoints+sweeps and optional new-topology endpoints",
              ray_entry=["distance_hex_or_NO_RETURN","nearest_ids"],reach_entry=["unique_center","own_rest","material_role","peer_role","target_rest",
                  "distance_ok","gap_hex","material_eligible","peer_eligible"],
              state="private Own exposes stock/material only actually local stationary L/R or retired source; no moving stock or peer identity/history/forecast",
              probe_rule="E71 distance-only new perpendicular interval, prior adjacent actual own receipt, latch clears outside close(8,12]q; H effective zero",
              probe_source=["previous (tick,own_sha256,close_bits) or null","current close_bits","latch_before","latch_after"],
              prior_roles="owner_order in registry, actual prior live only; no actor, tracks, rays, dues beyond terminal; same role-only retirement patch retains body and original lock history",
              consent="local anonymous direction, actual prior evaluator peer; H-effective, unmatched/insufficient/cap/no site no birth or debit",
              consent_event=["source","owner","actual_outcome","native_peer_source_revalidated"],
              birth_record=["source","tick","parents_in_geometric_order","consent_sources","new_owner","site_xy_q","donated3_each","child_body_lock2","child_reserve4"],
              birth_source="h((BIRTH,t,parent_order,ordered_consent_ids,new_owner,site_q,donated,child_locked,child_reserve,oldworld,request,native,oldledger,due_events_hash,grant_events_hash))",
              order="all old dues, normal old stock grants, actual mutually funded birth, old L waste PROCESS and prior pending RELEASE; then one oldest existing lock for every prior-retired still-locked body; no death-cut release or same-cut released stock grant",
              owner_receipt="postcommit current Own; native rays only separately present for old active during topology-changing birth, otherwise reuse identical actual rays; newborn INIT no native old-source",
              paid_record=["source","payer","token","tick","location"],grant_record=["claim","source","owner","material","token","tick"],
              due_event=["owner","outcome","reserve_before","reserve_after","debit","paid_or_null","capture_channel_or_null"],
              grant_event=["claim_source","owner","material","outcome","revalidated","stock_before","stock_after","reserve_after_due_before_grant","reserve_after_grant","debit","credit","grant_or_null"],
              process_record=["source","tick","entries","old_waste"],release_record=["source","process","tick","tokens"],
              ledger_fields="tick,world_sha256,roster(owner,born,phase,retired),reserve_tokens,locked_tokens,available,waste,offsite,pending,k_remaining,k_used,paid,missed,resolved,grants,process,release,births,original_locked,retirements,body_releases",
              partition="Q18 exclusive current tokens, remaining locks and retired source cells; no mint/reset, old paid/release history separate from locations",
              retirement_record=["source","owner","tick","pv","patch_sha256"],
              body_release_record=["source","owner","token","tick","retired_tick","retirement_source","pv"],
              body_release_event=["BODY_RELEASE","record","locked_before","locked_after","stock_before","stock_after"],
              retirement_id="h((RETIRE,t,owner,oldworld,request,native,committed,oldledger,old_own_hash,missed_due_row_hash,individual_patch_hash,body_pv))",
              body_release_id="h((BODY_RELEASE,t,owner,token,prior_retirement_id,prior_retired_tick,prior_body_pv,oldworld,request,native,committed,oldledger))",
              lifecycle_delta="one optional hash-linked row immediately after corresponding R; actual typed retirement(s) and body releases; none if no event"))
    s=Session()
    while s.tick<BATCH_CAP and any(active_roles(s.l)):s.step()
    l=s.l;r=l.release;p=l.process
    assert s.tick==s.native_calls==l.tick<=BATCH_CAP and l.world_sha256==whash(s.w)
    expected_callbacks=sum((s.tick if x.retired is None else x.retired)-x.born for x in l.roster)
    assert s.callbacks==expected_callbacks and s.receipts==2+s.callbacks+s.born_init and s.born_init==len(l.births)
    recovered=tuple((g.source,g.owner,g.token,g.tick,tuple(x.payer for x in p.entries if x.token==g.token))
                    for g in l.grants if r is not None and g.material=="L" and g.token in r.tokens and g.tick>r.tick)
    body_grants=tuple((g.source,g.owner,g.material,g.token,g.tick,r.source,r.tick)
                      for g in l.grants for r in l.body_releases if g.material==r.owner and g.token==r.token and g.tick>r.tick)
    assert s.terminal_receipts==len(l.retirements)
    emitter=dict(kind="summary",result="E126_COMMON_LIFE_BODY_RETURN_COMPLETE_PENDING_EXTERNAL_AUDIT",
                 status="CAP" if s.tick==BATCH_CAP and any(active_roles(l)) else "ALL_TERMINAL",
                 actual_steps=s.tick,callbacks=s.callbacks,actual_own_packets=s.receipts,actual_rays=s.ray_count,
                 newborn_init=s.born_init,terminal_receipts=s.terminal_receipts,actual_births=l.births,
                 action_counts=s.action_counts,consent_counts=s.continuation_counts,paid_count=len(l.paid),grant_count=len(l.grants),
                 actual_process=p,actual_release=r,recovered_actual_grants=recovered,actual_retirement_count=len(l.retirements),actual_body_releases=len(l.body_releases),body_grants=body_grants,final_locations=locations(l),final_ledger_sha256=ledger_hash(l),
                 scope="bounded actual shared lifecycle, source-bound body material and side query; no repayment unless measured, no motive, efficacy or consciousness claim")
    emit(emitter,FINAL_RESERVE)
