"""E120: actual finite life need invokes existing native switch/gate mechanism."""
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
IDS,COORDS=("A","W","E","N","S","RN","RS"),((0,0),(-20,0),(20,0),(0,24),(0,-24),(0,44),(0,-44))
DIRS=((0,1),(1,0),(0,-1),(-1,0))
OFFSETS=(-8,0,8)
MOVES=tuple((6.*x,6.*y,0.) for x,y in DIRS)
H,PRESS,RELEASE,COLLECT_ONE=4,5,6,7
COMMANDS=MOVES+(ZERO,)*4
IDLE,OPENING,OPEN,CLOSING=0,1,2,3
W,E=1,2  # public local button directions, not mapped gate identity
N,S=1,2  # private observed axial directions, not evaluator gate indices or material IDs
CAP,CADENCE,HORIZON=2,16,32
INITIAL_STOCK=(1,2)
UNKNOWN,EMPTY_STOCK,AVAILABLE=0,1,2
RAW_CAP,PRE,RET,META,FINAL=448976,2048,4096,32768,8192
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
def raw(w): return b64(struct.pack(">42d",*(v for row in pv(w) for v in row)))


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

# 16B: W observed direction/date, E observed direction/date, own selected
# active button, actual observed open direction, EMPTY direction mask,
# N/S first qualifying EMPTY source ticks, accepted hub x/y biased q,
# N/S EMPTY own y biased q, 3 zero bytes. No evaluator mapping/IDs/stock.
EMPTY=bytes(16)

def mem(state):
    assert type(state) is bytes and len(state)==16 and not any(state[13:])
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
        if p.reserve<CAP and m.status==EMPTY_STOCK:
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
    if p.reserve==CAP:return Choice(H,None,"FULL"),bytes(s)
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
            return Choice(PRESS,b,"KNOWN_NONEMPTY_ROUTE" if known else "UNKNOWN_TRY"),bytes(s)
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
        mass=1,restitution=0,dynamic=i in (0,3,4),drive_acceleration=192,
        agent=AgentState(mode="idle") if i==0 else None) for i,(name,(x,y)) in enumerate(zip(IDS,COORDS,strict=True))],
        dt=DT,environment=Environment(gravity=ZERO,ground_enabled=False))


def admit(w):
    assert w.version==2 and w.dt==DT and w.environment.gravity==ZERO and not w.environment.ground_enabled
    assert tuple(w.definitions)==("box",) and tuple(o.id for o in w.objects)==IDS
    d=w.definitions["box"]; p,=d.parts
    assert not d.joints and not d.emotion_motors and p.id=="body" and p.primitive=="box"
    assert p.half==HALF and p.visible and p.collision and p.offset==p.rotation==ZERO and p.joint is p.mesh is p.sdf is None
    for i,o in enumerate(w.objects):
        assert o.kind=="box" and o.dynamic==(i in (0,3,4)) and o.mass==1 and o.restitution==0 and o.drive_acceleration==192
        assert o.rotation==o.angular_velocity==ZERO and o.scale==(1.,)*3 and not o.motion_loop and not o.motors
        assert not o.part_materials and not o.morph_weights and o.position[2]==1 and o.velocity[2]==0
        assert all(math.isfinite(v) and (v/Q).is_integer() for v in (*o.position,*o.velocity))
        if i==0:
            assert o.agent is not None and o.agent.mode=="idle" and not o.agent.memory and o.agent.decisions==0 and o.agent.distance==0
            assert o.position[0]==0 and qi(o.position[1]) in (-24,-12,0,12,24) and o.velocity in (ZERO,MOVES[0],MOVES[2])
        else:
            assert o.agent is None
        if i in (1,2,5,6):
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


def sense(w):
    before=wh(w); geo=ReferenceGeometry(); surfaces=[]
    for i,o in enumerate(w.objects):
        s,=geo.surfaces(o,w.definitions[o.kind])
        assert s.primitive=="box" and s.visible and s.collision and np.array_equal(s.center,np.asarray(o.position))
        assert np.array_equal(s.rotation,np.eye(3)) and np.array_equal(s.half,np.asarray(HALF))
        if i: surfaces.append((i,s))
    origin=np.asarray(w.objects[0].position,dtype=float); bands=[]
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


def material_reach(w,bands):
    """Actual local resource source authority; IDs never enter Own."""
    a=w.objects[0];out=[]
    for b in bands:
        dist,ids=b[1];i=ids[0] if len(ids)==1 else None
        g=None if i is None else qi(gap(a,w.objects[i]))
        rest=i is not None and a.velocity==w.objects[i].velocity==ZERO
        valid=bool(i in (5,6) and rest and 8<dist<=12 and g>0)
        out.append((i,rest,g,valid))
    return tuple(out)

class Circuit(NamedTuple):
    tick:int
    world:str
    phase:int
    stage:int
    button:int
    gate:int  # evaluator-only physical wiring
    open_tick:int|None
    accepted:tuple  # source ID, op, button, gate, actual commit tick

def ch(c):
    assert 0<=c.tick<=HORIZON and c.phase in (IDLE,OPENING,OPEN,CLOSING) and c.stage in (0,1,2)
    assert len({s for s,a,b,g,t in c.accepted})==len(c.accepted)<=HORIZON
    assert all(a in (PRESS,RELEASE) and b in (W,E) and g in (3,4) and 0<t<=c.tick
               for s,a,b,g,t in c.accepted)
    assert tuple(x[4] for x in c.accepted)==tuple(sorted({x[4] for x in c.accepted}))
    if c.phase==IDLE:assert c.stage==0 and c.button==c.gate==0 and c.open_tick is None
    else:
        assert c.button in (W,E) and c.gate in (3,4) and c.accepted
        assert c.accepted[-1][2:4]==(c.button,c.gate)
        assert c.accepted[-1][1]==(RELEASE if c.phase==CLOSING else PRESS)
        if c.phase==OPEN:assert c.stage==0 and 0<c.open_tick<=c.tick
        elif c.phase==OPENING:assert c.open_tick is None
        else:assert 0<c.open_tick<=c.tick
    return h(c)

class Ledger(NamedTuple):
    tick:int
    world:str
    initial:tuple
    stock:tuple
    reserve:int
    spent:int
    alive:bool
    paid:tuple
    missed:int|None
    accepted:tuple  # source ID, material integer index, actual grant tick

def ledger_hash(l):
    assert l.initial==INITIAL_STOCK and 0<=l.tick<=HORIZON and 0<=l.reserve<=CAP and len(l.stock)==2
    assert all(type(v) is int and v>=0 for v in l.stock)
    assert sum(l.stock)+l.reserve+l.spent==4 and l.reserve==1+len(l.accepted)-l.spent
    assert len({s for s,i,t in l.accepted})==len(l.accepted)<=3 and all(i in (5,6) and 0<t<=l.tick for s,i,t in l.accepted)
    assert all(l.stock[i-5]+sum(j==i for _,j,_ in l.accepted)==l.initial[i-5] for i in (5,6))
    dues=tuple(range(CADENCE,l.tick+1,CADENCE))
    assert l.spent==len(l.paid) and l.paid==(dues if l.alive else dues[:-1])
    assert l.alive==(l.missed is None)
    if not l.alive:assert l.missed==l.tick and l.tick%CADENCE==0 and l.reserve==0
    return h(l)

def packet(w,c,l,bands,local,materials,previous=None,ack=0,maintenance=0,grant=0,renewed=False):
    assert wh(w)==c.world==l.world and c.tick==l.tick
    chs=[]
    for i,rest,g,valid in materials:
        stock=l.stock[i-5] if valid else None
        chs.append(LocalMaterial(UNKNOWN if stock is None else AVAILABLE if stock else EMPTY_STOCK,stock))
    return Own(c.tick,pv(w)[0],tuple(tuple(r[0] for r in band) for band in bands),tuple(x[3] for x in local),
               c.phase,previous,ack,l.reserve,l.alive,tuple(chs),maintenance,grant,renewed)

def both_closed(w):return all(w.objects[i].position[0]==0 and w.objects[i].velocity==ZERO for i in (3,4))

def physical_phase(w,c):
    if c.phase==IDLE:return both_closed(w)
    g=w.objects[c.gate];other=w.objects[7-c.gate]
    if other.position[0]!=0 or other.velocity!=ZERO:return False
    if c.phase==OPEN:return g.position[0]==24*Q and g.velocity==ZERO
    q=12*c.stage if c.phase==OPENING else 24-12*c.stage
    v=ZERO if c.stage==0 else MOVES[1 if c.phase==OPENING else 3]
    return g.position[0]==q*Q and g.velocity==v

def op_source(c,l,p,local,choice):
    a,b,_=choice
    assert a in (PRESS,RELEASE) and b in (W,E) and p.buttons[b-1] and local[b-1][3] and at(p,0)
    assert p.alive and p.reserve==l.reserve<CAP
    assert (a==PRESS and c.phase==IDLE) or (a==RELEASE and c.phase==OPEN and c.button==b)
    sid=h(("A",a,b,p.tick,c.world,ch(c),ledger_hash(l),h(p)))
    assert all(sid!=s for s,op,bu,g,t in c.accepted)
    return sid

def collect_source(l,p,materials,d):
    i,rest,g,valid=materials[d]
    assert l.alive and p.alive and p.reserve==l.reserve<CAP and valid and rest and g>0
    assert p.materials[d].status==AVAILABLE and p.materials[d].stock==l.stock[i-5]>0
    sid=h(("A","COLLECT_ONE",d,i,p.tick,l.world,ledger_hash(l),h(p)))
    assert all(sid!=s for s,j,t in l.accepted)
    return sid,i

class Trial:
    def __init__(self,root):
        self.root=root
        self.w=make_world();self.physics=ReferencePhysics();admit(self.w)
        sha=wh(self.w)
        self.c=Circuit(0,sha,IDLE,0,0,0,None,())
        self.l=Ledger(0,sha,INITIAL_STOCK,INITIAL_STOCK,1,0,True,(),None,())
        self.bands=sense(self.w);self.local=reach(self.w,self.bands);self.materials=material_reach(self.w,self.bands)
        self.p=packet(self.w,self.c,self.l,self.bands,self.local,self.materials)
        self.state=observe(self.p,EMPTY);self.stop_reason=None
        endpoints=tuple(qi(gap(self.w.objects[i],self.w.objects[j])) for i,j in PAIRS)
        assert len(endpoints)==21 and all(x>0 for x in endpoints)
        meta(["M",root,sha,raw(self.w),self.c,ch(self.c),self.l,ledger_hash(self.l),self.p,h(self.p),
              b64(self.state),bh(self.state),self.bands,self.local,self.materials,endpoints])

    def step(self):
        c,l,w,p,state=self.c,self.l,self.w,self.p,self.state
        assert c.tick==l.tick==p.tick<HORIZON and p.alive and l.alive and c.world==l.world==wh(w) and physical_phase(w,c)
        assert self.local==reach(w,self.bands) and self.materials==material_reach(w,self.bands)
        assert p==packet(w,c,l,self.bands,self.local,self.materials,p.previous,p.ack,p.maintenance,p.grant,p.renewed)
        choice,selected=select(p,state)
        if choice is None:
            assert selected==state
            self.stop_reason="UNKNOWN_NO_SUPPORTED_ACTION"
            meta(["UNKNOWN_STOP",self.root,c.tick,c.world,ch(c),ledger_hash(l),h(p),bh(state),b64(state),self.stop_reason])
            return False
        a,b,reason=choice
        assert a in (0,2,H,PRESS,RELEASE,COLLECT_ONE)
        if a in (0,2):assert c.phase==OPEN and width(p,a) and p.pv[3:] in (ZERO,MOVES[a])
        if a in (0,2,H):assert b is None
        if a==COLLECT_ONE:assert b in range(4)
        sid=op_source(c,l,p,self.local,choice) if a in (PRESS,RELEASE) else None
        src=collect_source(l,p,self.materials,b) if a==COLLECT_ONE else None
        if a==PRESS:assert both_closed(w)
        if a==RELEASE:assert physical_phase(w,c)
        gcmd=None
        request=w.model_copy(deep=True)
        request.objects[0].motion=[Keyframe(time=0,velocity=COMMANDS[a])];request.objects[0].motion_start=c.tick*DT
        if c.phase in (OPENING,CLOSING):
            gcmd=(c.gate,H if c.stage==2 else 1 if c.phase==OPENING else 3)
            request.objects[gcmd[0]].motion=[Keyframe(time=0,velocity=COMMANDS[gcmd[1]])]
            request.objects[gcmd[0]].motion_start=c.tick*DT
        x,y=wd(w),wd(request)
        for i in ((0,gcmd[0]) if gcmd else (0,)):
            x["objects"][i]["motion"]=y["objects"][i]["motion"]
            x["objects"][i]["motion_start"]=y["objects"][i]["motion_start"]
        assert x==y and raw(w)==raw(request) and self.c is c and self.l is l and self.state is state
        req=wh(request)
        reserve(PRE+RET)
        emit(["P",self.root,c.tick+1,c.world,req,ch(c),ledger_hash(l),h(p),bh(state),b64(selected),bh(selected),
              choice,sid,src,gcmd],PRE)
        try:result=self.physics.step(request,c.tick*DT)
        except Exception as exc:
            emit(["NATIVE_EXCEPTION",self.root,c.tick+1,req,type(exc).__name__],RET);raise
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
                v=COMMANDS[a] if i==0 else COMMANDS[gcmd[1]] if gcmd is not None and i==gcmd[0] else ZERO
                assert z.position==tuple(o.position[j]+v[j]*DT for j in range(3)) and z.velocity==v
            assert len(endpoints)==len(gaps)==21 and all(g>0 for g in endpoints+gaps)
            bands=sense(result);local=reach(result,bands);materials=material_reach(result,bands)
            if sid is not None:
                assert op_source(c,l,p,self.local,choice)==sid and local[b-1][3]
                assert w.objects[0].position==result.objects[0].position and w.objects[0].velocity==result.objects[0].velocity==ZERO
                assert physical_phase(result,c)
            if src is not None:
                assert collect_source(l,p,self.materials,b)==src and materials[b][3] and materials[b][0]==src[1]
                assert w.objects[0].position==result.objects[0].position and w.objects[0].velocity==result.objects[0].velocity==ZERO
        except Exception as exc:
            emit(["INVALID_NATIVE_RETURN",self.root,c.tick+1,req,after,actual,endpoints,gaps,bands,local,materials,type(exc).__name__],RET);raise
        t=c.tick+1;events=[];cc=ll=pp=due_event=grant_event=None
        try:
            # Existing E101 circuit law: exact physical operation track and
            # swapped wiring, admitted only by actual local own source.
            phase,stage,button,gate=c.phase,c.stage,c.button,c.gate
            op,accepted=c.open_tick,c.accepted;ack=0
            if a==PRESS:
                button=b;gate=(3 if b==W else 4) if self.root==0 else (4 if b==W else 3)
                phase,stage=OPENING,0;op=None
                accepted+=((sid,a,b,gate,t),);ack=PRESS;events.append(("PRESS",sid,b,gate,t))
            elif a==RELEASE:
                phase,stage=CLOSING,0
                accepted+=((sid,a,b,gate,t),);ack=RELEASE;events.append(("RELEASE",sid,b,gate,t))
            elif c.phase in (OPENING,CLOSING):
                if c.stage<2:stage+=1
                elif c.phase==OPENING:
                    phase,stage=OPEN,0;op=t
                    events.append(("OPEN",gate,t))
                else:
                    assert both_closed(result) and result.objects[0].position==(0.,0.,1.) and result.objects[0].velocity==ZERO
                    events.append(("CLOSED",button,gate,t))
                    phase,stage,button,gate=IDLE,0,0,0;op=None
            cc=Circuit(t,after,phase,stage,button,gate,op,accepted)
            assert physical_phase(result,cc)
            newc=ch(cc)
            # E95 actual finite material law: due debit first, then valid
            # rest/local claim iff alive and stock/capacity permit.
            r,spent,alive,paid,missed=l.reserve,l.spent,l.alive,l.paid,l.missed
            stocks=list(l.stock);grants=l.accepted
            maintenance=grant=0;due_event=None;grant_event=None
            if t%CADENCE==0:
                if r:r-=1;spent+=1;paid+=(t,);maintenance=1
                else:alive=False;missed=t;maintenance=2
                due_event=("DUE",t,maintenance,l.reserve,r,l.spent,spent)
            if src is not None:
                gs,i=src;before_stock=stocks[i-5];before_reserve=r
                if not alive:grant=2
                elif r==CAP:grant=3
                elif stocks[i-5]==0:grant=4
                else:
                    stocks[i-5]-=1;r+=1;grants+=((gs,i,t),);grant=1
                grant_event=("GRANT",gs,i,t,grant,before_stock,stocks[i-5],before_reserve,r)
            ll=Ledger(t,after,l.initial,tuple(stocks),r,spent,alive,paid,missed,grants)
            newl=ledger_hash(ll)
            renewed=bool(maintenance==1 and l.reserve==CAP and r<CAP and alive)
            pp=packet(result,cc,ll,bands,local,materials,a,ack,maintenance,grant,renewed)
            ss=observe(pp,selected)
            # OPEN report gives literal actual own evidence, never passed
            # evaluator gate identity to policy. Unknown effect is retained.
            if phase==OPEN and c.phase==OPENING:
                events.append(("OWN_OPEN_EFFECT",opened(pp),t,h(pp)))
        except Exception as exc:
            emit(["INVALID_COMMIT",self.root,t,req,after,actual,bands,local,materials,endpoints,gaps,events,
                  None if cc is None else (cc.phase,cc.stage,cc.button,cc.gate,cc.open_tick),
                  None if ll is None else (ll.stock,ll.reserve,ll.spent,ll.alive,ll.paid,ll.missed),
                  due_event,grant_event,pp,type(exc).__name__],RET);raise
        compact=(phase,stage,button,gate,op)
        lc=(ll.stock,ll.reserve,ll.spent,ll.alive,ll.paid,ll.missed)
        # Full histories reconstruct exactly from P/R event IDs, not actor
        # tape. Complete fresh private packet and actual 42-f64 native return.
        emit(["R",self.root,t,after,newc,newl,h(pp),actual,bands,local,materials,endpoints,gaps,
              compact,events,lc,due_event,grant_event,pp,b64(ss),bh(ss)],RET)
        self.w,self.c,self.l,self.p,self.state,self.bands,self.local,self.materials=result,cc,ll,pp,ss,bands,local,materials
        return True

    def end(self):
        c,l=self.c,self.l
        if self.stop_reason is None:self.stop_reason="CAP" if l.tick==HORIZON and l.alive else "TERMINAL"
        assert self.stop_reason!="TERMINAL" or not l.alive
        return (self.root,c.tick,self.stop_reason,c,l,h(c),ledger_hash(l),h(self.p),b64(self.state),bh(self.state),raw(self.w))

def run():
    meta(["LAW",120,IDS,COORDS,DIRS,OFFSETS,Q,DT,HORIZON,CAP,CADENCE,INITIAL_STOCK,PAIRS,
          "P:root,tick,oldworld,request,oldcircuit,oldledger,oldown,oldstate_sha,selected16,selected_sha,choice,op_source,collect_source,gate_track",
          "R:root,tick,returnedworld,newcircuit,newledger,newown,pv42f64be,bands,button_reach,material_reach,endpoint21,swept21,compact_circuit,events,compact_ledger,due_event,grant_event,own,state16,state_sha",
          "Circuit:tick,world,phase,stage,button,gate,open_tick,accepted[source,op,button,gate,tick]; compact:phase,stage,button,gate,open_tick.",
          "Ledger:tick,world,initial,stock,reserve,spent,alive,paid,missed,accepted[source,material,tick]; compact:stock,reserve,spent,alive,paid,missed. Q4 stock+reserve+spent, due before grant.",
          "Own:tick,pv,bands,buttons,phase,previous,ack,reserve,alive,materials[0 unknown/1 empty/2 available,stock],maintenance,grant,renewed.",
          "owner16:W map/date,E map/date,active,observed,EMPTY mask,N/S EMPTY ticks,hub x/y biased q,N/S EMPTY own y biased q,pad3. No evaluator IDs or hidden stocks."])
    cases=[Trial(root) for root in range(2)]
    meta(["WORLD_TEMPLATE",wd(cases[0].w),wh(cases[0].w)])
    for c in cases:
        while c.c.tick<HORIZON and c.l.alive:
            if not c.step():break
    assert sum(c.c.tick for c in cases)<=64
    emit(dict(kind="summary",result="E120_LIFE_DRIVEN_MECHANISM_COMPLETE_PENDING_EXTERNAL_AUDIT",
              native_steps=sum(c.c.tick for c in cases),ends=[c.end() for c in cases]),FINAL)
