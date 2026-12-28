"""E116: two actual matched-own roots and bounded private viewpoint prospecting."""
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
IDS = ("A","O","C","D")
COORDS = (((0,0),(20,0),(40,12),(-72,0)),((0,0),(20,0),(40,80),(-72,0)))
DIRS = ((0,1),(1,0),(0,-1),(-1,0))  # N,E,S,W
OFFSETS = (-8,0,8)
MOVES = tuple((2.*x,2.*y,0.) for x,y in DIRS)
H, COLLECT = 4, 5
COMMANDS = MOVES + (ZERO,ZERO)
CAP, CADENCE, HORIZON = 2,16,32
ROOTS = ((0,1,1),(0,1,1))
RAW_CAP, PRE, RET, FINAL, META = 448976,3072,4096,8192,32768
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
    action:int|None
    channel:int|None
    reason:str


INIT, AWAIT, LANE, FALLBACK, APPROACH, STOP = range(6)
STATE = struct.Struct(">6b")
EMPTY_STATE = STATE.pack(INIT,-1,-1,-1,-1,-1)


def decode(s):
    assert type(s) is bytes and len(s)==STATE.size
    phase,near,probe,fallback,center,flank=STATE.unpack(s)
    assert phase in range(6)
    if near==-1:
        assert (probe,fallback,center,flank)==(-1,-1,-1,-1) and phase in (INIT,STOP)
    else:
        assert phase!=INIT and near in range(4) and probe in range(4)
        assert (near-probe)%2==1 and fallback==(near+2)%4
        assert 0<center<=64 and 0<flank<=64
    return phase,near,probe,fallback,center,flank


def width(p,d):
    return all(v is None or 12<v<=64 for v in p.channels[d].band)


def select(p,state):
    """Six bytes + current lawful own packet ONLY; no fixture, coordinate or ID."""
    assert type(p) is Own and p.alive and len(p.channels)==4 and 0<=p.reserve<=CAP
    assert p.pv[3:] in (*MOVES,ZERO)
    phase,near,probe,fallback,old_center,old_flank=decode(state)

    def answer(action,channel,reason,new_phase=phase):
        return Choice(action,channel,reason),STATE.pack(new_phase,near,probe,fallback,old_center,old_flank)

    def unknown(reason):
        return answer(None,None,"UNKNOWN_"+reason,STOP)

    def follow(d,reason,new_phase):
        dist=p.channels[d].band[1]
        if width(p,d) and dist is not None:
            if p.pv[3:] not in (ZERO,MOVES[d]):
                return answer(H,None,"BRAKE_"+reason,new_phase)
            return answer(d,None,reason,new_phase)
        if p.pv[3:]!=ZERO and dist is not None:
            return answer(H,None,"BRAKE_LOCAL_"+reason,new_phase)
        return unknown("NO_SUPPORTED_ROUTE")

    if phase==STOP:
        return unknown("STOPPED")
    if p.reserve==CAP:
        return answer(H,None,"FULL")
    if p.reserve==0 and (p.tick+1)%CADENCE==0:
        return answer(H,None,"ZERO_AT_DUE")
    if phase==INIT:
        if p.pv[3:]!=ZERO:
            return unknown("INIT_NOT_REST")
        candidates=[]
        for d,c in enumerate(p.channels):
            center=c.band[1]
            opposite=(d+2)%4
            distance=p.channels[opposite].band[1]
            side=tuple(k for k in range(4) if (d-k)%2==1)
            if (c.status==1 and c.stock==0 and center is not None and
                    c.band==(center,)*3 and distance is not None and width(p,opposite)
                    and all(width(p,k) for k in side)):
                window=CADENCE-p.tick%CADENCE+p.reserve*CADENCE
                cost=(max(0,distance-12)+3)//4+2+2
                if cost<window:
                    candidates.append((d,side[0],opposite,center))
        if len(candidates)!=1:
            return unknown("INIT_NO_UNIQUE_PROSPECT")
        near,probe,fallback,old_center=candidates[0]
        old_flank=old_center
        return answer(probe,None,"VOLUNTARY_PROSPECT",AWAIT)
    if phase==AWAIT:
        dx,dy=DIRS[near]
        sx,sy=DIRS[probe]
        flank=2 if (sx if dx==0 else sy)>0 else 0
        band=p.channels[near].band
        if p.previous!=probe or p.pv[3:]!=MOVES[probe] or band[1]!=old_center:
            return unknown("PROSPECT_SOURCE_MISMATCH")
        new=band[flank]
        if new is not None and new>old_flank and width(p,probe):
            return answer(probe,None,"FRESH_FARTHER_FLANK",LANE)
        if new is None:
            return answer(H,None,"NO_FARTHER_RETURN_BRAKE",FALLBACK)
        return unknown("AMBIGUOUS_FLANK")
    for d,c in enumerate(p.channels):
        if c.status==2:
            assert p.pv[3:]==ZERO and c.stock is not None and c.stock>0
            return answer(COLLECT,d,"LOCAL_AVAILABLE")
    if phase==LANE:
        if width(p,near) and p.channels[near].band[1] is not None:
            return follow(near,"APPROACH",APPROACH)
        if width(p,probe) and p.pv[3:] in (ZERO,MOVES[probe]):
            return answer(probe,None,"SAFE_LANE",LANE)
        return unknown("LANE_UNQUALIFIED")
    if phase==FALLBACK:
        return follow(fallback,"FALLBACK",FALLBACK)
    assert phase==APPROACH
    return follow(near,"APPROACH",APPROACH)


def make_world(root):
    box=Definition(parts=[Part(id="body",primitive="box",half=HALF)])
    return World(definitions={"box":box},objects=[Object(id=name,kind="box",position=(x*Q,y*Q,1.),
        velocity=ZERO,mass=1,restitution=0,dynamic=i==0,drive_acceleration=64,
        agent=AgentState(mode="idle") if i==0 else None) for i,(name,(x,y)) in enumerate(zip(IDS,COORDS[root],strict=True))],
        dt=DT,environment=Environment(gravity=ZERO,ground_enabled=False))


def admit(w,root):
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
            assert o.position==(COORDS[root][i][0]*Q,COORDS[root][i][1]*Q,1.)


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
    assert sum(l.stock)+l.reserve+l.spent==3 and l.reserve==1+len(l.accepted)-l.spent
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
    def __init__(self,root):
        self.case=self.root=root
        self.w=make_world(root)
        self.physics=ReferencePhysics()
        admit(self.w,root)
        sha=whash(self.w)
        self.l=Ledger(0,sha,ROOTS[root],ROOTS[root],1,0,True,(),None,())
        self.bands=sense(self.w)
        self.local=reach(self.w,self.bands)
        self.p=packet(self.w,self.l,self.bands,self.local)
        self.state=EMPTY_STATE
        self.unknown=False
        self.history=[]  # evaluator only; never passed to selector/observer
        meta(["M",root,sha,raw(self.w),self.l,ledger_hash(self.l),self.p,h(self.p),b64(self.state),self.bands,self.local])

    def step(self,decision=None):
        l,w,p,state=self.l,self.w,self.p,self.state
        assert l.alive and p.alive and l.tick==p.tick<HORIZON and l.world==whash(w)
        assert self.local==reach(w,self.bands) and p==packet(w,l,self.bands,self.local,p.previous,p.maintenance,p.grant,p.renewal)
        oldl=ledger_hash(l)
        choice,selected=select(p,state) if decision is None else decision
        decode(selected)
        a,d,reason=choice
        if a is None:
            assert d is None and decode(selected)[0]==STOP
            meta(["UNKNOWN",self.case,l.tick,h(p),bytesh(state),b64(selected),reason])
            self.unknown=True
            return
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
            admit(result,self.root)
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
        try:
            pp=packet(result,ll,bands,local,a,maintenance,grant,renewal)
            newl=ledger_hash(ll)
            ss=selected
        except Exception as exc:
            emit(["INVALID_POSTCOMMIT_SOURCE",self.case,t,req,after,actual,bands,local,ll,type(exc).__name__],RET)
            raise
        row=["R",self.case,t,after,newl,h(pp),actual,bands,local,gaps,travel,ll.stock,r,spent,alive,maintenance,grant,renewal,src,b64(ss)]
        emit(row,RET)
        self.history.append((p,state,choice,selected,pp,travel,src,self.bands,self.local))
        self.w,self.l,self.p,self.state,self.bands,self.local=result,ll,pp,ss,bands,local

    def end(self):
        return (self.case,self.l.tick,self.l.alive,self.l.reserve,self.l.stock,self.l.spent,
                self.l.accepted,self.l.missed,self.unknown,h(self.p),b64(self.state),
                sum(row[5] for row in self.history))


def run():
    meta(["LAW",116,IDS,COORDS,ROOTS,DT,Q,DIRS,OFFSETS,CAP,CADENCE,HORIZON,
          "P:case,return_tick,world,request,old_ledger,own,before_state_sha,selected6,action,channel,reason,source",
          "R:case,tick,world,new_ledger,own,pv24f64be,bands,reach,gaps,travel,stocks,reserve,spent,alive,maintenance,grant,renewal,source,state6",
          "state:signed phase,near,probe,fallback,old_center,old_flank; source:sha256 canonical (A,COLLECT_ONE,direction,material,tick,world,ledger,own)"])
    cases=[Trial(root) for root in range(2)]
    for c in cases:
        meta(["WORLD_TEMPLATE",c.case,world_data(c.w),whash(c.w)])
    same=canonical(cases[0].p)==canonical(cases[1].p)
    expected=(
        Channel((None,None,None),0,None),Channel((12,12,12),1,0),
        Channel((None,None,None),0,None),Channel((64,64,64),0,None))
    qualified=all(c.p==Own(0,(0.,0.,1.,0.,0.,0.),1,True,expected,None,0,0,False)
                  for c in cases)
    meta(["INITIAL_MATCH",same,qualified,h(cases[0].p),h(cases[1].p)])
    first=[select(c.p,c.state) for c in cases] if same and qualified else []
    gate=bool(same and qualified and first[0]==first[1] and first[0][0]==Choice(0,None,"VOLUNTARY_PROSPECT"))
    meta(["FIRST_GATE",gate,[(ch,b64(st)) for ch,st in first]])
    if gate:
        for c,decision in zip(cases,first,strict=True):
            c.step(decision)
        for c in cases:
            while c.l.alive and c.l.tick<17 and not c.l.accepted and not c.unknown:
                c.step()
    emit(dict(kind="summary",result="E116_EMBODIED_VIEWPOINT_PROSPECTING_COMPLETE_PENDING_EXTERNAL_AUDIT",
              gate=gate,ends=[c.end() for c in cases],native_steps=sum(c.l.tick for c in cases),
              run_status="COMPLETE_OR_CENSORED" if gate else "GATE_FAILED_NOT_RUN"),FINAL)
