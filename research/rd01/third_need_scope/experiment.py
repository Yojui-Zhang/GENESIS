"""E98: the exact E96 changed pair through the next actual maintenance need."""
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

Q, DT = 1/64, 1/32
HALF, ZERO = (8*Q,)*3, (0.,)*3
IDS, COORDS = ("A", "B", "C", "E", "D"), ((0,0),(-72,0),(-24,0),(32,0),(-6,48))
DIRS = ((0,1),(1,0),(0,-1),(-1,0))  # N,E,S,W
OFFSETS = (-8,0,8)
MOVES = tuple((2.*x,2.*y,0.) for x,y in DIRS)
H, COLLECT, PLACE, PARK = 4,5,6,7
COMMANDS = MOVES + (ZERO,)*4
CAP, CADENCE, HORIZON = 2,16,48
STOCK = (0,1,2)  # per world, not actor input
RAW_CAP, PRE, RET, FINAL, META = 448976,1024,2048,8192,32768
used = meta_used = 0


def canonical(v):
    return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode("ascii")


def h(v):
    return sha256(canonical(v)).hexdigest()


def bytesh(v):
    return sha256(v).hexdigest()


def b64(v):
    return b64encode(v).decode("ascii")


def emit(v,limit=8192):
    global used
    b=canonical(v)
    assert len(b)+1<=limit and used+len(b)+1<=RAW_CAP
    used+=len(b)+1
    print(b.decode("ascii"),flush=True)


def reserve(n):
    if used+n+FINAL>RAW_CAP:
        emit(["RESOURCE_CENSOR",used,n],FINAL)
        raise RuntimeError("RESOURCE_CENSOR")


def meta(v):
    global meta_used
    n=len(canonical(v))+1
    assert meta_used+n<=META
    reserve(n)
    emit(v)
    meta_used+=n


def world_data(w):
    return w.model_dump(mode="json")


def whash(w):
    return digest(world_data(w))


def pv(w):
    return tuple(tuple(float(v) for v in (*o.position,*o.velocity)) for o in w.objects)


def raw(w):
    return b64(struct.pack(">30d",*(v for row in pv(w) for v in row)))


def qi(v):
    n=float(v)/Q
    assert math.isfinite(n) and n.is_integer()
    return int(n)


class Hint(NamedTuple):
    x:int
    y:int
    face:int
    direction:int
    tick:int
    offset:int
    distance:int


class Empty(NamedTuple):
    direction:int
    face:int
    line:int
    tick:int


class Target(NamedTuple):
    phase:int  # 1 transit to actual ray origin; 2 fresh aligned approach
    hint:Hint


class Channel(NamedTuple):
    band:tuple   # exact actual q distances, None=bounded no-return
    status:int  # 0 unavailable,1 actual EMPTY,2 actual AVAILABLE
    stock:int|None


class Own(NamedTuple):
    tick:int
    pv:tuple  # six exact own f64 values; no other object or ID
    reserve:int
    alive:bool
    channels:tuple
    previous:int|None
    maintenance:int  # 0 none,1 paid,2 missed
    grant:int  # 0 none,1 granted,2 terminal,3 cap,4 depleted
    renewal:bool


class Choice(NamedTuple):
    action:int
    channel:int|None
    reason:str


HS, ES = struct.Struct(">bbbBBbB"), struct.Struct(">BbbB")
EMPTY_STATE = bytes(160)


def key(a):
    return (a.direction,a.face,a.y if a.direction%2 else a.x)


def ekey(a):
    return (a.direction,a.face,a.line)


def decode(s):
    assert type(s) is bytes and len(s)==160 and s[0]<=16 and s[1]<=3
    hh=[Hint(*HS.unpack_from(s,2+i*7)) for i in range(s[0])]
    ee=[Empty(*ES.unpack_from(s,114+i*4)) for i in range(s[1])]
    target=Target(s[128],Hint(*HS.unpack_from(s,129))) if s[128] else None
    assert s[128] in (0,1,2) and not any(s[2+len(hh)*7:114]) and not any(s[114+len(ee)*4:126]) and s[126]<=HORIZON and s[127]==0
    assert not any(s[136:] if target else s[129:])
    assert len({key(a) for a in hh})==len(hh) and len({ekey(a) for a in ee})==len(ee)
    assert all(a.direction in range(4) and a.offset in OFFSETS and 0<a.distance<=64 and a.tick<=HORIZON for a in hh)
    assert all(a.direction in range(4) and a.tick<=HORIZON for a in ee)
    return hh,ee,target,s[126]


def encode(hh,ee,target,epoch):
    assert len(hh)<=16 and len(ee)<=3
    s=bytearray(160)
    s[0],s[1]=len(hh),len(ee)
    assert 0<=epoch<=HORIZON
    s[126]=epoch
    for i,a in enumerate(sorted(hh,key=key)):
        HS.pack_into(s,2+i*7,*a)
    for i,a in enumerate(sorted(ee,key=ekey)):
        ES.pack_into(s,114+i*4,*a)
    if target is not None:
        s[128]=target.phase
        HS.pack_into(s,129,*target.hint)
    return bytes(s)


def xy(p):
    return qi(p.pv[0]),qi(p.pv[1])


def velocity(p):
    v=p.pv[3:]
    assert v in MOVES or v==ZERO
    return v


def fresh_hints(p):
    """Every direction uses its center if finite, otherwise every finite side ray."""
    x,y=xy(p)
    out=[]
    for d,c in enumerate(p.channels):
        offsets=(0,) if c.band[1] is not None else (-8,8)
        dx,dy=DIRS[d]
        for off in offsets:
            dist=c.band[OFFSETS.index(off)]
            if dist is None:
                continue
            assert type(dist) is int and 0<dist<=64
            ax,ay=x+(off if dx==0 else 0),y+(off if dy==0 else 0)
            face=(ax+dx*dist) if dx else (ay+dy*dist)
            out.append(Hint(ax,ay,face,d,p.tick,off,dist))
    return out


def own_empty(p):
    return [Empty(*key(a),p.tick) for a in fresh_hints(p)
            if a.offset==0 and p.channels[a.direction].status==1]


def observe(p,state):
    """Pure dated actual evidence; both policies retain all previous factual records."""
    hh,ee,t,epoch=decode(state)
    assert type(p) is Own and 0<=p.reserve<=CAP and len(p.channels)==4 and epoch<=p.tick
    velocity(p)
    if p.renewal:
        assert p.maintenance==1 and p.reserve<CAP and p.alive
        t=None
        epoch=p.tick
    if p.reserve==CAP or not p.alive:
        t=None
    if not p.alive:
        return encode(hh,ee,t,epoch)
    hints={key(a):a for a in hh}
    empties={ekey(a):a for a in ee}
    for a in fresh_hints(p):
        k=key(a)
        if a.offset==0 and p.channels[a.direction].status==2:
            empties.pop(k,None)  # actual fresh positive contradiction withdraws old EMPTY
        old=hints.get(k)
        if old is None or (a.offset==0 and old.offset!=0) or ((a.offset==0)==(old.offset==0) and a.tick>=old.tick):
            hints[k]=a
    for a in own_empty(p):
        empties[ekey(a)]=a
    while len(hints)>16:
        del hints[min(hints,key=lambda k:(hints[k].tick,k))]
    while len(empties)>3:
        del empties[min(empties,key=lambda k:(empties[k].tick,k))]
    if t is not None and key(t.hint) in empties and empties[key(t.hint)].tick==p.tick:
        t=None
    return encode(list(hints.values()),list(empties.values()),t,epoch)


def width(p,d):
    return all(v is None or 12<v<=64 for v in p.channels[d].band)


def direction_to(x,y,ax,ay):
    dirs=[]
    if ax!=x: dirs.append(1 if ax>x else 3)
    if ay!=y: dirs.append(0 if ay>y else 2)
    return sorted(dirs)


def route(p,t):
    """Only current own width authorizes one move; old ray is a conditional target."""
    a=t.hint
    x,y=xy(p)
    v=velocity(p)
    if t.phase==1 and (x,y)!=(a.x,a.y):
        options=[d for d in direction_to(x,y,a.x,a.y) if width(p,d)]
        if not options:
            return None,None,False
        d=options[0]
        if v!=ZERO and v!=MOVES[d]:
            return Choice(H,None,"BRAKE_TRANSIT"),t,False
        return Choice(d,None,"TO_OBSERVED_ANCHOR"),t,False
    d=a.direction
    dx,dy=DIRS[d]
    dist=p.channels[d].band[1]
    line=y if dx else x
    face=None if dist is None else ((x+dx*dist) if dx else (y+dy*dist))
    if line!=key(a)[2] or face!=a.face:
        return None,None,line==key(a)[2]  # withdraw only actual aligned contradiction
    t=Target(2,a)
    if dist<=12:
        return (Choice(H,None,"BRAKE_LOCAL_PROBE"),t,False) if v!=ZERO else (None,None,False)
    if not width(p,d):
        return None,None,False
    if v!=ZERO and v!=MOVES[d]:
        return Choice(H,None,"BRAKE_ALIGN"),t,False
    return Choice(d,None,"APPROACH_FRESH_FACE"),t,False


def select(p,state,scope):
    """Only negative eligibility differs; no world/ledger/ID/peer/tape argument."""
    assert p.alive
    hh,ee,t,epoch=decode(state)
    x,y=xy(p)
    assert epoch<=p.tick and all(a.tick<=p.tick for a in hh) and all(a.tick<=p.tick for a in ee)
    if p.reserve==CAP:
        return Choice(H,None,"FULL"),encode(hh,ee,None,epoch)
    if p.reserve==0 and (p.tick+1)%CADENCE==0:
        return Choice(H,None,"ZERO_AT_DUE"),encode(hh,ee,None,epoch)
    for d,c in enumerate(p.channels):
        if c.status==2:
            assert velocity(p)==ZERO and c.stock is not None and c.stock>0
            return Choice(COLLECT,d,"LOCAL_AVAILABLE"),encode(hh,ee,None,epoch)
    negatives={ekey(a) for a in ee if not scope or a.tick>=epoch}
    rejected=set()
    if t is not None and key(t.hint) not in negatives:
        choice,new_t,withdraw=route(p,t)
        if choice is not None:
            return choice._replace(reason="STABLE_"+choice.reason),encode(hh,ee,new_t,epoch)
        rejected.add(key(t.hint))
        if withdraw:
            hh=[a for a in hh if key(a)!=key(t.hint)]
    order=lambda a:(abs(x-a.x)+abs(y-a.y)+a.distance,a.tick!=p.tick,a.offset!=0,a.direction,a.x,a.y)
    for a in sorted(hh,key=order):
        k=key(a)
        if k in negatives or k in rejected:
            continue
        choice,new_t,withdraw=route(p,Target(1,a))
        if choice is not None:
            mode=("CURRENT" if a.tick==p.tick else "RETAINED")+("_CENTER_" if a.offset==0 else "_SIDE_")
            return choice._replace(reason="NEW_"+mode+choice.reason),encode(hh,ee,new_t,epoch)
        rejected.add(k)
        if withdraw:
            hh=[hint for hint in hh if key(hint)!=k]
    return Choice(H,None,"UNKNOWN_NO_VIABLE_HINT"),encode(hh,ee,None,epoch)



class BOwn(NamedTuple):
    tick:int
    pv:tuple
    deposit:bool  # own independent task only
    held:int
    channel:Channel
    previous:int|None
    ack:int
    done:bool


def select_b(p):
    """Independent facing-east approach; no scheduled cuts or lab coordinates."""
    assert type(p) is BOwn and not p.done and p.held==1
    v=p.pv[3:]
    assert v in (ZERO,MOVES[1])
    c=p.channel
    if c.status==1 and v==ZERO:
        return Choice(PLACE if p.deposit else PARK,1,"LOCAL_EMPTY_TASK")
    if all(d is None or 12<d<=64 for d in c.band) and c.band[1] is not None:
        return Choice(1,None,"EAST_FRESH_WIDTH")
    return Choice(H,None,"BRAKE_OR_UNKNOWN")


def make_world():
    box=Definition(parts=[Part(id="body",primitive="box",half=HALF)])
    return World(definitions={"box":box},objects=[Object(id=name,kind="box",position=(x*Q,y*Q,1.),
        velocity=ZERO,mass=1,restitution=0,dynamic=i<2,drive_acceleration=64,
        agent=AgentState(mode="idle") if i<2 else None) for i,(name,(x,y)) in enumerate(zip(IDS,COORDS,strict=True))],
        dt=DT,environment=Environment(gravity=ZERO,ground_enabled=False))


def admit(w):
    assert w.version==2 and w.dt==DT and w.environment.gravity==ZERO and not w.environment.ground_enabled
    assert tuple(w.definitions)==("box",) and tuple(o.id for o in w.objects)==IDS
    d=w.definitions["box"]; p,=d.parts
    assert not d.joints and not d.emotion_motors and p.id=="body" and p.primitive=="box"
    assert p.half==HALF and p.visible and p.collision and p.offset==p.rotation==ZERO and p.joint is p.mesh is p.sdf is None
    for i,o in enumerate(w.objects):
        assert o.kind=="box" and o.dynamic==(i<2) and o.mass==1 and o.restitution==0 and o.drive_acceleration==64
        assert o.rotation==o.angular_velocity==ZERO and o.scale==(1.,)*3 and not o.motion_loop and not o.motors
        assert not o.part_materials and not o.morph_weights and o.position[2]==1 and o.velocity[2]==0
        assert all(math.isfinite(v) and (v/Q).is_integer() for v in (*o.position,*o.velocity))
        if i<2:
            assert o.agent is not None and o.agent.mode=="idle" and not o.agent.memory and o.agent.decisions==0 and o.agent.distance==0
            if o.motion:
                k,=o.motion
                assert k.time==0 and k.velocity in COMMANDS and not k.targets and o.motion_start/DT in range(HORIZON)
        else:
            assert o.agent is None and not o.motion and o.motion_start==0 and o.velocity==ZERO
            assert o.position==(COORDS[i][0]*Q,COORDS[i][1]*Q,1.)


def gap(a,b):
    return max(abs(a.position[j]-b.position[j])-2*HALF[j] for j in range(3))


def swept(a,z,b,w):
    return max(max(min(b.position[j],w.position[j])-HALF[j]-(max(a.position[j],z.position[j])+HALF[j]),
                   min(a.position[j],z.position[j])-HALF[j]-(max(b.position[j],w.position[j])+HALF[j])) for j in range(3))


PAIRS=tuple((i,j) for i in range(5) for j in range(i+1,5))


def sense(w,owner,dirs):
    before=whash(w); geo=ReferenceGeometry(); surfaces=[]
    for i,o in enumerate(w.objects):
        s,=geo.surfaces(o,w.definitions[o.kind])
        assert s.primitive=="box" and s.visible and s.collision and np.array_equal(s.center,np.asarray(o.position))
        assert np.array_equal(s.rotation,np.eye(3)) and np.array_equal(s.half,np.asarray(HALF))
        if i!=owner: surfaces.append((i,s))
    origin=np.asarray(w.objects[owner].position,dtype=float); bands=[]
    for d in dirs:
        dx,dy=DIRS[d]; ray=np.array([[float(dx),float(dy),0.]])
        band=[]
        for off in OFFSETS:
            point=origin.copy(); point[0 if dx==0 else 1]+=off*Q
            readings=[]
            for i,s in surfaces:
                assert not (np.abs((point-s.center)@s.rotation)<=s.half+1e-5).all()
                t,_,_=ReferenceRenderer.hit(s,point,ray)
                v=float(t[0]); assert not math.isnan(v) and v>1e-5
                readings.append((i,v))
            dist=min(v for _,v in readings)
            band.append((qi(dist),tuple(i for i,v in readings if v==dist)) if dist<=64*Q else (None,()))
        bands.append(tuple(band))
    assert whash(w)==before
    return tuple(bands)


def reach(w,owner,bands):
    out=[]; a=w.objects[owner]
    for b in bands:
        dist,ids=b[1]
        i=ids[0] if len(ids)==1 else None
        g=None if i is None else qi(gap(a,w.objects[i]))
        rest=i is not None and a.velocity==w.objects[i].velocity==ZERO
        valid=bool(i in (2,3,4) and rest and 8<dist<=12 and g>0)
        out.append((i,rest,g,valid))
    return tuple(out)


class Ledger(NamedTuple):
    tick:int
    world:str
    stock:tuple
    reserve:int
    spent:int
    alive:bool
    paid:tuple
    missed:int|None
    held:int
    done:bool
    ack:tuple|None  # actual B source, op, station, committed tick
    accepted:tuple  # source ID, owner, op, station, actual commit tick


def ledger_hash(l):
    assert 0<=l.tick<=HORIZON and 0<=l.reserve<=CAP and all(v>=0 for v in l.stock) and l.held in (0,1)
    assert sum(l.stock)+l.reserve+l.spent+l.held==5
    assert all(i in (2,3,4) and 0<t<=l.tick and ((o==0 and a==COLLECT) or (o==1 and a in (PLACE,PARK)))
               for s,o,a,i,t in l.accepted)
    assert len({s for s,o,a,i,t in l.accepted})==len(l.accepted)
    aa=[(s,i,t) for s,o,a,i,t in l.accepted if o==0]
    bb=[(s,a,i,t) for s,o,a,i,t in l.accepted if o==1]
    assert len(bb)<=1 and l.done==bool(bb) and l.ack==(bb[0] if bb else None)
    assert l.held==1-sum(a==PLACE for s,a,i,t in bb) and l.reserve==1+len(aa)-l.spent
    assert all(l.stock[i-2]==STOCK[i-2]+sum(a==PLACE and j==i for s,a,j,t in bb)-sum(j==i for s,j,t in aa)
               for i in (2,3,4))
    dues=tuple(range(CADENCE,l.tick+1,CADENCE))
    assert l.spent==len(l.paid) and l.paid==(dues if l.alive else dues[:-1]) and l.alive==(l.missed is None)
    if not l.alive: assert l.missed==l.tick and l.tick%CADENCE==0 and l.reserve==0
    return h(l)


def channels(l,bands,local):
    out=[]
    for b,(i,rest,g,valid) in zip(bands,local,strict=True):
        s=l.stock[i-2] if valid else None
        out.append(Channel(tuple(x[0] for x in b),0 if s is None else 2 if s else 1,s))
    return tuple(out)


def packet(w,l,bands,local,previous=None,maintenance=0,grant=0,renewal=False):
    assert l.world==whash(w)
    return Own(l.tick,pv(w)[0],l.reserve,l.alive,channels(l,bands,local),previous,maintenance,grant,renewal)


def bpacket(w,l,bands,local,deposit,previous=None,ack=0):
    assert l.world==whash(w)
    c,=channels(l,bands,local)
    return BOwn(l.tick,pv(w)[1],deposit,l.held,c,previous,ack,l.done)


def source_a(l,p,local,d):
    i,rest,g,valid=local[d]
    assert l.alive and p.alive and p.reserve==l.reserve<CAP and valid and rest and g>0
    assert p.channels[d].status==2 and p.channels[d].stock==l.stock[i-2]>0
    sid=h(("A","COLLECT_ONE",d,i,p.tick,l.world,ledger_hash(l),h(p)))
    assert all(sid!=s for s,o,a,j,t in l.accepted)
    return sid,i


def source_b(l,p,local,a):
    (i,rest,g,valid),=local
    assert not l.done and not p.done and p.held==l.held==1 and valid and rest and g>0
    assert a==(PLACE if p.deposit else PARK) and p.channel.status==1 and p.channel.stock==l.stock[i-2]==0
    sid=h(("B","PLACE" if a==PLACE else "PARK",1,i,p.tick,l.world,ledger_hash(l),h(p)))
    assert all(sid!=s for s,o,op,j,t in l.accepted)
    return sid,i


class Hist(NamedTuple):
    p:Own
    state:bytes
    choice:Choice
    selected:bytes
    post:Own
    poststate:bytes
    travel:int
    source:tuple|None
    bands:tuple
    local:tuple
    postlocal:tuple
    bp:BOwn|None
    bc:Choice|None
    bsource:tuple|None
    bpost:BOwn|None
    btravel:int


class Trial:
    def __init__(self,case,root,scope):
        self.case,self.root,self.scope=case,root,scope
        self.w=make_world(); self.physics=ReferencePhysics(); admit(self.w)
        sha=whash(self.w)
        self.l=Ledger(0,sha,STOCK,1,0,True,(),None,1,False,None,())
        self.bands=sense(self.w,0,range(4)); self.local=reach(self.w,0,self.bands)
        self.bbands=sense(self.w,1,(1,)); self.blocal=reach(self.w,1,self.bbands)
        self.p=packet(self.w,self.l,self.bands,self.local)
        self.bp=bpacket(self.w,self.l,self.bbands,self.blocal,root==0)
        self.state=observe(self.p,EMPTY_STATE)
        self.history=[]  # evaluator only, not provided to either selector
        meta(["M",case,root,scope,sha,raw(self.w),self.l,ledger_hash(self.l),self.p,h(self.p),self.bp,h(self.bp),
              b64(self.state),self.bands,self.local,self.bbands,self.blocal])

    def step(self):
        l,w,p,state=self.l,self.w,self.p,self.state
        assert l.alive and p.alive and l.tick==p.tick<HORIZON and l.world==whash(w)
        assert self.local==reach(w,0,self.bands) and p==packet(w,l,self.bands,self.local,p.previous,p.maintenance,p.grant,p.renewal)
        oldl=ledger_hash(l)
        choice,selected=select(p,state,self.scope)
        a,d,reason=choice
        assert 0<=a<=COLLECT and (a==COLLECT)==(d is not None)
        if a<4: assert width(p,a) and p.pv[3:] in (ZERO,MOVES[a])
        src=source_a(l,p,self.local,d) if a==COLLECT else None
        bp=bc=bsrc=None
        if not l.done:
            bp=self.bp
            assert bp.tick==l.tick and self.blocal==reach(w,1,self.bbands)
            assert bp==bpacket(w,l,self.bbands,self.blocal,bp.deposit,bp.previous,bp.ack)
            bc=select_b(bp)
            if bc.action==1: assert bp.pv[3:] in (ZERO,MOVES[1]) and all(v is None or 12<v<=64 for v in bp.channel.band)
            bsrc=source_b(l,bp,self.blocal,bc.action) if bc.action in (PLACE,PARK) else None
        else:
            assert self.bbands is self.blocal is None and self.bp.done and self.bp.ack in (PLACE,PARK) and w.objects[1].velocity==ZERO
        request=w.model_copy(deep=True)
        request.objects[0].motion=[Keyframe(time=0,velocity=COMMANDS[a])]; request.objects[0].motion_start=l.tick*DT
        if bc is not None:
            request.objects[1].motion=[Keyframe(time=0,velocity=COMMANDS[bc.action])]; request.objects[1].motion_start=l.tick*DT
        old,new=world_data(w),world_data(request)
        for i in ((0,1) if bc is not None else (0,)):
            old["objects"][i]["motion"]=new["objects"][i]["motion"]
            old["objects"][i]["motion_start"]=new["objects"][i]["motion_start"]
        assert old==new and raw(w)==raw(request) and self.l is l and self.state is state
        req=whash(request)
        pre=["P",self.case,l.tick+1,l.world,req,oldl,h(p),None if bp is None else h(bp),bytesh(state),b64(selected),choice,src,bc,bsrc]
        reserve(PRE+RET); emit(pre,PRE)
        try: result=self.physics.step(request,l.tick*DT)
        except Exception as exc:
            emit(["NATIVE_EXCEPTION",self.case,l.tick+1,req,type(exc).__name__],RET); raise
        after=whash(result); actual=raw(result)
        try:
            admit(result)
            gaps=tuple(qi(swept(w.objects[i],result.objects[i],w.objects[j],result.objects[j])) for i,j in PAIRS)
            travel=tuple(sum(abs(qi(result.objects[i].position[j]-w.objects[i].position[j])) for j in (0,1)) for i in (0,1))
            x,y=world_data(request),world_data(result)
            for u,v in zip(x["objects"],y["objects"],strict=True): u["position"],u["velocity"]=v["position"],v["velocity"]
            assert result is not w and result is not request and whash(w)==l.world and whash(request)==req and x==y
            for i,move in ((0,COMMANDS[a]),(1,ZERO if bc is None else COMMANDS[bc.action])):
                o,z=w.objects[i],result.objects[i]
                assert z.position==tuple(o.position[j]+move[j]*DT for j in range(3)) and z.velocity==move
            assert all(g>0 for g in gaps) and travel==(4 if a<4 else 0,4 if bc is not None and bc.action==1 else 0)
            assert pv(w)[2:]==pv(result)[2:]
            bands=sense(result,0,range(4)); local=reach(result,0,bands)
            bbands=sense(result,1,(1,)) if bc is not None else None
            blocal=reach(result,1,bbands) if bc is not None else None
            if src is not None:
                assert source_a(l,p,self.local,d)==src and local[d][3] and local[d][0]==src[1]
                assert w.objects[0].position==result.objects[0].position and w.objects[0].velocity==result.objects[0].velocity==ZERO
            if bsrc is not None:
                assert source_b(l,bp,self.blocal,bc.action)==bsrc and blocal[0][3] and blocal[0][0]==bsrc[1]
                assert w.objects[1].position==result.objects[1].position and w.objects[1].velocity==result.objects[1].velocity==ZERO
            if bc is None: assert world_data(w)["objects"][1]==world_data(result)["objects"][1]
        except Exception as exc:
            emit(["INVALID_NATIVE_RETURN",self.case,l.tick+1,req,after,actual,type(exc).__name__],RET); raise
        t=l.tick+1
        r,spent,alive,paid,missed=l.reserve,l.spent,l.alive,l.paid,l.missed
        stocks=list(l.stock); accepted=l.accepted; held,done,ack=l.held,l.done,l.ack
        maintenance=grant=back=0
        if t%CADENCE==0:
            if r: r-=1; spent+=1; paid+=(t,); maintenance=1
            else: alive=False; missed=t; maintenance=2
        if src is not None:
            sid,i=src
            if not alive: grant=2
            elif r==CAP: grant=3
            elif stocks[i-2]==0: grant=4
            else: stocks[i-2]-=1; r+=1; accepted+=((sid,0,COLLECT,i,t),); grant=1
        if bsrc is not None:
            sid,i=bsrc
            assert not done and held==1 and l.stock[i-2]==stocks[i-2]==0
            if bc.action==PLACE: held-=1; stocks[i-2]+=1
            done=True; ack=(sid,bc.action,i,t); back=bc.action
            accepted+=((sid,1,bc.action,i,t),)
        ll=Ledger(t,after,tuple(stocks),r,spent,alive,paid,missed,held,done,ack,accepted)
        renewal=bool(maintenance==1 and l.reserve==CAP and r<CAP and alive)
        try:
            newl=ledger_hash(ll)
            pp=packet(result,ll,bands,local,a,maintenance,grant,renewal)
            ss=observe(pp,selected)
            bpost=bpacket(result,ll,bbands,blocal,bp.deposit,bc.action,back) if bc is not None else None
        except Exception as exc:
            emit(["INVALID_POSTCOMMIT_SOURCE",self.case,t,req,after,actual,bands,local,bbands,blocal,ll,type(exc).__name__],RET); raise
        row=["R",self.case,t,after,newl,h(pp),None if bpost is None else h(bpost),actual,bands,local,bbands,blocal,gaps,travel,
             ll.stock,r,spent,alive,maintenance,grant,renewal,src,held,done,back,bsrc,b64(ss)]
        emit(row,RET)
        self.history.append(Hist(p,state,choice,selected,pp,ss,travel[0],src,self.bands,self.local,local,bp,bc,bsrc,bpost,travel[1]))
        self.w,self.l,self.p,self.state,self.bands,self.local=result,ll,pp,ss,bands,local
        if bpost is not None: self.bp=bpost
        self.bbands,self.blocal=(None,None) if done else (bbands,blocal)

    def end(self):
        grants=tuple((i,t) for s,o,a,i,t in self.l.accepted if o==0)
        return (self.case,self.l.tick,self.l.alive,self.l.reserve,self.l.stock,self.l.spent,grants,
                sum(row.travel for row in self.history),tuple((i,t) for i,t in grants if t>CADENCE),
                sum(row.travel for row in self.history if row.p.tick>=CADENCE),self.l.missed,
                self.l.held,self.l.done,self.l.ack,sum(row.btravel for row in self.history),sum(row.bp is not None for row in self.history))


def prefix_equal(a,b,cut,exact=False):
    if len(a.history)<cut or len(b.history)<cut: return False
    return all((x.p,x.choice if exact else x.choice[:2],x.post,x.travel)==(y.p,y.choice if exact else y.choice[:2],y.post,y.travel)
               for x,y in zip(a.history[:cut],b.history[:cut],strict=True))


def recheck(c):
    for row in c.history[CADENCE:]:
        for d,g in enumerate(row.postlocal):
            if g[0]==2 and g[3] and row.post.channels[d].status in (1,2):
                old=decode(row.selected)[1]; _,new,_,epoch=decode(row.poststate)
                hint=next((a for a in fresh_hints(row.post) if a.direction==d and a.offset==0),None)
                if hint is None: continue
                before=next((e for e in old if ekey(e)==key(hint)),None)
                after=next((e for e in new if ekey(e)==key(hint)),None)
                return (row.post.tick,d,row.post.channels[d].status,row.post.channels[d].stock,h(row.post),before,after,epoch,g)
    return None


def compare(f,v):
    targetdiff=motion=witness=None
    for x,y in zip(f.history[CADENCE:],v.history[CADENCE:]):
        if x.p!=y.p or not prefix_equal(f,v,x.p.tick): break
        prior,neg,_,epoch=decode(x.state); _,vneg,_,vepoch=decode(y.state)
        _,_,ft,_=decode(x.selected); _,_,vt,_=decode(y.selected)
        if targetdiff is None and ft!=vt:
            targetdiff=(x.p.tick,ft,vt)
            if (ft is not None and vt is not None and ft.hint.offset==0 and vt.hint.offset==0
                    and ft.hint.tick<epoch==vepoch==CADENCE and vt.hint.tick==x.p.tick and ft.hint in prior):
                es=next((e for e in neg if ekey(e)==key(vt.hint) and e.tick<epoch and e in vneg),None)
                if es is not None:
                    hr=f.history[ft.hint.tick]; er=f.history[es.tick]
                    old_hit=hr.bands[ft.hint.direction][OFFSETS.index(ft.hint.offset)]
                    old_reach=er.local[es.direction]
                    if (ft.hint in fresh_hints(hr.p) and es in own_empty(er.p) and old_hit==(ft.hint.distance,(4,))
                            and old_reach[0]==2 and old_reach[3]):
                        witness=(ft.hint,es,epoch,h(hr.p),h(er.p),h(x.p),old_hit,old_reach)
        if x.choice.action!=y.choice.action:
            if x.post.pv!=y.post.pv: motion=(x.p.tick,x.choice.action,y.choice.action,h(x.p),x.travel,y.travel,x.post.pv,y.post.pv)
            break
    return (f.root,targetdiff,motion,witness,recheck(f),recheck(v),f.end(),v.end())


def window_result(c,start,stop):
    rows=[row for row in c.history if start<=row.p.tick<stop]
    grants=tuple((i,t,s) for s,o,a,i,t in c.l.accepted if o==0 and start<t<=stop)
    complete=bool(c.l.tick>=stop)
    paid=tuple(t for t in c.l.paid if start<t<=stop)
    missed=c.l.missed if c.l.missed is not None and start<c.l.missed<=stop else None
    last=rows[-1].post if rows else None
    return (start,stop,len(rows),sum(row.travel for row in rows),grants,paid,missed,complete,
            None if last is None else (last.tick,last.reserve,last.alive,h(last)))


def third_result(c,qualified,admitted):
    window=window_result(c,2*CADENCE,HORIZON)
    grants=window[4]
    if not admitted:
        status="THIRD_SUFFIX_NOT_RUN"
    elif grants:
        status="ACTUAL_THIRD_GRANT" if qualified else "ACTUAL_WINDOW_GRANT_WITHOUT_QUALIFIED_THIRD_NEED"
    elif c.l.tick==HORIZON and c.l.alive:
        status="RIGHT_CENSORED_NO_THIRD_GRANT" if qualified else "RIGHT_CENSORED_NO_WINDOW_GRANT"
    elif not c.l.alive:
        status="TERMINAL_NO_WINDOW_GRANT"
    else:
        status="NOT_RUN_OR_INCOMPLETE"
    due="PAID" if HORIZON in c.l.paid else ("MISSED" if c.l.missed==HORIZON else "NOT_REACHED")
    first=None
    refresh=None
    for row in c.history[2*CADENCE:]:
        if first is None:
            first=(row.p.tick,h(row.p),row.choice,decode(row.selected)[2],row.post.pv,row.travel)
        for d,g in enumerate(row.postlocal):
            if refresh is not None or g[0]!=3 or not g[3] or row.post.channels[d].status not in (1,2):
                continue
            hint=next((a for a in fresh_hints(row.post) if a.direction==d and a.offset==0),None)
            if hint is None:
                continue
            old=decode(row.selected)[1]; _,new,_,epoch=decode(row.poststate)
            before=next((e for e in old if ekey(e)==key(hint)),None)
            after=next((e for e in new if ekey(e)==key(hint)),None)
            refresh=(row.post.tick,d,row.post.channels[d].status,row.post.channels[d].stock,h(row.post),before,after,epoch,g)
    return (c.case,status,window,due,c.l.reserve,c.l.alive,c.l.tick,c.end()[7],qualified,first,refresh)


def cut32(c):
    """Evaluator checkpoint of actual current opportunity, never an actor invocation."""
    l,p=c.l,c.p
    grants=tuple((i,t,s) for s,o,a,i,t in l.accepted if o==0)
    reached=l.tick==2*CADENCE
    renewed=bool(reached and l.alive and p.renewal and decode(c.state)[3]==2*CADENCE
                 and l.paid==(CADENCE,2*CADENCE) and len(grants)==2
                 and any(t<=CADENCE for i,t,s in grants) and any(CADENCE<t<=2*CADENCE for i,t,s in grants)
                 and l.done and l.ack is not None and l.ack[1]==PLACE
                 and all(row.bp is None for row in c.history[l.ack[3]:]))
    return (c.case,reached,renewed,l.tick,p,h(p),b64(c.state),bytesh(c.state),raw(c.w),l,ledger_hash(l),
            c.bands,c.local,grants,c.end()[7])


def run():
    meta(["LAW",98,IDS,COORDS,STOCK,DT,Q,DIRS,OFFSETS,CAP,CADENCE,HORIZON,
          "Exact E96 frozen source SHA256 8c116255c2b71d21ad87538dd1d9f3bc8e88c366144e652d152cb6804a1fd487; changed F/V only; no original raw as input.",
          "P:case,tick,world,req,oldledger,ownA,ownB_or_null,Astate_before_sha,Aselected160,Achoice,Asource,Bchoice,Bsource",
          "R:case,tick,world,newledger,ownA,fresh_B_or_null,pv30f64be,Abands,Areach,Bbands_or_null,Breach_or_null,gaps10,travel2,stocks,reserve,spent,alive,maintenance,grant,renewal,Asource,held,done,back,Bsource,Astate160",
          "CUT32_GATE:case,reached,renewed,tick,ownA,ownA_sha,state160,state_sha,pv30f64be,ledger,ledger_sha,Abands,Areach,grants,travel.",
          "hints16x7 and empties3x4, epoch byte126, target32. A F=all EMPTY, V=epoch-current EMPTY only. Both retain old history. Same B completion and exact native ledger."])
    cases=[Trial(int(scope),0,scope) for scope in (False,True)]
    meta(["WORLD_TEMPLATE",world_data(cases[0].w),whash(cases[0].w)])
    for c in cases:
        while c.l.alive and c.l.tick<CADENCE: c.step()
    base=cases[0]; gate=[]
    for c in cases:
        same=prefix_equal(base,c,CADENCE,exact=True) and c.p==base.p
        donor=c.l.ack
        oldempty=next((e for e in decode(c.state)[1] if e.tick<CADENCE and e.tick<len(c.history)
                       and e in own_empty(c.history[e.tick].p) and c.history[e.tick].local[e.direction][0]==2
                       and c.history[e.tick].local[e.direction][3]),None)
        donor_row=c.history[donor[3]-1] if donor and 0<donor[3]<=len(c.history) else None
        actual_donor=bool(donor and donor_row and donor_row.bsource==(donor[0],donor[2])
                          and donor_row.bpost is not None and donor_row.bpost.done and donor_row.bpost.ack==donor[1]
                          and donor[1]==PLACE and donor[2]==2 and oldempty
                          and oldempty.tick<donor[3]<CADENCE and c.bp.done and c.bp.ack==donor[1]
                          and all(row.bp is None for row in c.history[donor[3]:])
                          and all(not any(g[0]==2 and g[3] for g in row.postlocal) for row in c.history[donor[3]-1:]))
        renewed=bool(same and c.p.renewal and decode(c.state)[3]==CADENCE and any(row.post.grant==1 for row in c.history))
        gate.append((c.case,same,renewed,actual_donor,h(c.p),donor,oldempty))
    meta(["PREFIX_GATE",gate])
    suffix=all(z[1] and z[2] and z[3] for z in gate)
    if suffix:
        for c in cases:
            while c.l.alive and c.l.tick<2*CADENCE: c.step()
    middle=[cut32(c) for c in cases]
    meta(["CUT32_GATE",middle])
    # Admission only: both worlds must have the actual new need and valid
    # lineage. No preferred station, grant, travel or forecast gates the suffix.
    third_admitted=bool(suffix and all(z[2] for z in middle))
    if third_admitted:
        for c in cases:
            while c.l.alive and c.l.tick<HORIZON: c.step()
    paired=compare(*cases)
    ends=[c.end() for c in cases]
    windows=[[window_result(c,0,CADENCE),window_result(c,CADENCE,2*CADENCE),
              window_result(c,2*CADENCE,HORIZON)] for c in cases]
    thirds=[third_result(c,middle[i][2],third_admitted) for i,c in enumerate(cases)]
    closed=all(not c.l.alive or c.l.tick==HORIZON for c in cases)
    emit(dict(kind="summary",result="E98_THIRD_NEED_SCOPE_COMPLETE_PENDING_EXTERNAL_AUDIT",
              run_status="COMPLETE" if third_admitted else "CUT32_SOURCE_GATE_FAILED_THIRD_SUFFIX_NOT_RUN" if suffix else "PREFIX_GATE_FAILED_SUFFIX_NOT_RUN",
              suffix_admitted=suffix,third_admitted=third_admitted,actual_horizon_completed=[c.l.tick==HORIZON for c in cases],all_cases_closed=closed,
              gate=gate,cut32=[tuple(z[:4]) for z in middle],third_need_qualified=third_admitted,
              prior_pair=paired,ends=ends,windows=windows,third_results=thirds,native_steps=sum(c.l.tick for c in cases)),FINAL)

