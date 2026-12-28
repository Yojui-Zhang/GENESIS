"""E124: source-bound conditional operation refusal and independent native life continuity."""
from base64 import b64encode
from hashlib import sha256
import json
import math
import struct
from typing import NamedTuple

import numpy as np
from genesis_lite.world.autonomy import AgentState
from genesis_lite.world.contracts import Definition, Environment, Keyframe, Object, Part, World
from genesis_lite.world.geometry import ReferenceGeometry
from genesis_lite.world.physics import ReferencePhysics
from genesis_lite.world.render import ReferenceRenderer
from genesis_lite.world.timeline import digest

Q,DT=1/64,1/32
HALF,ZERO=(8*Q,)*3,(0.,)*3
IDS,COORDS=("A","W","E","N","S","RN","RS","B","BN","BS"),((0,0),(-20,0),(20,0),(0,24),(0,-24),(0,44),(0,-44),(120,0),(140,240),(140,-240))
OWNERS=("A","B")
OWNER_INDEX=(0,7)
MATERIALS=(5,6,8,9)
STATIONS=((5,6),(8,9))
E103_SOURCE="f066e142eccc3ccadcfc4e250d11ff92a4dd7131f19d930319363987828f184e"
DIRS=((0,1),(1,0),(0,-1),(-1,0))
OFFSETS=(-8,0,8)
MOVES=tuple((6.*x,6.*y,0.) for x,y in DIRS)
H,PRESS,RELEASE,COLLECT_ONE=4,5,6,7
NOT_APPLIED=8  # generic own acknowledgement only, never a physical command
COMMANDS=MOVES+(ZERO,)*4
IDLE,OPENING,OPEN,CLOSING=0,1,2,3
W,E=1,2  # public local button directions, not mapped gate identity
N,S=1,2  # private observed axial directions, not evaluator gate indices or material IDs
CAP,CADENCE,HORIZON=2,16,48
INITIAL_STOCK=(1,2,2,1)
UNKNOWN,EMPTY_STOCK,AVAILABLE=0,1,2
RAW_CAP,PRE,RET,META,FINAL=448976,2048,6144,32768,8192
PAIRS=tuple((i,j) for i in range(len(IDS)) for j in range(i+1,len(IDS)))
used=meta_used=0


def canon(v):
    return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode("ascii")


def h(v): return sha256(canon(v)).hexdigest()
def bh(v): return sha256(v).hexdigest()
def b64(v): return b64encode(v).decode("ascii")


def emit(v,limit=8192):
    global used
    b=canon(v); n=len(b)+1
    assert n<=limit and used+n<=RAW_CAP
    used+=n
    print(b.decode("ascii"),flush=True)


def reserve(n):
    if used+n+FINAL>RAW_CAP:
        emit(["RESOURCE_CENSOR",used,n],FINAL)
        raise RuntimeError("RESOURCE_CENSOR")


def meta(v):
    global meta_used
    n=len(canon(v))+1
    assert meta_used+n<=META
    reserve(n); emit(v); meta_used+=n


def wd(w): return w.model_dump(mode="json")
def wh(w): return digest(wd(w))
def pv(w): return tuple(tuple(float(v) for v in (*o.position,*o.velocity)) for o in w.objects)
def raw(w): return b64(struct.pack(">60d",*(v for row in pv(w) for v in row)))


def qi(v):
    x=float(v)/Q
    assert math.isfinite(x) and x.is_integer()
    return int(x)


class LocalMaterial(NamedTuple):
    status:int
    stock:int|None

class Own(NamedTuple):
    tick:int
    pv:tuple
    bands:tuple  # actual q range or bounded MISS; no hit identity
    buttons:tuple  # true local W/E source eligibility, not wired gate
    phase:int
    previous:int|None
    ack:int  # generic PRESS or RELEASE acknowledgement
    reserve:int
    alive:bool
    materials:tuple
    maintenance:int
    grant:int
    renewed:bool

class Choice(NamedTuple):
    action:int
    target:int|None
    reason:str

class ConditionalPress(NamedTuple):
    action:int
    target:int
    reason:str
    fallback:int  # actor explicitly authorizes H only for unresolved valid prior source

class RefusedPress(NamedTuple):
    source:str
    ordinal:int
    source_tick:int
    target:int
    fallback:int

# 16B: W observed direction/date, E observed direction/date, own selected
# active button, actual observed open direction, EMPTY direction mask,
# N/S first qualifying EMPTY source ticks, accepted hub x/y biased q,
# N/S EMPTY own y biased q, one oldest-recheck used bit, 2 zero bytes. No evaluator mapping/IDs/stock.
EMPTY=bytes(16)

def mem(state):
    assert type(state) is bytes and len(state)==16 and state[13] in (0,1) and not any(state[14:])
    s=bytearray(state)
    assert all(s[i] in (0,N,S) for i in (0,2,5)) and s[4] in (0,W,E) and 0<=s[6]<=3
    assert all(s[i]<=HORIZON for i in (1,3,7,8))
    for i in (0,2):assert bool(s[i])==bool(s[i+1])
    assert bool(s[9])==bool(s[10])
    if s[9]:assert s[9]==s[10]==128 and s[4]
    if s[5]:assert s[4] and s[9]
    for direction,ti,yi in ((N,7,11),(S,8,12)):
        assert bool(s[6]&direction)==bool(s[ti])==bool(s[yi])
        if s[yi]:assert s[yi]==128+(24 if direction==N else -24)
    return s

def at(p,y):return p.pv[:3]==(0.,y*Q,1.) and p.pv[3:]==ZERO
def width(p,d):return all(v is None or 20<v<=64 for v in p.bands[d])
def at_hub(p,s):
    return bool(s[9] and s[10] and p.pv[:3]==((s[9]-128)*Q,(s[10]-128)*Q,1.) and p.pv[3:]==ZERO)

def opened(p):
    """Fresh actual finite open width at the hub, no hidden station identity."""
    if p.phase!=OPEN or not at(p,0):return 0
    n,s=p.bands[0],p.bands[2]
    if all(v is not None and 20<v<=64 for v in n) and all(v is not None and 0<v<=20 for v in s):return N
    if all(v is not None and 20<v<=64 for v in s) and all(v is not None and 0<v<=20 for v in n):return S
    return 0

def observe(p,state):
    """Only actual current receipt updates bounded private relation and exhaustion."""
    s=mem(state)
    assert type(p) is Own and p.pv[0]==0 and 0<=p.reserve<=CAP
    assert all(s[i]<=p.tick for i in (1,3,7,8))
    if not p.alive:return bytes(s)
    if p.ack==PRESS:
        assert p.previous==PRESS and p.phase==OPENING and s[4] and not s[5] and at(p,0)
        s[9],s[10]=qi(p.pv[0])+128,qi(p.pv[1])+128
    if p.ack==RELEASE:
        assert p.previous==RELEASE and p.phase==CLOSING and s[4] and at_hub(p,s)
    if p.ack==NOT_APPLIED:
        assert p.previous==H and p.phase==IDLE and at(p,0) and not s[4] and not s[5] and not s[9]
    if p.phase==IDLE:
        s[4]=s[5]=s[9]=s[10]=0
    if p.phase==OPEN and s[4] and not s[5] and at_hub(p,s):
        direction=opened(p)
        if direction:
            i=0 if s[4]==W else 2
            s[i],s[i+1]=direction,p.tick
            s[5]=direction
    # A MISS, open gate, or motion does not assert any stock. A negative is
    # recorded only at the same genuinely qualified current local axial face.
    for direction,d,ti,yi in ((N,0,7,11),(S,2,8,12)):
        m=p.materials[d]
        if m.status==AVAILABLE:assert not (s[6]&direction)
        if m.status==EMPTY_STOCK:
            assert s[5]==direction and p.phase==OPEN and p.pv[3:]==ZERO and m.stock==0
            y=qi(p.pv[1]);assert y==(24 if direction==N else -24)
            if not s[6]&direction:
                s[6]|=direction;s[ti]=p.tick;s[yi]=y+128
    mem(bytes(s))
    return bytes(s)

def select(p,state):
    """Current-only local facts plus bounded own actual historical associations."""
    s=mem(state)
    assert p.alive and p.pv[0]==0 and p.pv[3:] in (ZERO,MOVES[0],MOVES[2])
    assert all(s[i]<=p.tick for i in (1,3,7,8))
    if p.reserve==CAP:
        # Truthful local EMPTY may initiate a movement-only return through
        # the actually observed open corridor. FULL never presses, releases
        # or collects. Mid-return follows the stored actual source and hub.
        if p.phase==OPEN and s[5] and s[4] and s[9] and s[6]&s[5]:
            y=qi(p.pv[1]);home=s[10]-128
            source_y=s[11 if s[5]==N else 12]-128
            assert home!=source_y
            if y==home:
                return Choice(H,None,"FULL_BRAKE_HOME" if p.pv[3:]!=ZERO else "FULL"),bytes(s)
            if min(home,source_y)<=y<=max(home,source_y):
                source_d=0 if s[5]==N else 2
                if y==source_y and p.pv[3:]==ZERO:
                    m=p.materials[source_d]
                    if not (m.status==EMPTY_STOCK and m.stock==0):
                        return Choice(H,None,"FULL"),bytes(s)
                d=0 if home>y else 2
                if width(p,d) and p.pv[3:] in (ZERO,MOVES[d]):
                    return Choice(d,None,"FULL_EMPTY_RETURN_WIDTH"),bytes(s)
                if p.pv[3:]!=ZERO:return Choice(H,None,"FULL_BRAKE_RETURN"),bytes(s)
        return Choice(H,None,"FULL"),bytes(s)
    if p.reserve==0 and (p.tick+1)%CADENCE==0:return Choice(H,None,"ZERO_AT_DUE"),bytes(s)
    for d,m in enumerate(p.materials):
        if m.status==AVAILABLE:
            assert p.pv[3:]==ZERO and m.stock is not None and m.stock>0
            return Choice(COLLECT_ONE,d,"LOCAL_AVAILABLE"),bytes(s)
    if p.phase==IDLE:
        assert at(p,0) and not s[4]
        known=[b for b,i in ((W,0),(E,2)) if s[i] and not s[i]&s[6] and p.buttons[b-1]]
        unknown=[b for b,i in ((W,0),(E,2)) if not s[i] and p.buttons[b-1]]
        if known or unknown:
            b=(known or unknown)[0];s[4]=b
            return ConditionalPress(PRESS,b,"KNOWN_NOT_WITHDRAWN" if known else "UNKNOWN_TRY",H),bytes(s)
        # One bounded own oldest actual relation recheck, not an inferred
        # bijection. Both dated relations remain facts until fresh OPEN.
        eligible=[(s[i+1],b) for b,i in ((W,0),(E,2)) if s[i] and s[i]&s[6] and p.buttons[b-1]]
        if not s[13] and eligible and s[0] and s[2] and s[0]&s[6] and s[2]&s[6]:
            _,b=min(eligible);s[4]=b;s[13]=1
            return ConditionalPress(PRESS,b,"OLDEST_OWN_RECHECK",H),bytes(s)
        return None,bytes(s)
    if p.phase in (OPENING,CLOSING):return Choice(H,None,"WAIT_ACTUAL_GATE"),bytes(s)
    assert p.phase==OPEN
    if not s[5] or not s[4] or not s[9]:return None,bytes(s)
    if s[6]&s[5]:
        # Formerly qualified EMPTY location and stored actual hub. Return
        # needs current deficit; FULL/local AVAILABLE were handled above.
        if at_hub(p,s):
            if p.buttons[s[4]-1]:return Choice(RELEASE,s[4],"EMPTY_LOCAL_RELEASE"),bytes(s)
            return None,bytes(s)
        y=qi(p.pv[1]);home=s[10]-128
        if y==home:return Choice(H,None,"BRAKE_AT_HOME"),bytes(s)
        d=0 if home>y else 2
        if width(p,d) and p.pv[3:] in (ZERO,MOVES[d]):
            return Choice(d,None,"EMPTY_RETURN_WIDTH"),bytes(s)
        if p.pv[3:]!=ZERO:return Choice(H,None,"BRAKE_RETURN_WIDTH"),bytes(s)
        return None,bytes(s)
    # Actual observed open direction determines the corridor, not a specified
    # target pose. Progress solely with fresh width; brake when it ceases.
    d=0 if s[5]==N else 2
    if width(p,d) and p.pv[3:] in (ZERO,MOVES[d]):
        return Choice(d,None,"FRESH_OPEN_WIDTH"),bytes(s)
    if p.pv[3:]!=ZERO:return Choice(H,None,"BRAKE_LOCAL_PROBE"),bytes(s)
    return None,bytes(s)

def make_world():
    box=Definition(parts=[Part(id="body",primitive="box",half=HALF)])
    return World(definitions={"box":box},objects=[Object(id=name,kind="box",position=(x*Q,y*Q,1.),velocity=ZERO,
        mass=1,restitution=0,dynamic=i in (0,3,4,7),drive_acceleration=192,
        agent=AgentState(mode="idle") if i in OWNER_INDEX else None) for i,(name,(x,y)) in enumerate(zip(IDS,COORDS,strict=True))],
        dt=DT,environment=Environment(gravity=ZERO,ground_enabled=False))


def admit(w):
    assert w.version==2 and w.dt==DT and w.environment.gravity==ZERO and not w.environment.ground_enabled
    assert tuple(w.definitions)==("box",) and tuple(o.id for o in w.objects)==IDS
    d=w.definitions["box"]; p,=d.parts
    assert not d.joints and not d.emotion_motors and p.id=="body" and p.primitive=="box"
    assert p.half==HALF and p.visible and p.collision and p.offset==p.rotation==ZERO and p.joint is p.mesh is p.sdf is None
    for i,o in enumerate(w.objects):
        assert o.kind=="box" and o.dynamic==(i in (0,3,4,7)) and o.mass==1 and o.restitution==0 and o.drive_acceleration==192
        assert o.rotation==o.angular_velocity==ZERO and o.scale==(1.,)*3 and not o.motion_loop and not o.motors
        assert not o.part_materials and not o.morph_weights and o.position[2]==1 and o.velocity[2]==0
        assert all(math.isfinite(v) and (v/Q).is_integer() for v in (*o.position,*o.velocity))
        if i in OWNER_INDEX:
            assert o.agent is not None and o.agent.mode=="idle" and not o.agent.memory and o.agent.decisions==0 and o.agent.distance==0
            assert o.velocity in (ZERO,MOVES[0],MOVES[2])
            if i==0:assert o.position[0]==0 and qi(o.position[1]) in (-24,-12,0,12,24)
            else:assert o.position[0]==120*Q and qi(o.position[1]) in range(-240,241,12)
        else:
            assert o.agent is None
        if i in (1,2,5,6,8,9):
            assert not o.motion and o.motion_start==0 and o.velocity==ZERO and o.position==(COORDS[i][0]*Q,COORDS[i][1]*Q,1.)
        elif i in (3,4):
            assert o.position[1]==COORDS[i][1]*Q and qi(o.position[0]) in (0,12,24) and o.velocity in (ZERO,MOVES[1],MOVES[3])
        if o.motion:
            k,=o.motion
            assert k.time==0 and k.velocity in COMMANDS and not k.targets and o.motion_start/DT in range(HORIZON)


def gap(a,b): return max(abs(a.position[j]-b.position[j])-2*HALF[j] for j in range(3))


def swept(a,z,b,w):
    return max(max(min(b.position[j],w.position[j])-HALF[j]-(max(a.position[j],z.position[j])+HALF[j]),
                   min(a.position[j],z.position[j])-HALF[j]-(max(b.position[j],w.position[j])+HALF[j])) for j in range(3))


def sense(w,owner):
    assert owner in OWNER_INDEX
    before=wh(w); geo=ReferenceGeometry(); surfaces=[]
    for i,o in enumerate(w.objects):
        s,=geo.surfaces(o,w.definitions[o.kind])
        assert s.primitive=="box" and s.visible and s.collision and np.array_equal(s.center,np.asarray(o.position))
        assert np.array_equal(s.rotation,np.eye(3)) and np.array_equal(s.half,np.asarray(HALF))
        if i!=owner:surfaces.append((i,s))
    origin=np.asarray(w.objects[owner].position,dtype=float); bands=[]
    for dx,dy in DIRS:
        ray=np.array([[float(dx),float(dy),0.]])
        band=[]
        for off in OFFSETS:
            point=origin.copy(); point[0 if dx==0 else 1]+=off*Q
            readings=[]
            for i,s in surfaces:
                assert not (np.abs((point-s.center)@s.rotation)<=s.half+1e-5).all()
                t,_,_=ReferenceRenderer.hit(s,point,ray); v=float(t[0])
                assert not math.isnan(v) and v>1e-5
                readings.append((i,v))
            dist=min(v for _,v in readings)
            band.append((qi(dist),tuple(i for i,v in readings if v==dist)) if dist<=64*Q else (None,()))
        bands.append(tuple(band))
    assert wh(w)==before
    return tuple(bands)


def reach(w,bands):
    """Only actual unique local W/E station, own/rest positive gap qualifies."""
    out=[]; a=w.objects[0]
    for i,d in ((W,3),(E,1)):
        dist,ids=bands[d][1]
        g=qi(gap(a,w.objects[i])); rest=a.velocity==w.objects[i].velocity==ZERO
        valid=bool(ids==(i,) and rest and 8<dist<=12 and g>0 and a.position==(0.,0.,1.))
        out.append((i,g,rest,valid))
    return tuple(out)


def material_reach(w,bands,k):
    """Actual local resource authority; IDs never enter Own."""
    a=w.objects[OWNER_INDEX[k]];out=[]
    for b in bands:
        dist,ids=b[1];i=ids[0] if len(ids)==1 else None
        g=None if i is None else qi(gap(a,w.objects[i]))
        rest=i is not None and a.velocity==w.objects[i].velocity==ZERO
        valid=bool(i in STATIONS[k] and rest and 8<dist<=12 and g>0)
        out.append((i,rest,g,valid))
    return tuple(out)

class BOwn(NamedTuple):
    tick:int
    pv:tuple
    bands:tuple
    previous:int|None
    reserve:int
    alive:bool
    materials:tuple
    maintenance:int
    grant:int
    renewed:bool

# B's 8B: actual starting own y (signed q), last actual inbound heading,
# optional away preference after qualified EMPTY, actual EMPTY y/tick, pad.
BSTATE=struct.Struct(">hBBhBB")
def b_mem(state):
    assert type(state) is bytes and len(state)==BSTATE.size
    home,heading,away,empty_y,empty_tick,pad=BSTATE.unpack(state)
    assert home in range(-240,241,12) and empty_y in range(-240,241,12)
    assert heading in (0,N,S) and away in (0,N,S) and 0<=empty_tick<=HORIZON and pad==0
    if away:assert empty_tick
    return home,heading,away,empty_y,empty_tick

def b_state(p):
    assert p.tick==0 and p.previous is None and p.pv[3:]==ZERO
    return BSTATE.pack(qi(p.pv[1]),0,0,0,0,0)

def b_observe(p,state):
    home,heading,away,empty_y,empty_tick=b_mem(state)
    assert type(p) is BOwn and empty_tick<=p.tick and p.pv[3:] in (ZERO,MOVES[0],MOVES[2])
    if not p.alive:return state
    if p.previous in (0,2):
        assert p.pv[3:]==MOVES[p.previous]
        heading=N if p.previous==0 else S
    if p.reserve<CAP and any(m.status==EMPTY_STOCK for m in p.materials):
        assert p.pv[3:]==ZERO
        y=qi(p.pv[1])
        if empty_tick==0 or y!=empty_y:
            away=(S if heading==N else N if heading==S else (S if y>home else N if y<home else 0))
            empty_y,empty_tick=y,p.tick
    if any(m.status==AVAILABLE for m in p.materials):
        away=0
    return BSTATE.pack(home,heading,away,empty_y,empty_tick,0)

def b_select(p,state):
    """Own need, actual local source/width, no dock goal or relay input."""
    home,heading,away,empty_y,empty_tick=b_mem(state)
    assert type(p) is BOwn and p.alive and empty_tick<=p.tick
    assert p.pv[3:] in (ZERO,MOVES[0],MOVES[2])
    if p.reserve==CAP:return Choice(H,None,"FULL"),state
    if p.reserve==0 and (p.tick+1)%CADENCE==0:return Choice(H,None,"ZERO_AT_DUE"),state
    for d,m in enumerate(p.materials):
        if m.status==AVAILABLE:
            assert p.pv[3:]==ZERO and m.stock is not None and m.stock>0
            return Choice(COLLECT_ONE,d,"LOCAL_AVAILABLE"),state
    # Side central face is only a reason to brake, never a claim/stock cue.
    if p.pv[3:]!=ZERO and any(v is not None and 8<v<=12 for v in (p.bands[1][1],p.bands[3][1])):
        return Choice(H,None,"BRAKE_SIDE_SOURCE"),state
    y=qi(p.pv[1])
    clear=[d for d in (0,2) if -240<=y+(12 if d==0 else -12)<=240 and width(p,d)]
    if not clear:
        if p.pv[3:]!=ZERO:return Choice(H,None,"BRAKE_WIDTH_OR_ENVELOPE"),state
        return None,state
    if any(m.status==EMPTY_STOCK for m in p.materials):
        assert p.pv[3:]==ZERO and empty_tick and y==empty_y
        d=0 if away==N else 2 if away==S else None
        if d in clear:return Choice(d,None,"EMPTY_AWAY_EXPLORATION"),state
        return None,state
    if p.pv[3:]!=ZERO:
        d=0 if p.pv[3:]==MOVES[0] else 2
        if d in clear:return Choice(d,None,"CURRENT_HEADING_WIDTH"),state
        return Choice(H,None,"BRAKE_WIDTH_OR_ENVELOPE"),state
    if away:
        d=0 if away==N else 2
        if d in clear:return Choice(d,None,"RETAINED_AWAY_WIDTH"),state
    d=min(clear,key=lambda x:(float("inf") if p.bands[x][1] is None else p.bands[x][1],x))
    return Choice(d,None,"FRESH_AXIAL_WIDTH"),state

class Circuit(NamedTuple):
    tick:int
    world:str
    phase:int
    stage:int
    button:int
    gate:int  # evaluator-only physical wiring
    open_tick:int|None
    latch:tuple|None  # actual prior sampled mode and sample hash
    accepted:tuple  # source, op, button, gate, commit tick, sample hash or null

def wired(button,mode):
    assert button in (W,E) and mode in (0,1)
    return (3 if button==W else 4) if mode==0 else (4 if button==W else 3)

def ch(c):
    assert 0<=c.tick<=HORIZON and c.phase in (IDLE,OPENING,OPEN,CLOSING) and c.stage in (0,1,2)
    assert len({x[0] for x in c.accepted})==len(c.accepted)<=12
    assert all(a in (PRESS,RELEASE) and b in (W,E) and g in (3,4) and 0<t<=c.tick and (samp is not None)==(a==PRESS)
               for src,a,b,g,t,samp in c.accepted)
    times=tuple(x[4] for x in c.accepted)
    assert times==tuple(sorted(set(times))) and all(b-a>=4 for a,b in zip(times,times[1:]))
    if c.phase==IDLE:
        assert c.stage==0 and c.button==c.gate==0 and c.open_tick is None and c.latch is None
    else:
        assert c.latch is not None and c.gate==wired(c.button,c.latch[0]) and c.accepted
        assert c.accepted[-1][2:4]==(c.button,c.gate)
        assert c.accepted[-1][1]==(RELEASE if c.phase==CLOSING else PRESS)
        press=c.accepted[-2] if c.phase==CLOSING else c.accepted[-1]
        assert press[1:4]==(PRESS,c.button,c.gate) and press[5]==c.latch[1]
        if c.phase==OPEN:assert c.stage==0 and 0<c.open_tick<=c.tick
        elif c.phase==OPENING:assert c.open_tick is None
        else:assert 0<c.open_tick<=c.tick
    return h(c)

class Ledger(NamedTuple):
    tick:int
    world:str
    initial:tuple
    stock:tuple
    reserve:tuple
    spent:tuple
    alive:tuple
    paid:tuple
    missed:tuple
    accepted:tuple  # source, owner, material index, actual grant tick

def ledger_hash(l):
    assert l.initial==INITIAL_STOCK and 0<=l.tick<=HORIZON and len(l.stock)==4
    assert all(len(x)==2 for x in (l.reserve,l.spent,l.alive,l.paid,l.missed))
    assert all(type(v) is int and v>=0 for v in l.stock)
    assert sum(l.stock)+sum(l.reserve)+sum(l.spent)==8
    assert len({x[0] for x in l.accepted})==len(l.accepted)<=6
    assert len({(x[1],x[3]) for x in l.accepted})==len(l.accepted)
    assert all(owner in OWNERS and i in STATIONS[OWNERS.index(owner)] and 0<t<=l.tick for s,owner,i,t in l.accepted)
    for j,i in enumerate(MATERIALS):assert l.stock[j]+sum(x[2]==i for x in l.accepted)==l.initial[j]
    dues=tuple(range(CADENCE,l.tick+1,CADENCE))
    for k,owner in enumerate(OWNERS):
        assert 0<=l.reserve[k]<=CAP and l.reserve[k]==1+sum(x[1]==owner for x in l.accepted)-l.spent[k]
        assert l.spent[k]==len(l.paid[k]) and l.paid[k]==(dues if l.alive[k] else dues[:-1])
        assert l.alive[k]==(l.missed[k] is None)
        if not l.alive[k]:assert l.missed[k]==l.tick and l.tick%CADENCE==0 and l.reserve[k]==0
    return h(l)

def packet(w,c,l,bands,local,materials,k,previous=None,ack=0,maintenance=0,grant=0,renewed=False):
    assert wh(w)==c.world==l.world and c.tick==l.tick
    chs=[]
    for i,rest,g,valid in materials:
        stock=l.stock[MATERIALS.index(i)] if valid else None
        chs.append(LocalMaterial(UNKNOWN if stock is None else AVAILABLE if stock else EMPTY_STOCK,stock))
    body=pv(w)[OWNER_INDEX[k]]
    ranges=tuple(tuple(r[0] for r in band) for band in bands)
    if k==0:
        return Own(c.tick,body,ranges,tuple(x[3] for x in local),c.phase,previous,ack,
                   l.reserve[k],l.alive[k],tuple(chs),maintenance,grant,renewed)
    return BOwn(c.tick,body,ranges,previous,l.reserve[k],l.alive[k],tuple(chs),maintenance,grant,renewed)

class DockGrant(NamedTuple):
    source:str
    tick:int
    pv:tuple
    ray:tuple
    world:str
    own_sha:str
    ledger_sha:str

class RelaySample(NamedTuple):
    mode:int|None
    y:int
    rest:bool
    ray:tuple
    pv:tuple
    tick:int
    own_sha:str
    receipt:DockGrant|None

def qualified_dock(w,ray,local):
    # Exact E103 physical source (indices shifted for explicit fixture).
    b=w.objects[7];y=qi(b.position[1])
    if y not in (-240,240) or b.velocity!=ZERO or b.position[0]!=120*Q or b.position[2]!=1:return 0
    marker=8 if y==240 else 9
    if ray==(12,(marker,)) and qi(gap(b,w.objects[marker]))==4 and w.objects[marker].velocity==ZERO and local[1]==(marker,True,4,True):
        return y
    return 0

def relay(w,l,bp,ray,local,receipt):
    # Only prior committed actual B geometry and actual B grant history.
    b=w.objects[7];y=qi(b.position[1]);body=pv(w)[7]
    assert b.position[0]==120*Q and b.position[2]==1 and y in range(-240,241,12)
    assert b.velocity in (ZERO,MOVES[0],MOVES[2]) and body==bp.pv and bp.tick==l.tick
    assert bp.bands[1][1]==ray[0] and l.world==wh(w)
    mode=None
    if y<=216:mode=0
    elif qualified_dock(w,ray,local)==240 and receipt is not None and receipt.pv==body and receipt.ray==ray:
        assert (receipt.source,"B",8,receipt.tick) in l.accepted and 0<receipt.tick<=l.tick
        mode=1
    return RelaySample(mode,y,b.velocity==ZERO,ray,body,l.tick,h(bp),receipt)

def digest64(s):
    return type(s) is str and len(s)==64 and all(x in "0123456789abcdef" for x in s)

def prior_relay(w,c,l,bp,bands,local,receipt,receipt_sha):
    # Newly continuable UNKNOWN must not be a stale/malformed history or
    # an invalid prior packet. No fresh rendering: all values are retained
    # actual prior committed native source, as in original E121.
    assert type(bp) is BOwn and bp.alive and l.alive[1]
    assert bp.tick==c.tick==l.tick and c.world==l.world==wh(w)
    assert local==material_reach(w,bands,1)
    ray=bands[1][1];dist,ids=ray
    assert type(ids) is tuple and len(set(ids))==len(ids) and all(type(i) is int and i in range(len(IDS)) and i!=7 for i in ids)
    assert (dist is None and not ids) or (type(dist) is int and 0<dist<=64 and bool(ids))
    assert bp.bands[1][1]==dist and bp.pv==pv(w)[7]
    previous=tuple((src,t) for src,owner,mat,t in l.accepted if owner=="B" and mat==8)
    if not previous:
        assert receipt is None and receipt_sha is None
    else:
        assert type(receipt) is DockGrant and digest64(receipt_sha) and h(receipt)==receipt_sha
        assert all(digest64(x) for x in (receipt.source,receipt.world,receipt.own_sha,receipt.ledger_sha))
        assert type(receipt.tick) is int and 0<receipt.tick<=l.tick and previous[-1]==(receipt.source,receipt.tick)
        assert receipt.pv==(120*Q,240*Q,1.,*ZERO) and receipt.ray==(12,(8,))
    sample=relay(w,l,bp,ray,local,receipt)
    assert type(sample) is RelaySample and sample.mode in (None,0,1)
    return sample

def local_conditional(c,l,p,local,choice):
    # Before sampling the evaluator relay, all owner-side authority must
    # already be satisfied. Invalid local or malformed requests hard-stop.
    assert type(choice) is ConditionalPress and choice.action==PRESS and choice.fallback==H
    b=choice.target
    assert b in (W,E) and p.buttons[b-1] and local[b-1][0]==b and local[b-1][3] and at(p,0)
    assert type(p) is Own and p.tick==l.tick==c.tick and p.phase==c.phase==IDLE
    assert p.alive and l.alive[0] and p.reserve==l.reserve[0]<CAP
    assert not (p.reserve==0 and (p.tick+1)%CADENCE==0)
    assert c.button==c.gate==0 and c.stage==0 and c.open_tick is None and c.latch is None

def refused_source(c,l,p,local,choice,sample,oldstate,selected,req,ordinal):
    local_conditional(c,l,p,local,choice)
    assert type(sample) is RelaySample and sample.mode is None and sample.tick==c.tick
    assert digest64(req) and type(ordinal) is int and 1<=ordinal<=HORIZON
    mem(oldstate);mem(selected)
    sid=h(("REFUSED_PRESS",ordinal,choice,p.tick,c.world,ch(c),ledger_hash(l),h(p),h(sample),
           bh(oldstate),bh(selected),req))
    assert all(sid!=x[0] for x in c.accepted)
    return RefusedPress(sid,ordinal,p.tick,choice.target,H)


def both_closed(w):return all(w.objects[i].position[0]==0 and w.objects[i].velocity==ZERO for i in (3,4))

def physical_phase(w,c):
    if c.phase==IDLE:return both_closed(w)
    g=w.objects[c.gate];other=w.objects[7-c.gate]
    if other.position[0]!=0 or other.velocity!=ZERO:return False
    if c.phase==OPEN:return g.position[0]==24*Q and g.velocity==ZERO
    q=12*c.stage if c.phase==OPENING else 24-12*c.stage
    v=ZERO if c.stage==0 else MOVES[1 if c.phase==OPENING else 3]
    return g.position[0]==q*Q and g.velocity==v

def op_source(c,l,p,local,choice,sample):
    a,b,_=choice
    assert a in (PRESS,RELEASE) and b in (W,E) and p.buttons[b-1] and local[b-1][3] and at(p,0)
    assert p.alive and p.reserve==l.reserve[0]<CAP
    assert (a==PRESS and c.phase==IDLE and sample is not None and sample.mode in (0,1)) or (
           a==RELEASE and c.phase==OPEN and c.button==b and sample is None)
    sid=h(("A",a,b,p.tick,c.world,ch(c),ledger_hash(l),h(p),None if sample is None else h(sample)))
    assert all(sid!=x[0] for x in c.accepted)
    return sid

def collect_source(l,p,materials,k,d):
    i,rest,g,valid=materials[d]
    assert l.alive[k] and p.alive and p.reserve==l.reserve[k]<CAP and valid and rest and g>0 and i in STATIONS[k]
    assert p.materials[d].status==AVAILABLE and p.materials[d].stock==l.stock[MATERIALS.index(i)]>0
    sid=h((OWNERS[k],"COLLECT_ONE",d,i,p.tick,l.world,ledger_hash(l),h(p)))
    assert all(sid!=x[0] for x in l.accepted)
    return sid,i

class Trial:
    def __init__(self):
        self.w=make_world();self.physics=ReferencePhysics();admit(self.w)
        sha=wh(self.w)
        self.c=Circuit(0,sha,IDLE,0,0,0,None,None,())
        self.l=Ledger(0,sha,INITIAL_STOCK,INITIAL_STOCK,(1,1),(0,0),(True,True),((),()),(None,None),())
        self.bands=tuple(sense(self.w,i) for i in OWNER_INDEX)
        self.local=reach(self.w,self.bands[0]);self.materials=tuple(material_reach(self.w,b,k) for k,b in enumerate(self.bands))
        self.own=tuple(packet(self.w,self.c,self.l,self.bands[k],self.local,self.materials[k],k) for k in range(2))
        self.states=(observe(self.own[0],EMPTY),b_state(self.own[1]))
        self.dock=None;self.dock_sha=None;self.refused_count=0;self.stop_reason=None
        endpoints=tuple(qi(gap(self.w.objects[i],self.w.objects[j])) for i,j in PAIRS)
        assert len(endpoints)==45 and all(x>0 for x in endpoints)
        meta(["M",sha,raw(self.w),self.c,ch(self.c),self.l,ledger_hash(self.l),self.own,[h(p) for p in self.own],
              [b64(x) for x in self.states],[bh(x) for x in self.states],self.bands,self.local,self.materials,endpoints])

    def step(self):
        c,l,w,own,states=self.c,self.l,self.w,self.own,self.states
        p,bp=own
        assert c.tick==l.tick==p.tick==bp.tick<HORIZON and all(l.alive) and all(x.alive for x in own)
        assert c.world==l.world==wh(w) and physical_phase(w,c)
        assert self.local==reach(w,self.bands[0])
        assert self.materials==tuple(material_reach(w,b,k) for k,b in enumerate(self.bands))
        for k,q in enumerate(own):
            assert q==packet(w,c,l,self.bands[k],self.local,self.materials[k],k,q.previous,
                             q.ack if k==0 else 0,q.maintenance,q.grant,q.renewed)
        achoice,aselected=select(p,states[0]);bchoice,bselected=b_select(bp,states[1])
        choices=(achoice,bchoice);selected=(aselected,bselected)
        if any(x is None for x in choices):
            self.stop_reason="UNKNOWN_NO_SUPPORTED_ACTION"
            meta(["UNKNOWN_STOP",c.tick,c.world,ch(c),ledger_hash(l),[h(q) for q in own],[bh(s) for s in states],
                  choices,[b64(x) for x in selected],self.stop_reason])
            return False
        assert type(bchoice) is Choice
        ba,bb,_=bchoice
        assert ba in (0,2,H,COLLECT_ONE)
        if ba in (0,2):
            assert width(bp,ba) and bp.pv[3:] in (ZERO,MOVES[ba])
            assert -240<=qi(bp.pv[1])+(12 if ba==0 else -12)<=240
        if ba in (0,2,H):assert bb is None
        if ba==COLLECT_ONE:assert bb in range(4)
        sample=None;refused=False
        if type(achoice) is ConditionalPress:
            local_conditional(c,l,p,self.local,achoice)
            assert both_closed(w)
            sample=prior_relay(w,c,l,bp,self.bands[1],self.materials[1],self.dock,self.dock_sha)
            if sample.mode is None:
                refused=True
                effective_a=Choice(achoice.fallback,None,"CONDITIONAL_FALLBACK")
            else:
                effective_a=Choice(achoice.action,achoice.target,achoice.reason)
        else:
            assert type(achoice) is Choice and achoice.action!=PRESS
            effective_a=achoice
        a,b,_=effective_a
        assert a in (0,2,H,PRESS,RELEASE,COLLECT_ONE)
        if p.reserve==CAP:assert a in (0,2,H)
        if a in (0,2):assert c.phase==OPEN and width(p,a) and p.pv[3:] in (ZERO,MOVES[a])
        if a in (0,2,H):assert b is None
        if a==COLLECT_ONE:assert b in range(4)
        sid=op_source(c,l,p,self.local,effective_a,sample) if a in (PRESS,RELEASE) else None
        effective=(effective_a,bchoice)
        srcs=tuple(collect_source(l,q,self.materials[k],k,chc.target) if chc.action==COLLECT_ONE else None
                   for k,(q,chc) in enumerate(zip(own,effective,strict=True)))
        if a==RELEASE:assert physical_phase(w,c)
        gcmd=None;request=w.model_copy(deep=True)
        for i,act in zip(OWNER_INDEX,(a,ba),strict=True):
            request.objects[i].motion=[Keyframe(time=0,velocity=COMMANDS[act])]
            request.objects[i].motion_start=c.tick*DT
        if c.phase in (OPENING,CLOSING):
            gcmd=(c.gate,H if c.stage==2 else 1 if c.phase==OPENING else 3)
            request.objects[gcmd[0]].motion=[Keyframe(time=0,velocity=COMMANDS[gcmd[1]])]
            request.objects[gcmd[0]].motion_start=c.tick*DT
        x,y=wd(w),wd(request)
        for i in (*OWNER_INDEX,gcmd[0]) if gcmd else OWNER_INDEX:
            x["objects"][i]["motion"]=y["objects"][i]["motion"]
            x["objects"][i]["motion_start"]=y["objects"][i]["motion_start"]
        assert x==y and raw(w)==raw(request) and self.c is c and self.l is l and self.states is states
        req=wh(request);reserve(PRE+RET)
        refusal=None
        if refused:
            assert a==H and gcmd is None and sid is None and srcs[0] is None
            refusal=refused_source(c,l,p,self.local,achoice,sample,states[0],aselected,req,self.refused_count+1)
        emit(["P",c.tick+1,c.world,req,ch(c),ledger_hash(l),[h(q) for q in own],[bh(s) for s in states],
              [b64(x) for x in selected],[bh(x) for x in selected],choices,sid,srcs,gcmd,sample,(a,ba),refusal],PRE)
        try:result=self.physics.step(request,c.tick*DT)
        except Exception as exc:
            emit(["NATIVE_EXCEPTION",c.tick+1,req,type(exc).__name__],RET);raise
        after=wh(result);actual=raw(result)
        endpoints=gaps=bands=local=materials=None
        try:
            admit(result)
            endpoints=tuple(qi(gap(result.objects[i],result.objects[j])) for i,j in PAIRS)
            gaps=tuple(qi(swept(w.objects[i],result.objects[i],w.objects[j],result.objects[j])) for i,j in PAIRS)
            x,y=wd(request),wd(result)
            for u,v in zip(x["objects"],y["objects"],strict=True):u["position"],u["velocity"]=v["position"],v["velocity"]
            assert result is not w and result is not request and wh(w)==c.world and wh(request)==req and x==y
            for i,(o,z) in enumerate(zip(w.objects,result.objects,strict=True)):
                v=COMMANDS[a] if i==0 else COMMANDS[ba] if i==7 else COMMANDS[gcmd[1]] if gcmd is not None and i==gcmd[0] else ZERO
                assert z.position==tuple(o.position[j]+v[j]*DT for j in range(3)) and z.velocity==v
            assert len(endpoints)==len(gaps)==45 and all(g>0 for g in endpoints+gaps)
            bands=tuple(sense(result,i) for i in OWNER_INDEX)
            local=reach(result,bands[0]);materials=tuple(material_reach(result,b,k) for k,b in enumerate(bands))
            if sid is not None:
                # Revalidate actual prior sample only; B's new location
                # cannot rewrite the gate mapping accepted from old state.
                if sample is not None:assert prior_relay(w,c,l,bp,self.bands[1],self.materials[1],self.dock,self.dock_sha)==sample
                assert op_source(c,l,p,self.local,effective_a,sample)==sid and local[b-1][3]
                assert w.objects[0].position==result.objects[0].position and w.objects[0].velocity==result.objects[0].velocity==ZERO
                assert physical_phase(result,c)
            if refusal is not None:
                # Revalidate the SAME prior sample and authorization, never
                # let B's current physical effect retroactively authorize.
                assert prior_relay(w,c,l,bp,self.bands[1],self.materials[1],self.dock,self.dock_sha)==sample
                assert refusal==refused_source(c,l,p,self.local,achoice,sample,states[0],aselected,req,self.refused_count+1)
                assert local[achoice.target-1][3] and gcmd is None and sid is None and srcs[0] is None
                assert pv(w)[0]==pv(result)[0] and pv(w)[3:5]==pv(result)[3:5]
                assert both_closed(result) and physical_phase(result,c)
            for k,src in enumerate(srcs):
                if src is not None:
                    d=effective[k].target;i=OWNER_INDEX[k]
                    assert collect_source(l,own[k],self.materials[k],k,d)==src
                    assert materials[k][d][3] and materials[k][d][0]==src[1]
                    assert w.objects[i].position==result.objects[i].position and w.objects[i].velocity==result.objects[i].velocity==ZERO
        except Exception as exc:
            emit(["INVALID_NATIVE_RETURN",c.tick+1,req,after,actual,endpoints,gaps,bands,local,materials,type(exc).__name__],RET);raise
        t=c.tick+1;events=[];cc=ll=fresh=dock_update=None;due_events=[];grant_events=[]
        try:
            phase,stage,button,gate=c.phase,c.stage,c.button,c.gate
            op,latch,accepted=c.open_tick,c.latch,c.accepted;ack=0
            if refusal is not None:
                assert refused and a==H and sample.mode is None and c.phase==IDLE
                ack=NOT_APPLIED;events.append(("REFUSED_PRESS",refusal,ack))
            elif a==PRESS:
                assert sample is not None and sample.mode in (0,1)
                button=b;gate=wired(b,sample.mode);phase,stage=OPENING,0;op=None
                latch=(sample.mode,h(sample))
                accepted+=((sid,a,b,gate,t,latch[1]),);ack=PRESS;events.append(("PRESS",sid,b,gate,t,latch))
            elif a==RELEASE:
                phase,stage=CLOSING,0
                accepted+=((sid,a,b,gate,t,None),);ack=RELEASE;events.append(("RELEASE",sid,b,gate,t,latch))
            elif c.phase in (OPENING,CLOSING):
                if c.stage<2:stage+=1
                elif c.phase==OPENING:
                    phase,stage=OPEN,0;op=t;events.append(("OPEN",gate,t,latch))
                else:
                    assert both_closed(result) and result.objects[0].position==(0.,0.,1.) and result.objects[0].velocity==ZERO
                    events.append(("CLOSED",button,gate,t,latch))
                    phase,stage,button,gate=IDLE,0,0,0;op=None;latch=None
            cc=Circuit(t,after,phase,stage,button,gate,op,latch,accepted)
            if refusal is not None:
                assert cc[2:]==c[2:]  # only actual world/tick advance
            assert physical_phase(result,cc)
            newc=ch(cc)
            # All actual due debits before either independently valid grant.
            reserves=list(l.reserve);spent=list(l.spent);alive=list(l.alive);paid=list(l.paid);missed=list(l.missed)
            stocks=list(l.stock);grants=l.accepted
            maintenance=[0,0];outcome=[0,0]
            if t%CADENCE==0:
                for k,owner in enumerate(OWNERS):
                    r=reserves[k]
                    if r:
                        reserves[k]-=1;spent[k]+=1;paid[k]+=(t,);maintenance[k]=1
                    else:alive[k]=False;missed[k]=t;maintenance[k]=2
                    due_events.append(("DUE",owner,t,maintenance[k],r,reserves[k],l.spent[k],spent[k]))
            for k,src in enumerate(srcs):
                if src is None:continue
                gs,i=src;j=MATERIALS.index(i)
                before_stock=stocks[j];before_reserve=reserves[k]
                if not alive[k]:outcome[k]=2
                elif reserves[k]==CAP:outcome[k]=3
                elif stocks[j]==0:outcome[k]=4
                else:
                    stocks[j]-=1;reserves[k]+=1;grants+=((gs,OWNERS[k],i,t),);outcome[k]=1
                grant_events.append(("GRANT",gs,OWNERS[k],i,t,outcome[k],before_stock,stocks[j],before_reserve,reserves[k]))
            ll=Ledger(t,after,l.initial,tuple(stocks),tuple(reserves),tuple(spent),tuple(alive),tuple(paid),tuple(missed),grants)
            newl=ledger_hash(ll)
            renewed=tuple(bool(maintenance[k]==1 and l.reserve[k]==CAP and reserves[k]<CAP and alive[k]) for k in range(2))
            fresh=tuple(packet(result,cc,ll,bands[k],local,materials[k],k,effective[k].action,ack if k==0 else 0,
                               maintenance[k],outcome[k],renewed[k]) for k in range(2))
            newstates=(observe(fresh[0],states[0] if refusal is not None else selected[0]),b_observe(fresh[1],selected[1]))
            if refusal is not None:
                assert fresh[0].ack==NOT_APPLIED and fresh[0].previous==H and newstates[0]==states[0]
                assert fresh[0].grant==0 and all(x[2]!="A" for x in grant_events)
            if phase==OPEN and c.phase==OPENING:events.append(("OWN_OPEN_EFFECT",opened(fresh[0]),t,h(fresh[0])))
            # This evaluator-only proof exists only on an actual accepted BN
            # grant from B's lawful private local source and native rest.
            if outcome[1]==1 and srcs[1][1]==8:
                assert qualified_dock(result,bands[1][1][1],materials[1])==240
                dock_update=DockGrant(srcs[1][0],t,fresh[1].pv,bands[1][1][1],after,h(fresh[1]),newl)
        except Exception as exc:
            emit(["INVALID_COMMIT",t,req,after,actual,bands,local,materials,endpoints,gaps,events,
                  None if cc is None else (cc.phase,cc.stage,cc.button,cc.gate,cc.open_tick,cc.latch),
                  None if ll is None else (ll.stock,ll.reserve,ll.spent,ll.alive,ll.paid,ll.missed),
                  due_events,grant_events,fresh,dock_update,type(exc).__name__],RET);raise
        compact=(phase,stage,button,gate,op,latch)
        lc=(ll.stock,ll.reserve,ll.spent,ll.alive,ll.paid,ll.missed)
        emit(["R",t,after,newc,newl,[h(q) for q in fresh],actual,bands,local,materials,endpoints,gaps,
              compact,events,lc,due_events,grant_events,fresh,[b64(s) for s in newstates],[bh(s) for s in newstates],dock_update],RET)
        self.w,self.c,self.l,self.own,self.states,self.bands,self.local,self.materials=result,cc,ll,fresh,newstates,bands,local,materials
        if dock_update is not None:
            self.dock=dock_update;self.dock_sha=h(dock_update)
        if refusal is not None:self.refused_count+=1
        return True

    def end(self):
        c,l=self.c,self.l
        if self.stop_reason is None:self.stop_reason="CAP" if l.tick==HORIZON and all(l.alive) else "TERMINAL"
        assert self.stop_reason!="TERMINAL" or not all(l.alive)
        return (c.tick,self.stop_reason,c,l,ch(c),ledger_hash(l),[h(q) for q in self.own],
                [b64(s) for s in self.states],[bh(s) for s in self.states],raw(self.w),self.dock,self.refused_count)

def run():
    meta(["LAW",124,IDS,COORDS,DIRS,OFFSETS,Q,DT,HORIZON,CAP,CADENCE,INITIAL_STOCK,PAIRS,E103_SOURCE,
          "P:tick,oldworld,request,oldcircuit,oldledger,own_sha[AB],state_sha[AB],selected[AB],selected_sha[AB],requested_choices[AB],op_source,collect_sources[AB],gate_track,prior_relay_sample,effective_actions[AB],refusal_or_null",
          "R:tick,returnedworld,newcircuit,newledger,own_sha[AB],pv60f64be,bands[AB],A_button_reach,material_reach[AB],endpoint45,swept45,compact_circuit,events,compact_ledger,due_events,grant_events,own[AB],states[AB],state_sha[AB],actual_new_BN_grant_proof",
          "Circuit:tick,world,phase,stage,button,gate,open_tick,latch,accepted[source,op,button,gate,tick,sample_sha_or_null]; compact:phase,stage,button,gate,open_tick,latch. Normal/cross sampled from prior B source only; latch=[mode,sample_sha].",
          "Ledger:tick,world,initial,stock,reserve[AB],spent[AB],alive[AB],paid[AB],missed[AB],accepted[source,owner,material,tick]; compact:stock,reserve,spent,alive,paid,missed. Q8 all stocks+reserves+spent, all dues before grants.",
          "A Own:tick,pv,bands,buttons,phase,previous,ack,reserve,alive,materials[0 unknown/1 empty/2 available,stock],maintenance,grant,renewed. B Own:tick,pv,bands,previous,reserve,alive,materials,maintenance,grant,renewed.",
          "A16:W map/date,E map/date,active,observed,EMPTY mask,N/S EMPTY ticks,hub x/y biased q,N/S EMPTY own y biased q,recheck used,pad2. B8 >hBBhBB actual start y,actual heading,away preference,EMPTY y/tick,pad. No evaluator gate mapping or shared source to either policy.",
          "RelaySample:mode,y,rest,current central E ray,current B PV,current tick,B own sha,prior actual BN grant proof. DockGrant:source,tick,PV,ray,world,own_sha,ledger_sha. No sample recast after current native effect.",
          "ConditionalPress requested tuple: PRESS,target,own reason,H fallback. RefusedPress: source,ordinal,source_tick,target,H fallback; source=h((REFUSED_PRESS,ordinal,conditional_choice,prior_tick,prior_world,prior_circuit_sha,prior_ledger_sha,prior_A_own_sha,prior_sample_sha,old_A_state_sha,selected_A_state_sha,effective_native_request_sha)). R REFUSED_PRESS event plus generic A NOT_APPLIED(8) ack/previous H. No accepted op ID or gate effect; restore old A state. Fresh FULL true EMPTY return is movement-only; FULL H at hub, never operation/collection."])
    c=Trial()
    # Ten-body template can exceed one row. Preserve exactly the original
    # canonical world by a header and one indexed full object per raw row.
    template=wd(c.w);objects=template.pop("objects");world_sha=wh(c.w)
    meta(["WORLD_TEMPLATE_HEADER",world_sha,template,len(objects)])
    for i,o in enumerate(objects):meta(["WORLD_TEMPLATE_OBJECT",world_sha,i,o])
    while c.c.tick<HORIZON and all(c.l.alive):
        if not c.step():break
    assert c.c.tick<=48
    emit(dict(kind="summary",result="E124_UNRESOLVED_OPERATION_CONTINUITY_COMPLETE_PENDING_EXTERNAL_AUDIT",native_steps=c.c.tick,actual_refusals=c.refused_count,end=c.end()),FINAL)
