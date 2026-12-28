"""E122: one finite shared retired-body and paid-token lineage, unchanged E107 actors."""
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
INITIAL_RESERVES=(2,1)
INITIAL_STOCK=(0,0,1,0,0)
INITIAL_LOCKED=(1,1)
CADENCE=4
HORIZON=24
BATCH_CAP=20
K_TOTAL=2
INITIAL_RESERVE_TOKENS=(("A0","A1"),("B0",))
INITIAL_LOCKED_TOKENS=(("LA",),("LB",))
INITIAL_AVAILABLE=((),(),("S_C",),(),())
TOKENS=tuple(v for seq in INITIAL_RESERVE_TOKENS+INITIAL_LOCKED_TOKENS+INITIAL_AVAILABLE for v in seq)
RAW_CAP=448976
ROW_CAP=8192
PRE_BOUND=4096
RETURN_BOUND=8192
OWNER_BOUND=3072
STEP_BOUND=18432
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
    coords=((-8,-20),(-48,-20),(0,0),(40,-44),(-68,-20))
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

# Research-only material tokens and source lineage. Private Own remains E105 exact.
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
    reserve_tokens:tuple
    locked_tokens:tuple
    available:tuple
    waste:tuple
    offsite:tuple
    pending:Pending|None
    k_remaining:int
    k_used:int
    retired:tuple
    paid:tuple
    missed:tuple
    resolved:tuple
    grants:tuple
    process:Process|None
    release:Release|None
    retirements:tuple
    body_releases:tuple

    # Only current counts are projected to the unchanged E105 packet/claim functions.
    @property
    def reserves(self): return tuple(len(seq) for seq in self.reserve_tokens)
    @property
    def locked(self): return tuple(len(seq) for seq in self.locked_tokens)
    @property
    def stocks(self): return tuple(len(seq) for seq in self.available)


def hexid(s):
    return type(s) is str and len(s)==64 and all(c in "0123456789abcdef" for c in s)


def order(p):
    return (p.tick,p.source)  # chronological old paid FIFO; never payer or token origin


def snapshot(l):
    assert type(l) is Ledger and 0<=l.tick<=BATCH_CAP and hexid(l.world_sha256)
    assert len(l.reserve_tokens)==len(l.locked_tokens)==len(l.retired)==2 and len(l.available)==5
    # Active and just-retired bodies still hold their exact initial locked
    # token. Only a later actual BodyRelease can place it in the same cell.
    assert len(l.retirements)<=2 and len(l.body_releases)<=2
    assert len({r.owner for r in l.retirements})==len(l.retirements)
    assert len({r.owner for r in l.body_releases})==len(l.body_releases)
    assert all(type(r) is Retirement and hexid(r.source) and r.owner in OWNERS
               and type(r.tick) is int and 0<r.tick<=l.tick and r.tick%CADENCE==0
               and hexid(r.patch_sha256) and len(r.pv)==6 and unpack(r.pv)[3:]==ZERO
               for r in l.retirements)
    assert tuple((r.owner,r.tick) for r in l.retirements)==l.missed
    for r in l.body_releases:
        assert type(r) is BodyRelease and hexid(r.source) and r.owner in OWNERS
        i=OWNERS.index(r.owner);assert r.token==INITIAL_LOCKED_TOKENS[i][0]
        old=tuple(x for x in l.retirements if x.owner==r.owner)
        assert len(old)==1 and r.retired_tick==old[0].tick==l.retired[i]
        assert r.retirement_source==old[0].source and r.pv==old[0].pv
        assert r.tick==r.retired_tick+1<=l.tick
    for i,o in enumerate(OWNERS):
        terminal=l.retired[i];old=tuple(r for r in l.retirements if r.owner==o)
        released=tuple(r for r in l.body_releases if r.owner==o)
        body_grants=tuple(g for g in l.grants if g.material==o)
        if terminal is None:
            assert not old and not released and l.locked_tokens[i]==INITIAL_LOCKED_TOKENS[i] and not l.available[i] and not body_grants
        else:
            assert len(old)==1 and old[0].tick==terminal
            if terminal==l.tick:
                assert not released and l.locked_tokens[i]==INITIAL_LOCKED_TOKENS[i] and not l.available[i] and not body_grants
            else:
                assert len(released)==1 and not l.locked_tokens[i]
                r=released[0]
                assert l.available[i] in ((),(r.token,))
                assert len(l.available[i])+len(body_grants)==1
                assert all(g.token==r.token and g.tick>r.tick for g in body_grants)
    assert all(len(seq)<=CAP for seq in l.reserve_tokens)
    pend=() if l.pending is None else l.pending.entries
    partition=tuple(v for seq in l.reserve_tokens+l.locked_tokens+l.available for v in seq)+tuple(p.token for p in l.waste+l.offsite+pend)
    assert len(partition)==6 and len(set(partition))==6 and set(partition)==set(TOKENS)
    assert type(l.k_remaining) is int and type(l.k_used) is int and l.k_remaining in (0,2) and l.k_used in (0,2)
    assert l.k_remaining+l.k_used==K_TOTAL
    assert all(type(p) is Paid and hexid(p.source) and p.payer in OWNERS
               and p.token in TOKENS and p.location in ("C","OFFSITE") and 0<p.tick<=l.tick for p in l.paid)
    assert all(type(g) is Grant and hexid(g.source) and hexid(g.claim) and g.owner in OWNERS and g.material in MATERIALS
               and g.token in TOKENS and 0<g.tick<=l.tick for g in l.grants)
    assert len(l.paid)<=10 and len(l.grants)<=5 and len(l.resolved)<=40
    assert all(p.tick%CADENCE==0 for p in l.paid)
    # Locked-origin tokens may enter ordinary grants/payments only through
    # verified earlier actual releases. A later C regrant also needs the
    # earlier actual paid-processing release, never the current cut.
    body_by_token={r.token:r for r in l.body_releases}
    for g in l.grants:
        if g.token in ("LA","LB"):
            assert g.token in body_by_token and g.tick>body_by_token[g.token].tick
            r=body_by_token[g.token]
            if g.material!=r.owner:
                assert g.material=="C" and l.release is not None and g.token in l.release.tokens and g.tick>l.release.tick
        if g.material in OWNERS:
            assert g.token in body_by_token and body_by_token[g.token].owner==g.material and g.tick>body_by_token[g.token].tick
    for paid_record in l.paid:
        if paid_record.token in ("LA","LB"):
            assert paid_record.token in body_by_token and paid_record.tick>body_by_token[paid_record.token].tick
            assert any(g.token==paid_record.token and g.owner==paid_record.payer and g.tick<paid_record.tick for g in l.grants)
    assert len({r[0] for r in l.resolved})==len(l.resolved)
    assert all(hexid(sid) and o in OWNERS and m in MATERIALS
               and outcome in ("GRANTED","CONTENDED","TERMINAL_DUE_SUPPRESSED","SOURCE_CHANGED_DURING_NATIVE","RESERVE_FULL")
               and 1<=t<=l.tick for sid,o,m,outcome,t in l.resolved)
    for sid,o,m,outcome,t in l.resolved:
        if m in OWNERS:
            assert any(r.owner==m and r.tick<t for r in l.body_releases)
    for i,o in enumerate(OWNERS):
        terminal=l.retired[i]
        dues=tuple(range(CADENCE,(l.tick if terminal is None else terminal)+1,CADENCE))
        paid=tuple(p.tick for p in l.paid if p.payer==o)
        missed=tuple(t for owner,t in l.missed if owner==o)
        grants=tuple(g.tick for g in l.grants if g.owner==o)
        assert grants==tuple(sorted(set(grants)))
        if terminal is None:
            assert paid==dues and not missed
        else:
            assert terminal<=l.tick and terminal in dues and paid==dues[:-1] and missed==(terminal,)
            assert not l.reserve_tokens[i] and all(t<terminal for t in grants)
        assert l.reserves[i]==INITIAL_RESERVES[i]+len(grants)-len(paid)
    assert tuple((g.claim,g.owner,g.material,"GRANTED",g.tick) for g in l.grants)==tuple(r for r in l.resolved if r[3]=="GRANTED")
    assert tuple(sorted(l.waste,key=order))==l.waste
    assert all(p in l.paid and p.location=="C" for p in l.waste+pend)
    assert all(p in l.paid and p.location=="OFFSITE" for p in l.offsite)
    assert l.offsite==tuple(p for p in l.paid if p.location=="OFFSITE")
    sources=[p.source for p in l.paid]+[r[0] for r in l.resolved]+[g.source for g in l.grants]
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
        assert all(e in l.paid and e.location=="C" and e.tick<p.tick for e in p.old_waste)
        assert p.entries==p.old_waste[:2]
        assert all(e not in l.waste for e in p.entries)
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


def ledger_hash(l): return h(snapshot(l))


def locations(l):
    # Current token locations, not duplicated historical event records.
    return dict(reserve=l.reserve_tokens,locked=l.locked_tokens,available=l.available,
                waste=tuple(p.token for p in l.waste),offsite=tuple(p.token for p in l.offsite),
                pending=None if l.pending is None else (l.pending.process,l.pending.due,tuple(p.token for p in l.pending.entries)),
                k_remaining=l.k_remaining,k_used=l.k_used,retired=l.retired)


def station_evidence(w):
    # Direct C native passive body source, explicitly independent of either owner.
    # Caller already verifies original whole-world admission, exact geometry and margins.
    o=w.objects[IDS.index("C")]; d=w.definitions[o.kind]
    assert o.id=="C" and o.position==(0.,0.,1.) and o.velocity==o.angular_velocity==ZERO
    assert o.agent is None and not o.motion and not o.motors and o.motion_start==0 and o.kind=="box"
    surface,=ReferenceGeometry().surfaces(o,d)
    assert surface.primitive=="box" and surface.visible and surface.collision
    assert np.array_equal(surface.center,np.asarray(o.position)) and np.array_equal(surface.rotation,np.eye(3))
    assert np.array_equal(surface.half,np.asarray(HALF))
    assert all(signed_gap(o,p)>0 for p in w.objects if p.id!="C")
    return dict(id="C",pv=raw(w)[IDS.index("C")],object_sha256=h(value(w)["objects"][IDS.index("C")]),
                definition_sha256=h(value(w)["definitions"]["box"]),passive=True,stationary=True)


def captured_at_C(w,native,pre,post,i):
    # Paid capture needs same actual owner's both-end qualified local C rest,
    # unlike independent C processing/release station qualification.
    if raw(w)[i]!=raw(native)[i] or w.objects[i].velocity!=ZERO or native.objects[i].velocity!=ZERO:
        return None
    for j,(a,b) in enumerate(zip(pre[i],post[i],strict=True)):
        if a[-1] and b[-1] and a[0]==b[0]=="C":
            assert a[1] and a[2] and a[3] and a[4] and float.fromhex(a[5])>0
            assert b[1] and b[2] and b[3] and b[4] and float.fromhex(b[5])>0
            return CHANNELS[j]
    return None


class Session:
    """One fresh native world with the original private current-only actors."""
    def __init__(self):
        self.w=make_world()
        self.physics=ReferencePhysics()
        self.tick=self.native_calls=self.callbacks=self.receipts=self.ray_count=0
        self.terminal_receipts=0
        self.action_counts={}
        self.outcome_counts={}
        self.role_patches=[]
        self.terminal_raw={}
        self.initial_passive=raw(self.w)[2:]
        self.l=Ledger(0,whash(self.w),INITIAL_RESERVE_TOKENS,INITIAL_LOCKED_TOKENS,INITIAL_AVAILABLE,
                      (),(),None,2,0,(None,None),(),(),(),(),None,None,(),())
        admit(self.w,(True,True))
        snapshot(self.l)
        self.rays=actual_rays(self.w,(True,True))
        self.ray_count=24
        self.local=reach(self.w,self.rays,(True,True))
        self.own=tuple(packet(self.w,self.l,self.rays,self.local,i,"INIT","NONE","NONE") for i in range(2))
        emit_bounded(dict(kind="mount",tick=0,world=value(self.w),raw=raw(self.w),
                          world_sha256=whash(self.w),ledger=snapshot(self.l),ledger_sha256=ledger_hash(self.l),
                          own_sha256=[h(own_data(p)) for p in self.own],geometry_gaps=geometry_gaps(self.w),
                          station=station_evidence(self.w)))
        for i in range(2):
            emit_bounded(self.owner_row(0,i,self.own[i],self.rays[i],self.local[i],self.local[i]),owner=OWNERS[i])

    @staticmethod
    def owner_row(tick,i,p,rays,native_local,committed_local):
        return dict(kind="owner_receipt",tick=tick,owner=OWNERS[i],own_sha256=h(own_data(p)),
                    own=receipt_data(p),rays=rays,native_reach=native_local,committed_reach=committed_local)

    def read_guard(self):
        return (self.tick,self.native_calls,self.callbacks,self.receipts,self.ray_count,self.terminal_receipts,
                whash(self.w),ledger_hash(self.l),tuple(h(own_data(p)) for p in self.own))

    def invalid(self,native,req,before,reason):
        emit(dict(kind="invalid_native_return",tick=self.native_calls,source_sha256=before,
                  request_sha256=req,native_return_sha256=whash(native),raw=raw(native),
                  old_ledger_sha256=ledger_hash(self.l),no_coherent_commit=True,reason=reason),RETURN_BOUND)
        stop("INVALID_RETURN",actual_native_calls=self.native_calls,last_committed_tick=self.tick)

    def step(self):
        assert self.tick==self.native_calls==self.l.tick<BATCH_CAP<HORIZON
        w,l,own=self.w,self.l,self.own
        active=tuple(alive(l,i) for i in range(2))
        assert any(active)  # no further world-only solve after all owners terminal
        admit(w,active)
        snapshot(l)
        assert l.world_sha256==whash(w)
        assert self.local==reach(w,self.rays,active)
        for i,p in enumerate(own):
            if active[i]:
                assert p==packet(w,l,self.rays,self.local,i,p.previous,p.maintenance,p.grant)
            else:
                assert raw(w)[i]==self.terminal_raw[i]
                old=tuple(r for r in l.retirements if r.owner==OWNERS[i])
                assert len(old)==1 and old[0].pv==self.terminal_raw[i]
                if l.retired[i]==self.tick:
                    # Exactly one actual terminal receipt was emitted at the
                    # prior committed cut. Never re-use it as an actor input.
                    assert p is not None and not p.alive and p.tick==self.tick
                else:assert p is None and self.rays[i] is None and self.local[i] is None
        before=whash(w)
        reserve(STEP_BOUND,tick=self.tick+1)
        choices=tuple(select(p) if active[i] else None for i,p in enumerate(own))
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
        for i,enabled in enumerate(active):
            if enabled:
                for k in ("motion","motion_start"):a["objects"][i][k]=b["objects"][i][k]
        assert a==b and raw(w)==raw(request)
        req=whash(request)
        pre=dict(kind="precommit",tick=self.tick+1,source_sha256=before,request_sha256=req,
                 old_ledger_sha256=ledger_hash(l),active=active,time_hex=float(self.tick*DT).hex(),
                 own_sha256=[h(own_data(p)) if active[i] else None for i,p in enumerate(own)],
                 choices=[c._asdict() if c else None for c in choices],
                 claims=[p._asdict() if p else None for p in proposals],
                 accepted_tracks=tracks(request,active))
        assert len(canon(pre))+1<=PRE_BOUND
        emit(pre,PRE_BOUND)
        self.callbacks+=sum(active)
        self.native_calls+=1
        try:
            native=self.physics.step(request,self.tick*DT)
        except Exception as exc:
            emit(dict(kind="native_exception",tick=self.native_calls,source_sha256=before,
                      request_sha256=req,reason=type(exc).__name__),RETURN_BOUND)
            raise
        try:
            ret,owner_rows,committed,new_l,fresh,post_rays,post_local,terminals=self.adjudicate(
                w,l,own,active,before,choices,proposals,request,req,native)
            assert len(canon(ret))+1<=RETURN_BOUND
            assert all(len(canon(row))+1<=OWNER_BOUND for row in owner_rows)
        except (AssertionError,ValueError,TypeError,KeyError,IndexError) as e:
            self.invalid(native,req,before,type(e).__name__+":"+str(e)[:160])
        self.w,self.l,self.tick=committed,new_l,self.native_calls
        self.own,self.rays,self.local=fresh,post_rays,post_local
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

    def adjudicate(self,w,l,own,active,before,choices,proposals,request,req,native):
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
        # C passive native source, verified separately from owner local access.
        station_pre,station_post=station_evidence(w),station_evidence(native)
        assert station_pre==station_post
        checks["station_passive_unchanged"]=True
        station=(h(station_pre),h(station_post))
        t=self.tick+1
        old_hash=ledger_hash(l)
        reserves=[list(seq) for seq in l.reserve_tokens]
        available=[list(seq) for seq in l.available]
        locked=[list(seq) for seq in l.locked_tokens]
        retired=list(l.retired)
        retirements=list(l.retirements);body_releases=list(l.body_releases)
        paid=list(l.paid); missed=list(l.missed); resolved=list(l.resolved); grants=list(l.grants)
        waste=list(l.waste); offsite=list(l.offsite)
        pending,process,release=l.pending,l.process,l.release
        remaining,used=l.k_remaining,l.k_used
        maintenance=["NOT_DUE" if enabled else None for enabled in active]
        grant_status=["NO_OWN_COLLECT" if enabled else None for enabled in active]
        due_events=[]; terminals=[]
        # All old-reserve dues before any claim. C requires this owner's actual
        # pre/post rest and unique current local C; otherwise paid is OFFSITE.
        for i,enabled in enumerate(active):
            if not enabled or t%CADENCE:continue
            p=None
            channel=captured_at_C(w,native,self.local,native_local,i)
            if l.reserves[i]>0:
                token=reserves[i].pop(0)
                location="C" if channel is not None else "OFFSITE"
                sid=h(("PAID",t,OWNERS[i],token,location,channel,before,req,native_sha,old_hash,h(own_data(own[i])),
                       h(self.local[i]),h(native_local[i])))
                p=Paid(sid,OWNERS[i],token,t,location)
                paid.append(p)
                (waste if location=="C" else offsite).append(p)
                maintenance[i]="PAID"
            else:
                retired[i]=t; missed.append((OWNERS[i],t)); terminals.append(i)
                maintenance[i]="MISSED_TERMINAL"
            due_events.append((OWNERS[i],maintenance[i],l.reserves[i],len(reserves[i]),int(p is not None),p,channel))
        # Original A-before-B authority and genuine old-stock contention. FIFO
        # uses only current accessible queue; payer provenance never consulted.
        grant_events=[]
        for i,p in enumerate(proposals):
            if not p:continue
            k=IDS.index(p.material)
            old_stock,old_reserve=len(available[k]),len(reserves[i])
            debit=0; g=None
            if retired[i] is not None:outcome="TERMINAL_DUE_SUPPRESSED"
            elif not revalidated[i]:outcome="SOURCE_CHANGED_DURING_NATIVE"
            elif len(reserves[i])>=CAP:outcome="RESERVE_FULL"
            elif not available[k]:
                assert l.stocks[k]>0 and any(e[2]==p.material and e[3]=="GRANTED" for e in grant_events)
                outcome="CONTENDED"
            else:
                assert l.stocks[k]>0 and available[k] and available[k][0] in l.available[k]
                token=available[k].pop(0)
                reserves[i].append(token)
                sid=h(("GRANT",p.source_id,t,native_sha,token))
                g=Grant(p.source_id,sid,p.owner,p.material,token,t)
                grants.append(g)
                debit=1; outcome="GRANTED"
            grant_status[i]=outcome
            resolved.append((p.source_id,p.owner,p.material,outcome,t))
            grant_events.append((p.source_id,p.owner,p.material,outcome,revalidated[i],old_stock,len(available[k]),
                                 old_reserve,len(reserves[i]),debit,debit,g))
        committed,role_patch=retire_roles(native,terminals)
        committed_roles=tuple(c is None for c in retired)
        admit(committed,committed_roles)
        assert raw(native)==raw(committed) and station_evidence(committed)==station_post
        after=whash(committed)
        # Typed actual prior-death source, not a current release or new actor.
        retirement_events=[]
        for i in terminals:
            owner=OWNERS[i]
            patch,=tuple(x for x in role_patch if x["owner"]==owner)
            due,=tuple(x for x in due_events if x[0]==owner)
            assert due[1]=="MISSED_TERMINAL" and l.retired[i] is None and retired[i]==t
            body=raw(committed)[i];patch_sha=h(patch)
            sid=h(("RETIRE",t,owner,before,req,native_sha,after,old_hash,h(own_data(own[i])),h(due),patch_sha,body))
            record=Retirement(sid,owner,t,body,patch_sha)
            retirements.append(record);retirement_events.append(record)
        # Environmental transformation after grants; OLD committed local waste only.
        # No dependence on payer, owner command/rest, reserve, expected date, or goal.
        environment_events=[]
        if l.pending is None and len(l.waste)>=2 and l.k_remaining>=2:
            entries=tuple(sorted(l.waste,key=order)[:2])
            assert len(entries)==2 and all(p.tick<t and p in l.paid and p in waste and p.location=="C" for p in entries)
            sid=h(("PROCESS2",t,before,req,native_sha,old_hash,station,entries))
            assert process is None and release is None and remaining==2 and used==0
            for p in entries:waste.remove(p)
            remaining-=2; used+=2
            process=Process(sid,t,entries,l.waste)
            pending=Pending(sid,t+1,entries)
            environment_events.append(("PROCESS2",process,pending.due,remaining,used))
        # OLD pending only, after grants. Both owners share identical C FIFO access.
        if l.pending is not None:
            assert pending==l.pending and l.pending.due==t and release is None
            tokens=tuple(p.token for p in l.pending.entries)
            sid=h(("RELEASE",t,before,req,native_sha,old_hash,station,l.pending.process,tokens))
            release=Release(sid,l.pending.process,t,tokens)
            available[IDS.index("C")].extend(tokens); pending=None
            environment_events.append(("RELEASE",release))
        # Exactly one already-retired old locked token released per later real
        # cut, after grants and existing C processing/release. No death-cut
        # credit, no owner callback, body identity/PV preserved.
        for i,owner in enumerate(OWNERS):
            if l.retired[i] is None or not locked[i]:continue
            prior,=tuple(x for x in l.retirements if x.owner==owner)
            assert prior.tick==l.retired[i]==t-1 and retired[i]==prior.tick
            assert self.terminal_raw[i]==prior.pv==raw(w)[i]==raw(native)[i]==raw(committed)[i]
            assert not active[i] and committed.objects[i].agent is None and committed.objects[i].velocity==ZERO
            assert not committed.objects[i].motion and committed.objects[i].motion_start==0
            assert tuple(locked[i])==l.locked_tokens[i]==INITIAL_LOCKED_TOKENS[i]
            assert not available[i] and not any(x.owner==owner for x in body_releases)
            locked0,stock0=len(locked[i]),len(available[i])
            token=locked[i].pop(0)
            sid=h(("BODY_RELEASE",t,owner,token,prior.source,prior.tick,prior.pv,before,req,native_sha,after,old_hash))
            released=BodyRelease(sid,owner,token,t,prior.tick,prior.source,prior.pv)
            available[i].append(token);body_releases.append(released)
            environment_events.append(("BODY_RELEASE",released,locked0,len(locked[i]),stock0,len(available[i])))
        new_l=Ledger(t,after,tuple(tuple(s) for s in reserves),tuple(tuple(s) for s in locked),tuple(tuple(s) for s in available),
                     tuple(sorted(waste,key=order)),tuple(offsite),pending,remaining,used,tuple(retired),
                     tuple(paid),tuple(missed),tuple(resolved),tuple(grants),process,release,tuple(retirements),tuple(body_releases))
        snapshot(new_l)
        post_local=reach(committed,post_rays,committed_roles)
        fresh=tuple(packet(committed,new_l,post_rays,post_local,i,c.action,maintenance[i],grant_status[i])
                    if active[i] else None for i,c in enumerate(choices))
        ret=dict(kind="return",tick=t,source_sha256=before,request_sha256=req,native_return_sha256=native_sha,
                 committed_world_sha256=after,raw=raw(native),role_patch=role_patch,role_patch_sha256=h(role_patch),
                 active_at_start=active,geometry_gaps=geometry_gaps(native),swept_gap_hex=clears,checks=checks,
                 old_ledger_sha256=old_hash,ledger_sha256=ledger_hash(new_l),locations=locations(new_l),
                 station_pre=station_pre,station_post=station_post,due_events=due_events,grant_events=grant_events,
                 retirement_events=retirement_events,environment_events=environment_events,own_sha256=[h(own_data(p)) if p else None for p in fresh])
        owner_rows=[self.owner_row(t,i,p,post_rays[i],native_local[i],post_local[i])
                    for i,p in enumerate(fresh) if p is not None]
        return ret,owner_rows,committed,new_l,fresh,post_rays,post_local,terminals


def run():
    emit_bounded(dict(kind="law",q_hex=Q.hex(),dt_hex=DT.hex(),raw_order=IDS,
                      owner_pv_binding=dict(zip(OWNERS,range(2),strict=True)),material_order=MATERIALS,
                      ray_channel_order=CHANNELS,ray_offsets_q=OFFSETS,ray_range_q=64,
                      ray_entry=["distance_hex_or_NO_RETURN","nearest_ids"],reach_entry=[
                      "center_unique_candidate_or_null","owner_rest","material_role","material_rest",
                      "distance_ok","signed_gap_hex_or_null","eligible"],
                      initial_reserves=INITIAL_RESERVES,initial_stock=INITIAL_STOCK,initial_locked=INITIAL_LOCKED,
                      initial_tokens=TOKENS,cap=CAP,due_every=CADENCE,world_horizon=HORIZON,max_actual_batch_steps=BATCH_CAP,
                      swept_gap_order=[[name for j,name in enumerate(IDS) if j!=i] for i in range(2)],
                      geometry_pair_order=[(IDS[i],IDS[j]) for i,j in PAIR_ORDER],
                      source="prior committed own/world/ledger, actual native return and rest/reach, C passive station direct source",
                      order="old dues/capture or OFFSITE, old available token grant A-before-B, old waste process, old pending C release, prior-retired body release A-before-B after grants",
                      due_event_order=["owner","outcome","reserve_before","reserve_after","debit","paid_record_or_null","capture_channel_or_null"],
                      grant_event_order=["claim_source","owner","material","outcome","revalidated","stock_before","stock_after",
                                         "reserve_after_due_before_grant","reserve_after_grant","debit","credit","grant_record_or_null"],
                      paid_record=["source","payer","token","tick","location"],grant_record=["claim","source","owner","material","token","tick"],
                      process_record=["source","tick","entries","old_waste"],release_record=["source","process","tick","tokens"],
                      retirement_record=["source","owner","tick","pv","patch_sha256"],
                      body_release_record=["source","owner","token","tick","retired_tick","retirement_source","pv"],
                      body_release_event=["BODY_RELEASE","record","locked_before","locked_after","stock_before","stock_after"],
                      paid_id="h((PAID,t,owner,token,location,channel,oldworld,request,native,oldledger,ownhash,pre_reach_hash,post_reach_hash))",
                      grant_id="h((GRANT,claim_source,t,native,token))",
                      process_id="h((PROCESS2,t,oldworld,request,native,oldledger,(station_pre_hash,station_post_hash),entries))",
                      release_id="h((RELEASE,t,oldworld,request,native,oldledger,(station_pre_hash,station_post_hash),old_process_id,tokens))",
                      retirement_id="h((RETIRE,t,owner,oldworld,request,native,committed,oldledger,old_own_hash,missed_due_row_hash,individual_patch_hash,body_pv))",
                      body_release_id="h((BODY_RELEASE,t,owner,token,prior_retirement_id,prior_retired_tick,prior_body_pv,oldworld,request,native,committed,oldledger))",
                      source_pins={"E107":"cf2ea4bd1bc89ec728de364b3ab5f944f23ac77c2c9a1705f6c6a65a697cc906","E63":"775c9643ba57db7289b1f2f9cac9e0e5cbfbad58420d8f2cc9abe76b25c3abf3"},
                      ledger_delta="mount full Ledger; due append Paid/move token, missed/retired; grant append resolved and Grant/move FIFO; append retirement record; process old waste; release old pending; append BodyRelease/move old locked token to same retired body; locations/hash every return",
                      token_law="unique abstract locations Q6; cumulative paid separate; K2 finite exogenous abstract work; no historic spent relabel; no death-cut release",
                      private="original E105 select/Own, no token/payer/environment fields; grants never inspect payer provenance"))
    s=Session()
    while s.tick<BATCH_CAP and any(alive(s.l,i) for i in range(2)):
        s.step()
    l=s.l;guard=s.read_guard()
    active=tuple(alive(l,i) for i in range(2))
    expected_callbacks=sum(s.tick if t is None else t for t in l.retired)
    coherent=bool(s.tick==s.native_calls==l.tick and 0<s.tick<=BATCH_CAP and l.world_sha256==whash(s.w)
                  and s.callbacks==s.receipts==expected_callbacks and s.ray_count==24+12*s.callbacks
                  and s.terminal_receipts==len(l.retirements) and s.read_guard()==guard)
    # Actual evaluator-only lineage indices, never a policy or acceptance
    # target. Body-origin and processed-origin may be from different tokens.
    p,r=l.process,l.release
    body_pairs=[]
    for release in l.body_releases:
        for g in l.grants:
            if g.material!=release.owner or g.owner==release.owner or g.token!=release.token or g.tick<=release.tick:continue
            later=tuple(a for a in l.paid if a.payer==g.owner and a.token==g.token and a.tick>g.tick)
            if later:
                a=later[0]
                body_pairs.append((g.owner,g.token,release.source,g.source,g.tick,a.source,a.tick,a.location))
    processed_pairs=[]
    if r is not None:
        for g in l.grants:
            if g.material!="C" or g.token not in r.tokens or g.tick<=r.tick:continue
            later=tuple(a for a in l.paid if a.payer==g.owner and a.token==g.token and a.tick>g.tick)
            if later:
                a=later[0]
                processed_pairs.append((g.owner,g.token,r.source,g.source,g.tick,a.source,a.tick,a.location))
    same=tuple(o for o in OWNERS if any(x[0]==o for x in body_pairs) and any(x[0]==o for x in processed_pairs))
    # Stronger same-body-token processing is NOT implied by repayment of
    # two origins. Report only an actual matching paid entry, process/release
    # and later actual regrant of that exact token if naturally present.
    body_in_process=tuple(x for x in body_pairs if p is not None and any(e.source==x[5] and e.token==x[1] for e in p.entries))
    body_reacquired=tuple((x[1],x[5],r.source,g.source,g.owner,g.tick)
                         for x in body_in_process for g in l.grants
                         if r is not None and x[1] in r.tokens and g.token==x[1] and g.material=="C" and g.tick>r.tick)
    emit_bounded(dict(kind="summary",result="E122_INTEGRATED_MATERIAL_LINEAGE_RESULT_PENDING_EXTERNAL_AUDIT",
                      status="RIGHT_CENSORED_ACTIVE" if s.tick==BATCH_CAP and any(active) else "ACTUAL_ALL_TERMINAL_STOP",
                      active=active,actual_native_steps=s.native_calls,callbacks=s.callbacks,fresh_owner_receipts=s.receipts,
                      owner_packets=s.receipts+2,actual_rays=s.ray_count,terminal_receipts=s.terminal_receipts,
                      action_branch_counts=s.action_counts,grant_outcome_counts=s.outcome_counts,
                      actual_paid=len(l.paid),actual_grants=len(l.grants),missed=len(l.missed),
                      coherent_prefix=coherent,T0=bool(coherent and l.paid),T1=bool(l.body_releases),
                      T2=bool(p is not None and r is not None and l.k_used==2),T3=bool(same),
                      actual_retirements=l.retirements,actual_body_releases=l.body_releases,
                      body_origin_paid_pairs=body_pairs,processed_origin_paid_pairs=processed_pairs,same_recipient=same,
                      body_token_in_process=tuple((x[1],x[5]) for x in body_in_process),
                      body_token_processed_and_reacquired=body_reacquired,
                      stronger_same_token_status="OBSERVED" if body_reacquired else "NOT_OBSERVED",
                      final_locations=locations(l),final_ledger_sha256=ledger_hash(l),
                      scope="actual finite material lineage, independent current-only control; no efficacy, cognition or energy claim"))
