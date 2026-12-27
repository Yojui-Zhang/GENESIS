"""E84 actual two-owner functional station handoff; independent current sources."""
from hashlib import sha256
import json
import math
from typing import NamedTuple

import numpy as np
from genesis_lite.world.autonomy import AgentState
from genesis_lite.world.contracts import Definition, Environment, Joint, Keyframe, Motor, Object, Part, World
from genesis_lite.world.geometry import ReferenceGeometry
from genesis_lite.world.physics import ReferencePhysics
from genesis_lite.world.render import ReferenceRenderer
from genesis_lite.world.timeline import digest

Q,DT=1/64,1/32
ZERO=(0.,)*3
IDS=("A","P","D","B")
HINGE="hinge"
STATIONS=((24*Q*math.cos(.5),24*Q*math.sin(.5),1.),
          (24*Q*math.cos(.5),-24*Q*math.sin(.5),1.))
BINIT=(STATIONS[1][0]+24*Q,STATIONS[1][1],1.)
W=(-2.,0.,0.)
HORIZON=10
RANGE,NEAR,GAP,EPS=64*Q,6.5*Q,.5*Q,1e-5
OFFSETS=(-8,0,8)
CAP,PRE,RET,FINAL,META=448976,3072,8192,8192,32768
used=meta_used=0


def canon(v):
    return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode("ascii")


def h(v):
    return sha256(canon(v)).hexdigest()


def size(v):
    return len(canon(v))+1


def emit(v,limit=8192):
    global used
    raw=canon(v)
    n=len(raw)+1
    assert n<=limit and used+n<=CAP
    used+=n
    print(raw.decode("ascii"),flush=True)


def reserve(n):
    if used+n+FINAL>CAP:
        emit(["RESOURCE_CENSOR",used,n],FINAL)
        raise RuntimeError("RESOURCE_CENSOR")


def meta(v):
    global meta_used
    n=size(v)
    assert meta_used+n<=META
    reserve(n)
    emit(v)
    meta_used+=n


def stop(reason,details):
    emit(["INVALID",reason,details],FINAL)
    raise RuntimeError(reason)


def hx(a):
    return tuple(float(x).hex() for x in a)


def unhex(a):
    return tuple(float.fromhex(x) for x in a)


def val(w):
    return w.model_dump(mode="json")


def wh(w):
    return digest(val(w))


def raw(w):
    return tuple(hx((*o.position,*o.velocity)) for o in w.objects)


def motor(w):
    m=w.objects[0].motors[HINGE]
    return hx((m.angle,m.speed,m.target))


def tracks(w):
    out=[]
    for idx in (0,3):
        o=w.objects[idx]
        if not o.motion:
            assert o.motion_start==0.
            out.append(None)
            continue
        k,=o.motion
        out.append((float(o.motion_start).hex(),float(k.time).hex(),hx(k.velocity),
                    float(k.targets[HINGE]).hex() if idx==0 else None))
    return tuple(out)


def make_world():
    rig=Definition(joints=[Joint(id=HINGE,offset=ZERO,axis=(0.,0.,1.),limits=(-1.,1.),
                                  inertia=1/1024,stiffness=1.,damping=1/32,torque_limit=4.)],
                   parts=[Part(id="core",primitive="box",half=(3*Q,)*3),
                          Part(id="shaft",joint=HINGE,primitive="box",offset=(8*Q,0.,0.),half=(8*Q,Q,Q)),
                          Part(id="tip",joint=HINGE,primitive="box",offset=(16*Q,0.,0.),half=(2*Q,)*3)])
    station=Definition(parts=[Part(id="station",primitive="box",half=(2*Q,)*3)])
    body=Definition(parts=[Part(id="body",primitive="box",half=(8*Q,)*3)])
    a=Object(id="A",kind="rig",position=(0.,0.,1.),velocity=ZERO,mass=1.,restitution=0.,dynamic=True,
             drive_acceleration=64,motors={HINGE:Motor(angle=0.,speed=0.,target=0.)},agent=AgentState(mode="idle"))
    fixed=[Object(id=n,kind="station",position=p,velocity=ZERO,mass=1.,restitution=0.,
                  dynamic=False,drive_acceleration=64) for n,p in zip(("P","D"),STATIONS,strict=True)]
    b=Object(id="B",kind="body",position=BINIT,velocity=ZERO,mass=1.,restitution=0.,dynamic=True,
             drive_acceleration=64,agent=AgentState(mode="idle"))
    return World(definitions={"rig":rig,"station":station,"body":body},objects=[a,*fixed,b],dt=DT,
                 environment=Environment(gravity=ZERO,ground_enabled=False))


def admit(w):
    assert w.version==2 and w.dt==DT and w.environment.gravity==ZERO and not w.environment.ground_enabled
    assert tuple(w.definitions)==("rig","station","body") and tuple(o.id for o in w.objects)==IDS
    rig,station,body=(w.definitions[k] for k in ("rig","station","body"))
    j,=rig.joints
    assert (j.id,j.parent,j.offset,j.axis,j.limits,j.inertia,j.stiffness,j.damping,j.torque_limit)==(
        HINGE,None,ZERO,(0.,0.,1.),(-1.,1.),1/1024,1.,1/32,4.)
    assert not rig.emotion_motors and not station.joints and not station.emotion_motors
    assert not body.joints and not body.emotion_motors
    assert tuple((p.id,p.joint,p.offset,p.half) for p in rig.parts)==(
        ("core",None,ZERO,(3*Q,)*3),("shaft",HINGE,(8*Q,0.,0.),(8*Q,Q,Q)),
        ("tip",HINGE,(16*Q,0.,0.),(2*Q,)*3))
    sp,=station.parts
    bp,=body.parts
    assert (sp.id,sp.joint,sp.offset,sp.half)==("station",None,ZERO,(2*Q,)*3)
    assert (bp.id,bp.joint,bp.offset,bp.half)==("body",None,ZERO,(8*Q,)*3)
    for part in (*rig.parts,sp,bp):
        assert part.primitive=="box" and part.visible and part.collision and part.mass==1.
        assert part.rotation==ZERO and part.mesh is part.sdf is None
    for i,o in enumerate(w.objects):
        assert o.kind==("rig","station","station","body")[i] and o.dynamic==(i in (0,3))
        assert o.mass==1. and o.restitution==0. and o.drive_acceleration==64
        assert o.rotation==o.angular_velocity==ZERO and o.scale==(1.,)*3
        assert not o.motion_loop and not o.morph_weights and not o.part_materials
        assert all(math.isfinite(float(x)) for x in (*o.position,*o.velocity))
        assert o.position[2]==1. and o.velocity[2]==0.
        if i==0:
            assert o.position==(0.,0.,1.) and o.velocity==ZERO and set(o.motors)=={HINGE}
            m=o.motors[HINGE]
            assert -1.<m.angle<1. and math.isfinite(m.speed) and m.target==0.
            if o.motion:
                k,=o.motion
                assert k.time==0. and k.velocity==ZERO and set(k.targets)=={HINGE}
                assert k.targets[HINGE] in (-.5,.5) and o.motion_start/DT in range(HORIZON)
        elif i==3:
            assert not o.motors and o.position[1:]==BINIT[1:] and o.velocity in (ZERO,W)
            if o.motion:
                k,=o.motion
                assert k.time==0. and k.velocity in (ZERO,W) and not k.targets and o.motion_start/DT in range(HORIZON)
        else:
            assert o.position==STATIONS[i-1] and o.velocity==ZERO and o.agent is None
            assert not o.motion and not o.motors and o.motion_start==0.
        if i in (0,3):
            assert o.agent is not None and o.agent.mode=="idle" and not o.agent.memory
            assert o.agent.distance==o.agent.decisions==0
            if not o.motion:assert o.motion_start==0.


class Ray(NamedTuple):
    raw_distances:tuple  # actual f64 distances in Geom.surfaces order, excluding self
    nearest:tuple        # actual bounded nearest (object,part), ties explicit
    reading:str|None


class Geom(NamedTuple):
    surfaces:tuple   # named actual centres, rotations, bounds, fixed halves in world definition
    object_gaps:tuple
    a_direction:tuple|None
    a_ray:Ray|None
    a_tag:str|None
    b_band:tuple|None
    b_tag:str|None


def ray(origin,direction,others):
    ds=[]
    for name,part,s in others:
        assert not (np.abs((origin-s.center)@s.rotation)<=s.half+EPS).all()
        t,_,_=ReferenceRenderer.hit(s,origin,np.array([direction],dtype=float))
        d=float(t[0])
        assert not math.isnan(d) and d>EPS
        ds.append((name,part,d))
    nearest=min(d for _,_,d in ds)
    ids=tuple((n,p) for n,p,d in ds if d==nearest) if nearest<=RANGE else ()
    return Ray(tuple(d.hex() for n,p,d in ds),ids,nearest.hex() if ids else None)


def geometry(w,active):
    """Actual all-object surfaces; only active owners receive real sensor calls."""
    before=wh(w)
    geo=ReferenceGeometry()
    all_s=[]
    bounds=[]
    for o in w.objects:
        d=w.definitions[o.kind]
        ss=geo.surfaces(o,d)
        for part,s in zip(d.parts,ss,strict=True):
            assert s.primitive=="box" and s.visible and s.collision
            assert np.isfinite(s.center).all() and np.isfinite(s.rotation).all() and np.isfinite(s.half).all()
            assert np.all(s.half>0)
            all_s.append((o.id,part.id,s))
        bounds.append((np.min([s.bounds()[0] for s in ss],axis=0),np.max([s.bounds()[1] for s in ss],axis=0)))
    surfaces=tuple((n,p,hx(s.center),hx(s.rotation.ravel()),hx(s.bounds()[0]),hx(s.bounds()[1]))
                   for n,p,s in all_s)
    gaps=[]
    for i,(lo,hi) in enumerate(bounds):
        for j in range(i+1,len(bounds)):
            lo2,hi2=bounds[j]
            v=float(np.max(np.maximum(lo2-hi,lo-hi2)))
            assert v>0.
            gaps.append((IDS[i],IDS[j],v.hex()))
    gapmap={(a,b):float.fromhex(d) for a,b,d in gaps}
    assert gapmap["A","P"]>GAP and gapmap["A","D"]>GAP
    a_direction=a_ray=a_tag=None
    b_band=b_tag=None
    if active[0]:
        tip=all_s[2][2]
        assert all_s[2][:2]==("A","tip")
        direction=tip.rotation@np.array([1.,0.,0.])
        assert abs(float(np.linalg.norm(direction))-1.)<1e-12
        a_direction=hx(direction)
        a_ray=ray(tip.center,direction,[s for s in all_s if s[0]!="A"])
        if a_ray.nearest in ((("P","station"),),(("D","station"),)) and a_ray.reading is not None:
            station=a_ray.nearest[0][0]
            if float.fromhex(a_ray.reading)<=NEAR and gapmap["A",station]>GAP:
                a_tag=station
    if active[1]:
        b=w.objects[3]
        origin=np.asarray(b.position,dtype=float)
        bb=[]
        for off in OFFSETS:
            point=origin.copy();point[1]+=off*Q
            bb.append(ray(point,np.array([-1.,0.,0.]),[s for s in all_s if s[0]!="B"]))
        b_band=tuple(bb)
        center=b_band[1]
        if (center.nearest==(("D","station"),) and center.reading is not None
                and 8*Q<float.fromhex(center.reading)<=12*Q
                and b.velocity==w.objects[2].velocity==ZERO and gapmap["D","B"]>0.):
            b_tag="D"
    assert wh(w)==before
    return Geom(surfaces,tuple(gaps),a_direction,a_ray,a_tag,b_band,b_tag)


class Ledger(NamedTuple):
    tick:int
    world_sha:str
    p:int
    a:int
    d:int
    b:int
    a_done:bool
    b_done:bool
    accepted:tuple  # (source_id,owner,action,actual commit tick)


SEQ=(("A","PICK_A"),("A","PLACE_A"),("B","COLLECT_B"))
ACCOUNTS=((1,0,0,0),(0,1,0,0),(0,0,1,0),(0,0,0,1))


def admit_ledger(l):
    assert type(l) is Ledger and 0<=l.tick<=HORIZON and len(l.world_sha)==64
    assert all(type(x) is int and x in (0,1) for x in (l.p,l.a,l.d,l.b))
    assert l.p+l.a+l.d+l.b==1 and len(l.accepted)<=3
    assert tuple((owner,a) for sid,owner,a,t in l.accepted)==SEQ[:len(l.accepted)]
    assert (l.p,l.a,l.d,l.b)==ACCOUNTS[len(l.accepted)]
    assert len({sid for sid,owner,a,t in l.accepted})==len(l.accepted)
    assert all(len(sid)==64 and 1<=t<=l.tick for sid,o,a,t in l.accepted)
    assert tuple(t for sid,o,a,t in l.accepted)==tuple(sorted({t for sid,o,a,t in l.accepted}))
    assert type(l.a_done) is type(l.b_done) is bool
    assert l.a_done==(len(l.accepted)>=2) and l.b_done==(len(l.accepted)==3)


class AOwn(NamedTuple):
    tick:int
    pv:tuple
    motor:tuple
    effective:str|None
    tip:tuple
    direction:tuple
    ray:str|None
    tag:str|None
    local:int|None
    held:int
    done:bool
    previous:str
    receipt:str


class BOwn(NamedTuple):
    tick:int
    pv:tuple
    west:tuple
    tag:str|None
    local:int|None
    held:int
    done:bool
    previous:str
    receipt:str


def packet_a(w,l,g,previous,receipt):
    assert l.world_sha==wh(w) and g.a_ray is not None and g.a_direction is not None
    tr=tracks(w)[0]
    tip=g.surfaces[2]
    assert tip[:2]==("A","tip")
    tag=g.a_tag
    stock=l.p if tag=="P" else (1-l.d if tag=="D" else None)
    return AOwn(l.tick,raw(w)[0],motor(w),None if tr is None else tr[3],(tip[2],tip[3]),
                g.a_direction,g.a_ray.reading,tag,stock,l.a,l.a_done,previous,receipt)


def packet_b(w,l,g,previous,receipt):
    assert l.world_sha==wh(w) and g.b_band is not None
    return BOwn(l.tick,raw(w)[3],tuple(r.reading for r in g.b_band),g.b_tag,
                l.d if g.b_tag=="D" else None,l.b,l.b_done,previous,receipt)


class Choice(NamedTuple):
    action:str
    target:str   # A target hex; B H/W command
    reason:str


def rest_a(p):
    return unhex(p.pv[3:])==ZERO and float.fromhex(p.motor[1])==0.


def select_a(p):
    assert type(p) is AOwn and not p.done and p.held in (0,1)
    u=(-.5 if p.held else .5).hex()
    station="D" if p.held else "P"
    a="PLACE_A" if p.held else "PICK_A"
    if p.tag==station and p.local==1:
        if rest_a(p):return Choice(a,u,"OWN_LOCAL_AND_ROOT_JOINT_REST")
        return Choice("TARGET",u,"OWN_GEOMETRIC_NEAR_MOVING_WITHHOLD")
    return Choice("TARGET",u,"OWN_HELD_DESTINATION_TASK" if p.held else "OWN_PICKUP_TASK")


def select_b(p):
    assert type(p) is BOwn and not p.done and p.held==0
    v=unhex(p.pv[3:])
    assert v in (ZERO,W)
    if p.tag=="D":
        assert v==ZERO
        if p.local==1:return Choice("COLLECT_B","H","FRESH_OWN_AVAILABLE")
        if p.local==0:return Choice("H","H","OWN_LOCAL_EMPTY_HOLD")
    d=p.west[1]
    if d is not None and float.fromhex(d)>12*Q and all(x is None or float.fromhex(x)>12*Q for x in p.west):
        return Choice("W","W","OWN_WEST_CENTER_AND_WIDTH_CLEAR")
    return Choice("H","H","OWN_BRAKE_OR_UNKNOWN")


def source(owner,choice,w,l,p,g,tr):
    fields=(owner,choice.action,p.tag,p.tick,wh(w),h(l),h(p),h(g),h(tr),choice.target)
    return (*fields,h(fields))


def eligible(owner,w,l,p,g,c):
    # Evaluator independently recomputes actual local source, rest and
    # accepted current track. Never supplies hidden peer state to an actor.
    if owner=="A":
        tag="P" if c.action=="PICK_A" else "D"
        expected=(.5 if tag=="P" else -.5).hex()
        valid=(c.action in ("PICK_A","PLACE_A") and c.target==expected
               and p==packet_a(w,l,g,p.previous,p.receipt) and p.tag==tag and p.local==1
               and rest_a(p) and not p.done and tracks(w)[0] is not None
               and tracks(w)[0][3]==c.target and p.effective==c.target
               and g.a_ray.nearest==((tag,"station"),) and g.a_tag==tag)
        state=(1,0,0,0) if c.action=="PICK_A" else (0,1,0,0)
    else:
        assert owner=="B"
        valid=(c.action=="COLLECT_B" and c.target=="H" and p==packet_b(w,l,g,p.previous,p.receipt)
               and not p.done and p.tag=="D" and p.local==1 and unhex(p.pv[3:])==ZERO
               and g.b_tag=="D" and g.b_band[1].nearest==(("D","station"),)
               and w.objects[2].velocity==ZERO)
        state=(0,0,1,0)
    return valid and (l.p,l.a,l.d,l.b)==state


def native_return(w,req,result,choices,active):
    a,b=val(req),val(result)
    a["objects"][0]["motors"][HINGE]=b["objects"][0]["motors"][HINGE]
    for x,y in zip(a["objects"],b["objects"],strict=True):
        x["position"],x["velocity"]=y["position"],y["velocity"]
    assert a==b and tracks(req)==tracks(result)
    assert raw(result)[:3]==raw(w)[:3]
    old=w.objects[0].motors[HINGE]
    u=float.fromhex(tracks(req)[0][3])
    torque=max(-4.,min(4.,u-old.angle-old.speed/32.))
    speed=old.speed+32.*torque
    angle=max(-1.,min(1.,old.angle+speed/32.))
    if angle==-1. and speed<0. or angle==1. and speed>0.:speed=0.
    m=result.objects[0].motors[HINGE]
    assert (m.angle,m.speed,m.target)==(angle,speed,old.target) and abs(angle)<1.
    if not active[0]:
        assert motor(result)==motor(w) and old.speed==0. and tracks(result)[0]==tracks(w)[0]
    cb=choices[1]
    velocity=W if cb is not None and cb.target=="W" else ZERO
    assert result.objects[3].velocity==velocity
    assert result.objects[3].position==tuple(x+v*DT for x,v in zip(w.objects[3].position,velocity,strict=True))
    return hx((torque,angle,speed,m.target))


class Trial:
    def __init__(self):
        self.w=make_world()
        self.physics=ReferencePhysics()
        admit(self.w)
        self.l=Ledger(0,wh(self.w),1,0,0,0,False,False,())
        admit_ledger(self.l)
        self.g=geometry(self.w,(True,True))
        self.p=(packet_a(self.w,self.l,self.g,"INIT","NONE"),packet_b(self.w,self.l,self.g,"INIT","NONE"))
        self.steps=0
        self.calls=[0,0];self.receipts=[0,0];self.rays=[1,3]
        self.events=[]
        self.a_anchor=None
        self.a_unchanged=[]
        self.history=[self.p]
        meta(["WORLD_TEMPLATE",val(self.w)])
        meta(["MOUNT",wh(self.w),raw(self.w),motor(self.w),tracks(self.w),h(tracks(self.w)),self.g,h(self.g),
              self.l,h(self.l),self.p,tuple(h(p) for p in self.p)])

    def step(self):
        w,l,g,pack=self.w,self.l,self.g,self.p
        t=l.tick
        assert t==self.steps<HORIZON and not l.b_done
        admit_ledger(l)
        active=(not l.a_done,not l.b_done)
        before=wh(w)
        assert before==l.world_sha
        if active[0]:
            assert pack[0].tick==t and pack[0]==packet_a(w,l,g,pack[0].previous,pack[0].receipt)
        else:
            assert self.a_anchor is not None and pack[0].done and h(pack[0])==self.a_anchor[1]
            assert (raw(w)[0],motor(w),tracks(w)[0])==self.a_anchor[2]
        assert active[1] and pack[1].tick==t and pack[1]==packet_b(w,l,g,pack[1].previous,pack[1].receipt)
        # Both actions consume their own immutable prior packet, before either
        # owner motion edit, shared native solve or new returned source.
        choices=(select_a(pack[0]) if active[0] else None,select_b(pack[1]))
        assert self.w is w and self.p is pack and wh(w)==before
        self.calls=[n+int(flag) for n,flag in zip(self.calls,active,strict=True)]
        req=w.model_copy(deep=True)
        if active[0]:
            req.objects[0].motion=[Keyframe(time=0.,velocity=ZERO,targets={HINGE:float.fromhex(choices[0].target)})]
            req.objects[0].motion_start=t*DT
        if active[1]:
            v=W if choices[1].target=="W" else ZERO
            req.objects[3].motion=[Keyframe(time=0.,velocity=v)]
            req.objects[3].motion_start=t*DT
        a,b=val(w),val(req)
        for idx,flag in zip((0,3),active,strict=True):
            if flag:
                a["objects"][idx]["motion"]=b["objects"][idx]["motion"]
                a["objects"][idx]["motion_start"]=b["objects"][idx]["motion_start"]
        assert a==b and raw(w)==raw(req) and motor(w)==motor(req)
        request=wh(req)
        tr=tracks(req)
        src=[None,None]
        for i,owner in enumerate(("A","B")):
            c=choices[i]
            if c is not None and c.action in ("PICK_A","PLACE_A","COLLECT_B"):
                src[i]=source(owner,c,w,l,pack[i],g,tr[i])
                if not eligible(owner,w,l,pack[i],g,c) or src[i][-1] in {s for s,o,a,t in l.accepted}:
                    stop("INVALID_ACTUAL_PRE_SOURCE",[t,owner,c,src[i]])
        # One conserved token cannot qualify two simultaneous transfers from
        # the same source cut. No same-cut handoff or post-placement peek.
        assert sum(s is not None for s in src)<=1
        pre=["P",t,before,request,h(l),tuple(h(p) for p in pack),h(g),active,choices,tracks(w),h(tr),
             tr,tuple(src),None if active[0] else self.a_anchor[:2]]
        assert size(pre)<=PRE
        reserve(PRE+RET)
        emit(pre,PRE)
        self.steps+=1
        result=self.physics.step(req,t*DT)
        after=wh(result)
        gg=None
        try:
            admit(result)
            assert result is not w and result is not req and wh(w)==before and wh(req)==request
            audit=native_return(w,req,result,choices,active)
            gg=geometry(result,active)
            shadow=Ledger(t+1,after,l.p,l.a,l.d,l.b,l.a_done,l.b_done,l.accepted)
            admit_ledger(shadow)
            shadow_p=(packet_a(result,shadow,gg,choices[0].action,"NO_TRANSFER_YET") if active[0] else None,
                      packet_b(result,shadow,gg,choices[1].action,"NO_TRANSFER_YET"))
            accounts=(l.p,l.a,l.d,l.b);adone,bdone=l.a_done,l.b_done
            accepted=l.accepted
            acks=[None,None]
            for i,owner in enumerate(("A","B")):
                s=src[i]
                if s is None:continue
                c=choices[i]
                assert s==source(owner,c,w,l,pack[i],g,tr[i]) and s[-1] not in {x for x,o,a,t in l.accepted}
                assert eligible(owner,w,l,pack[i],g,c)
                assert eligible(owner,result,shadow,shadow_p[i],gg,c)
                assert tracks(result)[i]==tr[i] and s[-3]==h(tr[i])
                if owner=="A":
                    assert raw(w)[0]==raw(result)[0] and motor(w)==motor(result)
                    assert pack[i].tip==shadow_p[i].tip and pack[i].ray==shadow_p[i].ray
                    assert g.a_ray.nearest==gg.a_ray.nearest
                else:
                    assert raw(w)[3]==raw(result)[3] and g.b_band[1].nearest==gg.b_band[1].nearest
                    assert pack[i].west==shadow_p[i].west
                index=len(accepted)
                assert SEQ[index]==(owner,c.action)
                accounts=ACCOUNTS[index+1]
                accepted+=((s[-1],owner,c.action,t+1),)
                if c.action=="PLACE_A":adone=True
                if c.action=="COLLECT_B":bdone=True
                ack={"PICK_A":"PICKED","PLACE_A":"PLACED","COLLECT_B":"COLLECTED"}[c.action]
                acks[i]=(s[-1],ack)
            committed=Ledger(t+1,after,*accounts,adone,bdone,accepted)
            admit_ledger(committed)
            fresh=(packet_a(result,committed,gg,choices[0].action,acks[0][1] if acks[0] else "NONE") if active[0] else None,
                   packet_b(result,committed,gg,choices[1].action,acks[1][1] if acks[1] else "NONE"))
            # After a prior actual completion, no new A source/receipt/callback.
            # Even geometry sensing for A is absent; only evaluator actual
            # physical pose/motor/track and immutable old own anchor checked.
            if not active[0]:
                assert gg.a_ray is gg.a_direction is gg.a_tag is None and fresh[0] is None
                assert shadow_p[0] is None and src[0] is None and acks[0] is None
                assert h(pack[0])==self.a_anchor[1] and (raw(result)[0],motor(result),tracks(result)[0])==self.a_anchor[2]
                assert committed.a_done
            # Actual same-cut placement must see B's old EMPTY H, then a
            # new committed available source, never a same-cut grant.
            handoff=None
            if acks[0] is not None and acks[0][1]=="PLACED":
                valid=(active==(True,True) and pack[1].tag=="D" and pack[1].local==0
                       and choices[1]==Choice("H","H","OWN_LOCAL_EMPTY_HOLD") and src[1] is acks[1] is None
                       and shadow_p[1].tag=="D" and shadow_p[1].local==0
                       and fresh[1].tag=="D" and fresh[1].local==1 and fresh[1].receipt=="NONE"
                       and fresh[0].done and fresh[0].receipt=="PLACED" and committed.d==1)
                handoff=(bool(valid),h(pack[1]),h(shadow_p[1]),h(fresh[1]))
            row=["R",t+1,request,after,raw(result),motor(result),tracks(result),h(tracks(result)),audit,
                 gg,h(gg),shadow,h(shadow),tuple(None if p is None else h(p) for p in shadow_p),
                 committed,h(committed),fresh,tuple(None if p is None else h(p) for p in fresh),tuple(acks),
                 handoff,None if active[0] else self.a_anchor[:2]]
            assert size(row)<=RET and size(pre)+size(row)<=PRE+RET
        except (AssertionError,ValueError,TypeError,IndexError,AttributeError,OverflowError) as exc:
            emit(["INVALID_ACTUAL",t+1,request,after,raw(result),motor(result),tracks(result),gg,str(exc)[:160]],FINAL)
            raise
        emit(row,RET)
        for i,ack in enumerate(acks):
            if ack is not None:
                self.events.append((t,t+1,("A","B")[i],choices[i].action,src[i][-1],ack[1],
                                    h(pack[i]),h(fresh[i]),handoff))
        if acks[0] is not None and acks[0][1]=="PLACED":
            assert self.a_anchor is None
            self.a_anchor=(t+1,h(fresh[0]),(raw(result)[0],motor(result),tracks(result)[0]),acks[0][0],h(gg))
        if not active[0]:
            self.a_unchanged.append((t+1,self.a_anchor[1],committed.d,committed.a_done))
        self.receipts=[n+int(flag) for n,flag in zip(self.receipts,active,strict=True)]
        self.rays=[self.rays[0]+int(active[0]),self.rays[1]+3*int(active[1])]
        self.w,self.g,self.l=result,gg,committed
        self.p=(fresh[0] if active[0] else pack[0],fresh[1])
        self.history.append(self.p)

    def end(self):
        kinds=tuple((e[2],e[3]) for e in self.events)
        handoff=self.events[1][8] if len(self.events)>=2 else None
        sequential=(len(self.events)==3 and kinds==SEQ and self.events[2][0]==self.events[1][1]
                    and handoff is not None and handoff[0] and handoff[3]==self.events[2][6]
                    and self.events[2][1]>self.events[1][1] and len({e[4] for e in self.events})==3)
        latch=(self.a_anchor is not None and self.p[0].done and self.l.a_done
               and h(self.p[0])==self.a_anchor[1] and self.p[0].tick==self.a_anchor[0]
               and self.calls[0]==self.receipts[0]==self.a_anchor[0]
               and self.a_unchanged and self.a_unchanged[-1][2:]==(0,True)
               and self.a_unchanged[-1][0]==self.steps and self.l.d==0
               and (raw(self.w)[0],motor(self.w),tracks(self.w)[0])==self.a_anchor[2])
        success=bool(sequential and latch and self.l.b_done and self.p[1].done
                     and self.calls[1]==self.receipts[1]==self.steps and (self.l.p,self.l.a,self.l.d,self.l.b)==(0,0,0,1))
        return dict(kind="summary",result="E84_FUNCTIONAL_HANDOFF_COMPLETE_PENDING_EXTERNAL_AUDIT",
                    actual_steps=self.steps,actual_actor_calls=self.calls,actual_receipts=self.receipts,
                    actual_sensor_rays=self.rays,actual_transfer_events=self.events,final_ledger=self.l,
                    final_world_sha=wh(self.w),final_private_sha=tuple(h(p) for p in self.p),
                    a_completion_anchor=self.a_anchor,completion_verified_after_drain=self.a_unchanged,
                    actual_old_empty_fresh_available_then_collect=bool(sequential),permanent_a_latch=bool(latch),
                    capability_candidate=success,right_censored=not(self.l.a_done and self.l.b_done),
                    no_general_cooperation_learning_grasp_or_formal_authority_claim=True)


def run():
    meta(["LAW","E84","actual f64.hex, native order A,P,D,B; dt1/32 q1/64; abstract binary Q1 accounts P,A,D,B",
          "tracks [start,time,velocity,target] A/B; actual motor angle/speed/base target separate",
          "geometry [surfaces(object,part,centre,rotation9,lo,hi),object_pair_AABB_gaps,A_direction,A_ray,A_geometric_tag,B_band,B_local_tag]",
          "ray [actual_raw_distances_f64 in geometry surface order excluding self,actual_bounded_nearest_(object,part),bounded_reading]; B offsets -8,0,8 west",
          "A packet [tick,pv,motor,effective,tip,direction,ray,tag,local,held,done,previous,receipt]; B packet [tick,pv,west_distances,tag,local,held,done,previous,receipt]",
          "ledger [tick,world_sha,P,A,D,B,A_done,B_done,accepted(source_id,owner,action,tick)] done only actual own immutable PLACE/COLLECT history",
          "source [owner,action,tag,prior_tick,world_sha,ledger_sha,own_sha,geometry_sha,requested_track_sha,target,source_id]; ID hashes preceding fields",
          "P [tick,world_sha,request_sha,ledger_sha,2own_sha,geometry_sha,active,choices,previous_tracks,request_tracks_sha,request_tracks,2sources,old_A_anchor_or_null]",
          "R [return_tick,request_sha,return_sha,raw_pv,motor,returned_tracks,tracks_sha,servo_audit,actual_geometry,geometry_sha,shadow_before_transfer,shadow_sha,2shadow_own_sha,committed,committed_sha,2fresh_own_or_null,2fresh_sha_or_null,2acks,handoff_gate_or_null,retained_A_anchor_or_null]",
          "no A actor/sensor/receipt after actual PLACE; A old own hash retained, target track persists. B source only actual fresh after atomic station stock commit."])
    trial=Trial()
    while trial.steps<HORIZON and not (trial.l.a_done and trial.l.b_done):
        trial.step()
    meta(trial.end())
