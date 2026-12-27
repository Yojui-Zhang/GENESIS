"""E95: bounded actual recurrent maintenance with private conditional face evidence."""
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
IDS, COORDS = ("A", "C", "E", "D"), ((0,0),(-24,0),(32,0),(-6,48))
DIRS = ((0,1),(1,0),(0,-1),(-1,0))  # N,E,S,W
OFFSETS = (-8,0,8)
MOVES = tuple((2.*x,2.*y,0.) for x,y in DIRS)
H, COLLECT = 4, 5
COMMANDS = MOVES + (ZERO,ZERO)
CAP, CADENCE, HORIZON = 2,16,32
ROOTS = ((0,1,2),(1,1,1))
RAW_CAP, PRE, RET, FINAL, META = 448976,768,2304,8192,32768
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
    return b64(struct.pack(">24d",*(v for row in pv(w) for v in row)))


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
    assert s[128] in (0,1,2) and not any(s[2+len(hh)*7:114]) and not any(s[114+len(ee)*4:128])
    assert not any(s[136:] if target else s[129:])
    assert len({key(a) for a in hh})==len(hh) and len({ekey(a) for a in ee})==len(ee)
    assert all(a.direction in range(4) and a.offset in OFFSETS and 0<a.distance<=64 and a.tick<=HORIZON for a in hh)
    assert all(a.direction in range(4) and a.tick<=HORIZON for a in ee)
    return hh,ee,target


def encode(hh,ee,target):
    assert len(hh)<=16 and len(ee)<=3
    s=bytearray(160)
    s[0],s[1]=len(hh),len(ee)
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


def observe(p,state,retain):
    """Pure bounded actual receipt update. Only TRUE paid renewed need clears R."""
    hh,ee,t=decode(state)
    assert type(p) is Own and 0<=p.reserve<=CAP and len(p.channels)==4
    velocity(p)
    if p.renewal:
        assert p.maintenance==1 and p.reserve<CAP and p.alive
        t=None
        if not retain:
            hh,ee=[],[]
    if p.reserve==CAP or not p.alive:
        t=None
    if not p.alive:
        return encode(hh,ee,t)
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
    if t is not None and key(t.hint) in empties:
        t=None
    return encode(list(hints.values()),list(empties.values()),t)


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


def select(p,state):
    """Both arms use this exact selector. No world/ledger/ID/actor tape argument."""
    assert p.alive
    hh,ee,t=decode(state)
    x,y=xy(p)
    assert all(a.tick<=p.tick for a in hh) and all(a.tick<=p.tick for a in ee)
    if p.reserve==CAP:
        return Choice(H,None,"FULL"),encode(hh,ee,None)
    if p.reserve==0 and (p.tick+1)%CADENCE==0:
        return Choice(H,None,"ZERO_AT_DUE"),encode(hh,ee,None)
    for d,c in enumerate(p.channels):
        if c.status==2:
            assert velocity(p)==ZERO and c.stock is not None and c.stock>0
            return Choice(COLLECT,d,"LOCAL_AVAILABLE"),encode(hh,ee,None)
    negatives={ekey(a) for a in ee}
    rejected=set()
    if t is not None and key(t.hint) not in negatives:
        choice,new_t,withdraw=route(p,t)
        if choice is not None:
            return choice._replace(reason="STABLE_"+choice.reason),encode(hh,ee,new_t)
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
            return choice._replace(reason="NEW_"+mode+choice.reason),encode(hh,ee,new_t)
        rejected.add(k)
        if withdraw:
            hh=[hint for hint in hh if key(hint)!=k]
    return Choice(H,None,"UNKNOWN_NO_VIABLE_HINT"),encode(hh,ee,None)


def make_world():
    box=Definition(parts=[Part(id="body",primitive="box",half=HALF)])
    return World(definitions={"box":box},objects=[Object(id=name,kind="box",position=(x*Q,y*Q,1.),
        velocity=ZERO,mass=1,restitution=0,dynamic=i==0,drive_acceleration=64,
        agent=AgentState(mode="idle") if i==0 else None) for i,(name,(x,y)) in enumerate(zip(IDS,COORDS,strict=True))],
        dt=DT,environment=Environment(gravity=ZERO,ground_enabled=False))


def admit(w):
    assert w.version==2 and w.dt==DT and w.environment.gravity==ZERO and not w.environment.ground_enabled
    assert tuple(w.definitions)==("box",) and tuple(o.id for o in w.objects)==IDS
    d=w.definitions["box"]
    p,=d.parts
    assert not d.joints and not d.emotion_motors and p.id=="body" and p.primitive=="box"
    assert p.half==HALF and p.visible and p.collision and p.offset==p.rotation==ZERO and p.joint is p.mesh is p.sdf is None
    for i,o in enumerate(w.objects):
        assert o.kind=="box" and o.dynamic==(i==0) and o.mass==1 and o.restitution==0 and o.drive_acceleration==64
        assert o.rotation==o.angular_velocity==ZERO and o.scale==(1.,)*3 and not o.motion_loop and not o.motors
        assert not o.part_materials and not o.morph_weights and o.position[2]==1 and o.velocity[2]==0
        assert all(math.isfinite(v) and (v/Q).is_integer() for v in (*o.position,*o.velocity))
        if i==0:
            assert o.agent is not None and o.agent.mode=="idle" and not o.agent.memory and o.agent.decisions==0 and o.agent.distance==0
            if o.motion:
                k,=o.motion
                assert k.time==0 and k.velocity in COMMANDS and not k.targets and o.motion_start/DT in range(HORIZON)
        else:
            assert o.agent is None and not o.motion and o.motion_start==0 and o.velocity==ZERO
            assert o.position==(COORDS[i][0]*Q,COORDS[i][1]*Q,1.)


def gap(a,b):
    return max(abs(a.position[j]-b.position[j])-2*HALF[j] for j in range(3))


def swept(a,z,b):
    return max(max(b.position[j]-HALF[j]-(max(a.position[j],z.position[j])+HALF[j]),
                   min(a.position[j],z.position[j])-HALF[j]-(b.position[j]+HALF[j])) for j in range(3))


def sense(w):
    before=whash(w)
    geo=ReferenceGeometry()
    surfaces=[]
    for i,o in enumerate(w.objects):
        s,=geo.surfaces(o,w.definitions[o.kind])
        assert s.primitive=="box" and s.visible and s.collision and np.array_equal(s.center,np.asarray(o.position))
        assert np.array_equal(s.rotation,np.eye(3)) and np.array_equal(s.half,np.asarray(HALF))
        if i:
            surfaces.append((i,s))
    origin=np.asarray(w.objects[0].position,dtype=float)
    bands=[]
    for dx,dy in DIRS:
        ray=np.array([[float(dx),float(dy),0.]])
        band=[]
        for off in OFFSETS:
            point=origin.copy()
            point[0 if dx==0 else 1]+=off*Q
            readings=[]
            for i,s in surfaces:
                assert not (np.abs((point-s.center)@s.rotation)<=s.half+1e-5).all()
                t,_,_=ReferenceRenderer.hit(s,point,ray)
                v=float(t[0])
                assert not math.isnan(v) and v>1e-5
                readings.append((i,v))
            d=min(v for _,v in readings)
            band.append((qi(d),tuple(i for i,v in readings if v==d)) if d<=64*Q else (None,()))
        bands.append(tuple(band))
    assert whash(w)==before
    return tuple(bands)


def reach(w,bands):
    out=[]
    a=w.objects[0]
    for b in bands:
        dist,ids=b[1]
        i=ids[0] if len(ids)==1 else None
        g=None if i is None else qi(gap(a,w.objects[i]))
        rest=i is not None and a.velocity==w.objects[i].velocity==ZERO
        valid=bool(i is not None and rest and 8<dist<=12 and g>0)
        out.append((i,rest,g,valid))
    return tuple(out)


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
    assert l.initial in ROOTS and 0<=l.tick<=HORIZON and 0<=l.reserve<=CAP and all(v>=0 for v in l.stock)
    assert sum(l.stock)+l.reserve+l.spent==4 and l.reserve==1+len(l.accepted)-l.spent
    assert len({s for s,i,t in l.accepted})==len(l.accepted) and all(i in (1,2,3) and 0<t<=l.tick for s,i,t in l.accepted)
    assert all(l.stock[i-1]+sum(j==i for _,j,_ in l.accepted)==l.initial[i-1] for i in (1,2,3))
    dues=tuple(range(CADENCE,l.tick+1,CADENCE))
    assert l.spent==len(l.paid) and l.paid==(dues if l.alive else dues[:-1])
    assert l.alive==(l.missed is None)
    if not l.alive:
        assert l.missed==l.tick and l.tick%CADENCE==0 and l.reserve==0
    return h(l)


def packet(w,l,bands,local,previous=None,maintenance=0,grant=0,renewal=False):
    assert l.world==whash(w)
    ch=[]
    for b,(i,rest,g,valid) in zip(bands,local,strict=True):
        s=l.stock[i-1] if valid else None
        ch.append(Channel(tuple(x[0] for x in b),0 if s is None else 2 if s else 1,s))
    return Own(l.tick,pv(w)[0],l.reserve,l.alive,tuple(ch),previous,maintenance,grant,renewal)


def source(l,p,local,d):
    i,rest,g,valid=local[d]
    assert l.alive and p.alive and p.reserve==l.reserve<CAP and valid and rest and g>0
    assert p.channels[d].status==2 and p.channels[d].stock==l.stock[i-1]>0
    sid=h(("A","COLLECT_ONE",d,i,p.tick,l.world,ledger_hash(l),h(p)))
    assert all(sid!=s for s,j,t in l.accepted)
    return (sid,i)


class Trial:
    def __init__(self,case,root,retain):
        self.case,self.root,self.retain=case,root,retain
        self.w=make_world()
        self.physics=ReferencePhysics()
        admit(self.w)
        sha=whash(self.w)
        self.l=Ledger(0,sha,ROOTS[root],ROOTS[root],1,0,True,(),None,())
        self.bands=sense(self.w)
        self.local=reach(self.w,self.bands)
        self.p=packet(self.w,self.l,self.bands,self.local)
        self.state=observe(self.p,EMPTY_STATE,retain)
        self.history=[]  # evaluator only; never passed to selector/observer
        meta(["M",case,root,retain,sha,raw(self.w),self.l,ledger_hash(self.l),self.p,h(self.p),b64(self.state),self.bands,self.local])

    def step(self):
        l,w,p,state=self.l,self.w,self.p,self.state
        assert l.alive and p.alive and l.tick==p.tick<HORIZON and l.world==whash(w)
        assert self.local==reach(w,self.bands) and p==packet(w,l,self.bands,self.local,p.previous,p.maintenance,p.grant,p.renewal)
        oldl=ledger_hash(l)
        choice,selected=select(p,state)
        a,d,reason=choice
        assert 0<=a<=COLLECT and (a==COLLECT)==(d is not None)
        if a<4:
            assert width(p,a) and p.pv[3:] in (ZERO,MOVES[a])
        src=source(l,p,self.local,d) if a==COLLECT else None
        request=w.model_copy(deep=True)
        request.objects[0].motion=[Keyframe(time=0,velocity=COMMANDS[a])]
        request.objects[0].motion_start=l.tick*DT
        old,new=world_data(w),world_data(request)
        old["objects"][0]["motion"]=new["objects"][0]["motion"]
        old["objects"][0]["motion_start"]=new["objects"][0]["motion_start"]
        assert old==new and raw(w)==raw(request) and self.l is l and self.state is state
        req=whash(request)
        pre=["P",self.case,l.tick+1,l.world,req,oldl,h(p),bytesh(state),b64(selected),a,d,reason,src]
        reserve(PRE+RET)
        emit(pre,PRE)
        try:
            result=self.physics.step(request,l.tick*DT)
        except Exception as exc:
            emit(["NATIVE_EXCEPTION",self.case,l.tick+1,req,type(exc).__name__],RET)
            raise
        after=whash(result)
        actual=raw(result)
        try:
            admit(result)
            a0,a1=w.objects[0],result.objects[0]
            gaps=tuple(qi(swept(a0,a1,b)) for b in w.objects[1:])
            travel=sum(abs(qi(a1.position[j]-a0.position[j])) for j in (0,1))
            x,y=world_data(request),world_data(result)
            for u,v in zip(x["objects"],y["objects"],strict=True):
                u["position"],u["velocity"]=v["position"],v["velocity"]
            assert result is not w and result is not request and whash(w)==l.world and whash(request)==req and x==y
            assert a1.position==tuple(a0.position[j]+COMMANDS[a][j]*DT for j in range(3)) and a1.velocity==COMMANDS[a]
            assert all(g>0 for g in gaps) and travel==(4 if a<4 else 0) and pv(w)[1:]==pv(result)[1:]
            bands=sense(result)
            local=reach(result,bands)
            if src is not None:
                assert source(l,p,self.local,d)==src and local[d][3] and local[d][0]==src[1]
                assert a0.position==a1.position and a0.velocity==a1.velocity==ZERO
        except Exception as exc:
            emit(["INVALID_NATIVE_RETURN",self.case,l.tick+1,req,after,actual,type(exc).__name__],RET)
            raise
        t=l.tick+1
        r,spent,alive,paid,missed=l.reserve,l.spent,l.alive,l.paid,l.missed
        stocks=list(l.stock)
        accepted=l.accepted
        maintenance=grant=0
        if t%CADENCE==0:
            if r:
                r-=1; spent+=1; paid+=(t,); maintenance=1
            else:
                alive=False; missed=t; maintenance=2
        if src is not None:
            sid,i=src
            if not alive: grant=2
            elif r==CAP: grant=3
            elif stocks[i-1]==0: grant=4
            else:
                stocks[i-1]-=1; r+=1; accepted+=((sid,i,t),); grant=1
        ll=Ledger(t,after,l.initial,tuple(stocks),r,spent,alive,paid,missed,accepted)
        renewal=bool(maintenance==1 and l.reserve==CAP and r<CAP and alive)
        pp=packet(result,ll,bands,local,a,maintenance,grant,renewal)
        try:
            newl=ledger_hash(ll)
            ss=observe(pp,selected,self.retain)
        except Exception as exc:
            emit(["INVALID_POSTCOMMIT_SOURCE",self.case,t,req,after,actual,bands,local,ll,type(exc).__name__],RET)
            raise
        row=["R",self.case,t,after,newl,h(pp),actual,bands,local,gaps,travel,ll.stock,r,spent,alive,maintenance,grant,renewal,src,b64(ss)]
        emit(row,RET)
        self.history.append((p,state,choice,selected,pp,travel,src,self.bands,self.local))
        self.w,self.l,self.p,self.state,self.bands,self.local=result,ll,pp,ss,bands,local

    def end(self):
        grants=tuple(t for s,i,t in self.l.accepted)
        return (self.case,self.l.tick,self.l.alive,self.l.reserve,self.l.stock,self.l.spent,grants,
                sum(row[5] for row in self.history),tuple(t for t in grants if t>CADENCE),
                sum(row[5] for row in self.history if row[0].tick>=CADENCE),self.l.missed)


def prefix_equal(a,b,cut,exact_choice=False):
    if len(a.history)<cut or len(b.history)<cut:
        return False
    return all((x[0],x[2] if exact_choice else x[2][:2],x[4],x[5],x[6])==
               (y[0],y[2] if exact_choice else y[2][:2],y[4],y[5],y[6])
               for x,y in zip(a.history[:cut],b.history[:cut],strict=True))


def compare(f,r):
    tf=tr=motion=None
    witness=None
    for x,y in zip(f.history[CADENCE:],r.history[CADENCE:]):
        p,old,ch,selected,pp,travel,src,_,_=x
        rp,rold,rch,rselected,rpp,rtravel,rsrc,_,_=y
        if p!=rp or not prefix_equal(f,r,p.tick):
            break
        prior,neg,_=decode(old)
        _,rneg,_=decode(rold)
        _,_,ft=decode(selected)
        _,_,rt=decode(rselected)
        if tf is None and ft!=rt:
            tf=p.tick
            tr=(ft,rt)
            if (ft is not None and rt is not None and ft.hint.tick<CADENCE and ft.hint in prior
                    and ft.hint.offset==0 and rt.hint.tick==p.tick and rt.hint.offset==0):
                es=next((e for e in neg if ekey(e)==key(rt.hint) and e.tick<CADENCE),None)
                if es is not None and ekey(es) not in {ekey(e) for e in rneg}:
                    hr=f.history[ft.hint.tick]
                    er=f.history[es.tick]
                    oldh,olde=hr[0],er[0]
                    old_hit=hr[7][ft.hint.direction][OFFSETS.index(ft.hint.offset)]
                    old_reach=er[8][es.direction]
                    if (ft.hint in fresh_hints(oldh) and es in own_empty(olde)
                            and old_hit==(ft.hint.distance,(3,)) and old_reach[0]==1 and old_reach[3]):
                        witness=(ft.hint,es,h(oldh),h(olde),h(p),old_hit,old_reach)
        if ch.action!=rch.action:
            if pp.pv!=rpp.pv:
                motion=(p.tick,ch.action,rch.action,h(p),travel,rtravel,pp.pv,rpp.pv)
            break
    fe,re=f.end(),r.end()
    fg,rg=fe[8],re[8]
    return (f.root,tf,tr,motion,witness,fe,re,bool(fg and rg and (fg[0]<rg[0] or fe[9]<re[9])))


def run():
    meta(["LAW",95,IDS,COORDS,ROOTS,DT,Q,DIRS,OFFSETS,CAP,CADENCE,HORIZON,
          "P:case,return_tick,world,request,old_ledger,own,before_state_sha,selected160,action,channel,reason,source",
          "R:case,tick,world,new_ledger,own,pv24f64be,bands,reach,gaps,travel,stocks,reserve,spent,alive,maintenance,grant,renewal,source,state160",
          "hint:x,y,face,direction,tick,offset,distance; empty:direction,face,line,tick; state:counts,hints16x7,empty3x4,pad2,target_phase+hint7+pad24",
          "source:sha256 canonical (A,COLLECT_ONE,direction,material,tick,world,ledger,own); ledger tuple; own tuple; SHA state raw bytes; P/R reserve3072+8192"])
    cases=[Trial(2*root+int(not retain),root,retain) for root in range(2) for retain in (True,False)]
    meta(["WORLD_TEMPLATE",world_data(cases[0].w),whash(cases[0].w)])
    for c in cases:
        while c.l.alive and c.l.tick<CADENCE:
            c.step()
    gate=[]
    for i in (0,2):
        f,r=cases[i:i+2]
        same=prefix_equal(f,r,CADENCE,exact_choice=True) and f.p==r.p
        renewed=bool(same and f.p.renewal and r.p.renewal and f.history and any(z[4].grant==1 for z in f.history))
        gate.append((f.root,same,renewed,h(f.p),h(r.p)))
    meta(["PREFIX_GATE",gate])
    suffix=all(z[1] and z[2] for z in gate)
    if suffix:
        for c in cases:
            while c.l.alive and c.l.tick<HORIZON:
                c.step()
    paired=[compare(cases[i],cases[i+1]) for i in (0,2)]
    ends=[c.end() for c in cases]
    pos,neg=paired
    nfe,nre=neg[5:7]
    survival_nonworse=lambda f,r:f[1]>=r[1] and (f[2] or not r[2])
    nonworse=bool(nfe[8] and nre[8] and nfe[8][0]<=nre[8][0] and nfe[9]<=nre[9] and survival_nonworse(nfe,nre))
    closed=all(not c.l.alive or c.l.tick==HORIZON for c in cases)
    qualify=bool(all(z[1] and z[2] for z in gate) and pos[3] is not None and pos[4] is not None and pos[7]
                 and closed and nonworse and survival_nonworse(ends[0],ends[1]))
    emit(dict(kind="summary",result="E95_NATIVE_RECURRENT_FORAGING_COMPLETE_PENDING_EXTERNAL_AUDIT",
              run_status="COMPLETE" if suffix else "PREFIX_GATE_FAILED_SUFFIX_NOT_RUN",
              suffix_admitted=suffix,all_cases_closed=closed,actual_horizon_completed=[c.l.tick==HORIZON for c in cases],
              gate=gate,paired=paired,ends=ends,native_steps=sum(c.l.tick for c in cases),
              qualified_retention=qualify,all_alive=all(c.l.alive for c in cases)),FINAL)
