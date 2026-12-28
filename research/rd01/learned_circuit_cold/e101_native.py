"""E101: own actual switch action, subsequent native gate motion and access."""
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
IDS,COORDS=("A","W","E","N","S"),((0,0),(-20,0),(20,0),(0,24),(0,-24))
DIRS=((0,1),(1,0),(0,-1),(-1,0))
OFFSETS=(-8,0,8)
MOVES=tuple((6.*x,6.*y,0.) for x,y in DIRS)
H,PRESS,RELEASE=4,5,6
COMMANDS=MOVES+(ZERO,)*3
IDLE,OPENING,OPEN,CLOSING=0,1,2,3
W,E=1,2  # public local button directions, not mapped gate identity
N,S=1,2  # public service direction mask, separate from evaluator gate indices 3,4
HORIZON=50
RAW_CAP,PRE,RET,META,FINAL=448976,640,1344,32768,8192
PAIRS=tuple((i,j) for i in range(5) for j in range(i+1,5))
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
def raw(w): return b64(struct.pack(">30d",*(v for row in pv(w) for v in row)))


def qi(v):
    x=float(v)/Q
    assert math.isfinite(x) and x.is_integer()
    return int(x)


class Own(NamedTuple):
    tick:int
    job:int
    goal:int
    pv:tuple
    bands:tuple   # true q range or bounded MISS (None), never hit identity
    buttons:tuple  # W/E actual local unique/rest qualification, not mapped gate
    phase:int
    previous:int|None
    ack:int  # generic PRESS/RELEASE acceptance, no button or gate identity
    done:bool


class Choice(NamedTuple):
    action:int
    button:int|None
    reason:str


# Only these 16 bytes persist for owner. 0/1 mapW,2/3 mapE incl dates;
# 4 private selected button,5 privately observed open direction,6 own served mask,
# 7 owner cycle phase (0 await opening,1 outbound,2 return,3 release,4 awaiting close),
# 8 own current job; 9..15 zero. No evaluator identity, global state or audit tape.
EMPTY=bytes(16)


def mem(s):
    assert type(s) is bytes and len(s)==16 and not any(s[9:])
    assert s[0] in (0,N,S) and s[2] in (0,N,S) and s[4] in (0,W,E) and s[5] in (0,N,S)
    assert 0<=s[6]<=3 and 0<=s[7]<=4 and 0<=s[8]<=2 and s[1]<=HORIZON and s[3]<=HORIZON
    return bytearray(s)


def at(p,y): return p.pv[:3]==(0.,y*Q,1.) and p.pv[3:]==ZERO
def width(p,d): return all(v is None or 20<v<=64 for v in p.bands[d])
def yc(direction): return 24 if direction==N else -24


def opened(p):
    """Actual own fresh open-width effect at rest, not an evaluator direction."""
    if p.phase!=OPEN or not at(p,0): return 0
    n,s=p.bands[0],p.bands[2]
    if all(v is None for v in n) and all(v is not None and 0<v<=20 for v in s): return N
    if all(v is None for v in s) and all(v is not None and 0<v<=20 for v in n): return S
    return 0


def observe(p,state,retain):
    s=mem(state)
    assert type(p) is Own and p.goal==(3 if p.job==1 else S)
    if s[8]!=p.job:
        assert p.job==s[8]+1 and at(p,0) and p.phase==IDLE
        if p.job==2 and not retain: s[:4]=bytes(4)
        s[4:8]=bytes(4); s[8]=p.job
    if p.phase==IDLE:
        s[4]=s[5]=s[7]=0
    if p.phase==OPEN and s[4] and s[7]==0:
        direction=opened(p)
        if direction:
            i=0 if s[4]==W else 2
            s[i],s[i+1]=direction,p.tick
            s[5]=direction
            s[7]=1 if p.goal&direction and not s[6]&direction else 3
    if p.phase==OPEN and s[7]==1 and s[5] and at(p,yc(s[5])):
        s[6]|=s[5]; s[7]=2
    if p.phase==OPEN and s[7]==2 and at(p,0): s[7]=3
    return bytes(s)


def select(p,state):
    """Same bounded current selector. Previous association is only a hypothesis."""
    s=mem(state)
    assert not p.done and p.job==s[8] and p.pv[0]==0 and p.pv[3:] in (ZERO,MOVES[0],MOVES[2])
    if p.phase==IDLE:
        assert at(p,0) and not s[4]
        remaining=p.goal&~s[6]
        known=[b for b,i in ((W,0),(E,2)) if s[i]&remaining and p.buttons[b-1]]
        unknown=[b for b,i in ((W,0),(E,2)) if not s[i] and p.buttons[b-1]]
        if known or unknown:
            b=(known or unknown)[0]; s[4]=b
            return Choice(PRESS,b,"KNOWN_EFFECT" if known else "UNKNOWN_TRY"),bytes(s)
        return Choice(H,None,"NO_SUPPORTED_BUTTON"),bytes(s)
    if p.phase in (OPENING,CLOSING): return Choice(H,None,"WAIT_ACTUAL_GATE"),bytes(s)
    assert p.phase==OPEN
    if s[7] in (1,2) and s[5]:
        destination=yc(s[5]) if s[7]==1 else 0
        y=qi(p.pv[1]); d=0 if destination>y else 2
        if y==destination: return Choice(H,None,"BRAKE_AT_ACCESS_OR_HOME"),bytes(s)
        assert abs(destination-y)>=12
        if width(p,d) and p.pv[3:] in (ZERO,MOVES[d]):
            return Choice(d,None,"FRESH_WIDTH_TRAVEL"),bytes(s)
        return Choice(H,None,"BRAKE_OR_WIDTH_UNKNOWN"),bytes(s)
    if s[7]==3 and s[4] and at(p,0) and p.buttons[s[4]-1]:
        s[7]=4
        return Choice(RELEASE,s[4],"LOCAL_RELEASE"),bytes(s)
    return Choice(H,None,"UNKNOWN_EFFECT"),bytes(s)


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
        if i in (1,2):
            assert not o.motion and o.motion_start==0 and o.velocity==ZERO and o.position==(COORDS[i][0]*Q,0.,1.)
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


class Circuit(NamedTuple):
    tick:int
    world:str
    phase:int
    stage:int
    button:int
    gate:int  # evaluator only
    job:int
    served:int
    done:bool
    open_tick:int|None
    cycle_service:bool
    accepted:tuple  # source ID, op, button, actual gate, commit tick
    services:tuple  # job, own actual direction, native rest tick, actual opening tick, press source
    cycles:tuple    # job, button, actual gate, actual service, actual close tick
    first_complete:int|None


def ch(c):
    assert 0<=c.tick<=HORIZON and c.phase in (IDLE,OPENING,OPEN,CLOSING) and c.stage in (0,1,2)
    assert c.job in (1,2) and c.served&~(3 if c.job==1 else S)==0
    assert len({s for s,a,b,g,t in c.accepted})==len(c.accepted)
    assert all(a in (PRESS,RELEASE) and b in (W,E) and g in (3,4) and 0<t<=c.tick for s,a,b,g,t in c.accepted)
    if c.phase==IDLE: assert c.stage==0 and c.button==c.gate==0 and c.open_tick is None and not c.cycle_service
    else: assert c.button in (W,E) and c.gate in (3,4)
    if c.done: assert c.phase==IDLE and c.job==2 and c.served==S
    return h(c)


def packet(w,c,bands,local,previous=None,ack=0):
    assert wh(w)==c.world
    return Own(c.tick,c.job,3 if c.job==1 else S,pv(w)[0],tuple(tuple(r[0] for r in b) for b in bands),
               tuple(g[3] for g in local),c.phase,previous,ack,c.done)


def both_closed(w): return all(w.objects[i].position[0]==0 and w.objects[i].velocity==ZERO for i in (3,4))


def physical_phase(w,c):
    if c.phase==IDLE: return both_closed(w)
    g=w.objects[c.gate]; other=w.objects[7-c.gate]
    if other.position[0]!=0 or other.velocity!=ZERO: return False
    if c.phase==OPEN: return g.position[0]==24*Q and g.velocity==ZERO
    q=12*c.stage if c.phase==OPENING else 24-12*c.stage
    v=ZERO if c.stage==0 else MOVES[1 if c.phase==OPENING else 3]
    return g.position[0]==q*Q and g.velocity==v


def source(c,p,local,choice):
    a,b,_=choice
    assert a in (PRESS,RELEASE) and b in (W,E) and p.buttons[b-1] and local[b-1][3] and at(p,0)
    assert (a==PRESS and c.phase==IDLE) or (a==RELEASE and c.phase==OPEN and c.button==b)
    sid=h(("A",a,b,p.tick,c.world,ch(c),h(p)))
    assert all(sid!=s for s,op,bu,g,t in c.accepted)
    return sid


class Hist(NamedTuple):
    p:Own
    state:bytes
    choice:Choice
    selected:bytes
    post:Own
    poststate:bytes
    source:str|None
    native_raw:str
    events:tuple


class Trial:
    def __init__(self,case,root,retain):
        self.case,self.root,self.retain=case,root,retain
        self.w=make_world(); self.physics=ReferencePhysics(); admit(self.w)
        sha=wh(self.w)
        self.c=Circuit(0,sha,IDLE,0,0,0,1,0,False,None,False,(),(),(),None)
        self.bands=sense(self.w); self.local=reach(self.w,self.bands)
        self.p=packet(self.w,self.c,self.bands,self.local); self.state=observe(self.p,EMPTY,retain)
        self.history=[]  # evaluator-only actual evidence, never provided to actor
        meta(["M",case,root,retain,sha,raw(self.w),self.c,ch(self.c),self.p,h(self.p),b64(self.state),self.bands,self.local])

    def step(self):
        c,w,p,state=self.c,self.w,self.p,self.state
        assert c.tick==p.tick<HORIZON and not c.done and c.world==wh(w) and physical_phase(w,c)
        assert self.local==reach(w,self.bands) and p==packet(w,c,self.bands,self.local,p.previous,p.ack)
        choice,selected=select(p,state); a,b,reason=choice
        assert a in (0,2,H,PRESS,RELEASE)
        if a in (0,2): assert c.phase==OPEN and width(p,a) and p.pv[3:] in (ZERO,MOVES[a])
        sid=source(c,p,self.local,choice) if a in (PRESS,RELEASE) else None
        if a==PRESS: assert both_closed(w)
        if a==RELEASE: assert physical_phase(w,c)
        gcmd=None
        request=w.model_copy(deep=True)
        request.objects[0].motion=[Keyframe(time=0,velocity=COMMANDS[a])]; request.objects[0].motion_start=c.tick*DT
        if c.phase in (OPENING,CLOSING):
            gcmd=(c.gate,H if c.stage==2 else 1 if c.phase==OPENING else 3)
            request.objects[gcmd[0]].motion=[Keyframe(time=0,velocity=COMMANDS[gcmd[1]])]
            request.objects[gcmd[0]].motion_start=c.tick*DT
        x,y=wd(w),wd(request)
        for i in ((0,gcmd[0]) if gcmd else (0,)):
            x["objects"][i]["motion"]=y["objects"][i]["motion"]
            x["objects"][i]["motion_start"]=y["objects"][i]["motion_start"]
        assert x==y and raw(w)==raw(request) and self.c is c and self.state is state
        req=wh(request)
        reserve(PRE+RET)
        emit(["P",self.case,c.tick+1,c.world,req,ch(c),h(p),bh(state),b64(selected),choice,sid,gcmd],PRE)
        try: result=self.physics.step(request,c.tick*DT)
        except Exception as exc:
            emit(["NATIVE_EXCEPTION",self.case,c.tick+1,req,type(exc).__name__],RET); raise
        after=wh(result); actual=raw(result)
        try:
            admit(result)
            gaps=tuple(qi(swept(w.objects[i],result.objects[i],w.objects[j],result.objects[j])) for i,j in PAIRS)
            x,y=wd(request),wd(result)
            for u,v in zip(x["objects"],y["objects"],strict=True): u["position"],u["velocity"]=v["position"],v["velocity"]
            assert result is not w and result is not request and wh(w)==c.world and wh(request)==req and x==y
            for i,(o,z) in enumerate(zip(w.objects,result.objects,strict=True)):
                v=COMMANDS[a] if i==0 else COMMANDS[gcmd[1]] if gcmd is not None and i==gcmd[0] else ZERO
                assert z.position==tuple(o.position[j]+v[j]*DT for j in range(3)) and z.velocity==v
            assert all(g>0 for g in gaps)
            bands=sense(result); local=reach(result,bands)
            if sid is not None:
                assert source(c,p,self.local,choice)==sid and local[b-1][3]
                assert w.objects[0].position==result.objects[0].position and w.objects[0].velocity==result.objects[0].velocity==ZERO
                assert physical_phase(result,c)
        except Exception as exc:
            emit(["INVALID_NATIVE_RETURN",self.case,c.tick+1,req,after,actual,type(exc).__name__],RET); raise
        t=c.tick+1
        events=[]
        try:
            phase,stage,button,gate=c.phase,c.stage,c.button,c.gate
            job,served,done=c.job,c.served,c.done
            op,served_cycle=c.open_tick,c.cycle_service
            accepted,services,cycles,first=c.accepted,c.services,c.cycles,c.first_complete
            ack=0
            if a==PRESS:
                button=b; gate=(3 if b==W else 4) if self.root==0 else (4 if b==W else 3)
                phase,stage=OPENING,0; op=None; served_cycle=False
                accepted+=((sid,a,b,gate,t),); ack=PRESS; events.append(("PRESS",b,gate))
            elif a==RELEASE:
                phase,stage=CLOSING,0
                accepted+=((sid,a,b,gate,t),); ack=RELEASE; events.append(("RELEASE",b,gate))
            elif c.phase in (OPENING,CLOSING):
                if c.stage<2: stage+=1
                elif c.phase==OPENING:
                    phase,stage=OPEN,0
                    provisional=Circuit(t,after,phase,stage,button,gate,job,served,done,None,served_cycle,accepted,services,cycles,first)
                    observed=opened(packet(result,provisional,bands,local,a,ack))
                    if observed==(N if gate==3 else S): op=t
                    events.append(("OPEN",observed))
                else:
                    assert both_closed(result) and result.objects[0].position==(0.,0.,1.) and result.objects[0].velocity==ZERO
                    cycles+=((job,button,gate,served_cycle,t),); events.append(("CLOSED",int(served_cycle)))
                    phase,stage,button,gate=IDLE,0,0,0; op=None; served_cycle=False
                    if served==(3 if job==1 else S):
                        if job==1: first=t; job=2; served=0; events.append(("NEW_JOB",2))
                        else: done=True; events.append(("DONE",2))
            if c.phase==OPEN and a==H and c.open_tick is not None and not c.cycle_service:
                direction=N if c.gate==3 else S
                if result.objects[0].position==(0.,yc(direction)*Q,1.) and result.objects[0].velocity==ZERO:
                    press=c.accepted[-1]
                    base=c.tick-len(self.history)
                    idx=c.open_tick-base-1
                    assert 0<=idx<len(self.history)
                    opening=self.history[idx]
                    assert opening.post.tick==c.open_tick
                    assert press[1]==PRESS and press[2:4]==(c.button,c.gate) and opened(opening.post)==direction
                    assert selected[4:6]==bytes((c.button,direction)) and selected[7]==1
                    assert (3 if job==1 else S)&direction and not served&direction
                    served|=direction; served_cycle=True
                    services+=((job,direction,t,c.open_tick,press[0]),); events.append(("SERVICE",direction,c.open_tick))
            cc=Circuit(t,after,phase,stage,button,gate,job,served,done,op,served_cycle,accepted,services,cycles,first)
            assert physical_phase(result,cc)
            newc=ch(cc); pp=packet(result,cc,bands,local,a,ack); ss=observe(pp,selected,self.retain)
            assert ss[6]==cc.served
        except Exception as exc:
            emit(["INVALID_COMMIT",self.case,t,req,after,actual,bands,local,events,type(exc).__name__],RET); raise
        # Full circuit history is reconstructed from actual P/R deltas, only compact phase is repeated.
        compact=(phase,stage,button,gate,job,served,done,op,served_cycle,first)
        emit(["R",self.case,t,after,newc,h(pp),actual,bands,local,gaps,compact,events,b64(ss)],RET)
        self.history.append(Hist(p,state,choice,selected,pp,ss,sid,actual,tuple(events)))
        self.w,self.c,self.p,self.state,self.bands,self.local=result,cc,pp,ss,bands,local

    def end(self):
        c=self.c
        second_press=tuple((b,g,t) for s,a,b,g,t in c.accepted if a==PRESS and c.first_complete is not None and t>c.first_complete)
        second_service=tuple((d,t,o) for j,d,t,o,s in c.services if j==2)
        second_cycles=tuple((b,g,s,t) for j,b,g,s,t in c.cycles if j==2)
        return (self.case,c.tick,c.done,c.first_complete,None if c.first_complete is None else c.tick-c.first_complete,
                second_press,second_service,second_cycles,pv(self.w),c.served)


def prefix_equal(a,b):
    if a.c.first_complete is None or a.c.first_complete!=b.c.first_complete: return False
    n=a.c.first_complete
    return all((x.p,x.state,x.choice,x.selected,x.post,x.source,x.native_raw,x.events)==
               (y.p,y.state,y.choice,y.selected,y.post,y.source,y.native_raw,y.events)
               for x,y in zip(a.history[:n],b.history[:n],strict=True))


def compare(f,r):
    if f.c.first_complete is None or r.c.first_complete is None: return (f.root,None,None,None,f.end(),r.end())
    n=f.c.first_complete
    if n>=len(f.history) or n>=len(r.history): return (f.root,None,None,None,f.end(),r.end())
    x,y=f.history[n],r.history[n]
    same=x.p==y.p
    earlier=None
    if x.choice.action==PRESS:
        b=x.choice.button; i=0 if b==W else 2; direction,t=x.state[i:i+2]
        if direction==S and 0<t<=n:
            o=f.history[t-1]
            # The actual historical OWNER-selected button/effect at earlier real OPEN.
            if opened(o.post)==S and o.poststate[i:i+2]==bytes((S,t)) and o.poststate[4]==b:
                earlier=(b,direction,t,h(o.post),o.post.bands)
    actual=(same,x.choice,y.choice,x.source,y.source,h(x.p),x.state.hex(),y.state.hex())
    return (f.root,actual,earlier,x.choice.button!=y.choice.button if same else None,f.end(),r.end())


def run():
    meta(["LAW",101,IDS,COORDS,DIRS,OFFSETS,Q,DT,HORIZON,
          "P:case,tick,oldworld,request,oldcircuit,oldown,oldstate_sha,selected16,choice,source,gate_track",
          "R:case,tick,returnedworld,newcircuit,newown,pv30f64be,bands,local,gaps10,compact_circuit,events,state16",
          "compact:phase,stage,button,gate,job,served,done,open_tick,cycle_service,first_complete; accepted reconstructed from P.source and R PRESS/RELEASE; services from actual SERVICE and earlier press; cycles from CLOSED prior phase.",
          "owner16:W map,date,E map,date,active,observed,served,cycle phase,job,pad7. Exact native A and gate tracks; unknown fixed research wiring evaluator-only."])
    cases=[Trial(2*root+int(not retain),root,retain) for root in range(2) for retain in (True,False)]
    meta(["WORLD_TEMPLATE",wd(cases[0].w),wh(cases[0].w)])
    for c in cases:
        while c.c.tick<HORIZON and c.c.job==1 and not c.c.done: c.step()
    pairs=[prefix_equal(cases[i],cases[i+1]) for i in (0,2)]
    same=all(c.c.job==2 and c.c.first_complete==c.c.tick and c.c.phase==IDLE and at(c.p,0) and c.p==cases[0].p
             and len(c.c.services)==2 and {d for j,d,t,o,s in c.c.services}=={N,S} and len(c.c.cycles)==2 and all(s for j,b,g,s,t in c.c.cycles)
             for c in cases)
    gate=bool(all(pairs) and same)
    meta(["SECOND_JOB_GATE",pairs,same,gate,[(c.case,c.c.tick,c.c.first_complete,c.p,h(c.p),b64(c.state),raw(c.w),c.c.services,c.c.cycles) for c in cases]])
    if gate:
        for c in cases:
            while c.c.tick<HORIZON and not c.c.done: c.step()
    paired=[compare(cases[i],cases[i+1]) for i in (0,2)]
    ends=[c.end() for c in cases]
    qualified=bool(gate and all(c.c.done for c in cases) and all(q[1] and q[1][0] and q[2] for q in paired) and
                   any(q[3] and q[4][4]<q[5][4] for q in paired) and all(q[4][4]<=q[5][4] for q in paired))
    emit(dict(kind="summary",result="E101_NATIVE_CIRCUIT_AFFORDANCE_COMPLETE_PENDING_EXTERNAL_AUDIT",
              run_status="COMPLETE" if gate else "SECOND_JOB_GATE_FAILED_SUFFIX_NOT_RUN",second_admitted=gate,
              matched_prefix=pairs,all_current_equal=same,paired=paired,ends=ends,actual_done=[c.c.done for c in cases],
              native_steps=sum(c.c.tick for c in cases),qualified_retention=qualified),FINAL)
