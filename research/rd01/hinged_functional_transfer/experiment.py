"""E81 research-only native articulated reach, rest-qualified abstract token transfer."""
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
IDS=("B","P","D")
HINGE="hinge"
STATION_ROLES={"P":"PICKUP","D":"DESTINATION"}
STATION_PV=((24*Q*math.cos(.5),24*Q*math.sin(.5),1.),(24*Q*math.cos(.5),-24*Q*math.sin(.5),1.))
LIMIT=20
EPS,RANGE,NEAR,MIN_GAP=1e-5,64*Q,6.5*Q,.5*Q
CAP,PRE,RET,FINAL,META=448976,2048,6144,8192,32768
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


def stop(why,data):
    emit(["INVALID",why,data],FINAL)
    raise RuntimeError(why)


def hx(seq):
    return tuple(float(v).hex() for v in seq)


def values(seq):
    return tuple(float.fromhex(v) for v in seq)


def val(w):
    return w.model_dump(mode="json")


def wh(w):
    return digest(val(w))


def raw(w):
    return tuple(hx((*o.position,*o.velocity)) for o in w.objects)


def motor(w):
    m=w.objects[0].motors[HINGE]
    return hx((m.angle,m.speed,m.target))


def track(w):
    """Actual base keyframe track and effective target kept separate from Motor.target."""
    o=w.objects[0]
    if not o.motion:
        assert o.motion_start==0
        return None
    k,=o.motion
    assert set(k.targets)=={HINGE}
    return (float(o.motion_start).hex(),float(k.time).hex(),hx(k.velocity),float(k.targets[HINGE]).hex())


def make_world():
    body=Definition(joints=[Joint(id=HINGE,axis=(0.,0.,1.),offset=ZERO,limits=(-1.,1.),
                                  inertia=1/1024,stiffness=1,damping=1/32,torque_limit=4)],
                    parts=[Part(id="core",primitive="box",half=(3*Q,)*3),
                           Part(id="shaft",joint=HINGE,primitive="box",offset=(8*Q,0.,0.),half=(8*Q,Q,Q)),
                           Part(id="tip",joint=HINGE,primitive="box",offset=(16*Q,0.,0.),half=(2*Q,)*3)])
    station=Definition(parts=[Part(id="station",primitive="box",half=(2*Q,)*3)])
    b=Object(id="B",kind="body",position=(0.,0.,1.),velocity=ZERO,mass=1,restitution=0,
             dynamic=True,motors={HINGE:Motor(angle=0.,speed=0.,target=0.)},drive_acceleration=64,
             agent=AgentState(mode="idle"))
    fixed=[Object(id=name,kind="station",position=where,velocity=ZERO,mass=1,restitution=0,
                  dynamic=False,drive_acceleration=64)
           for name,where in zip(IDS[1:],STATION_PV,strict=True)]
    return World(definitions={"body":body,"station":station},objects=[b,*fixed],dt=DT,
                 environment=Environment(gravity=ZERO,ground_enabled=False))


def admit(w):
    assert w.version==2 and w.dt==DT and w.environment.gravity==ZERO and not w.environment.ground_enabled
    assert tuple(w.definitions)==("body","station") and tuple(o.id for o in w.objects)==IDS
    body,station=(w.definitions[n] for n in ("body","station"))
    j,=body.joints
    assert (j.id,j.parent,j.offset,j.axis,j.limits,j.inertia,j.stiffness,j.damping,j.torque_limit)==(
        HINGE,None,ZERO,(0.,0.,1.),(-1.,1.),1/1024,1.,1/32,4.)
    assert not body.emotion_motors and not station.joints and not station.emotion_motors
    assert tuple((p.id,p.joint,p.offset,p.half) for p in body.parts)==(
        ("core",None,ZERO,(3*Q,)*3),("shaft",HINGE,(8*Q,0.,0.),(8*Q,Q,Q)),
        ("tip",HINGE,(16*Q,0.,0.),(2*Q,)*3))
    s,=station.parts
    assert (s.id,s.joint,s.offset,s.half)==("station",None,ZERO,(2*Q,)*3)
    for p in (*body.parts,s):
        assert p.primitive=="box" and p.visible and p.collision and p.mass==1.
        assert p.rotation==ZERO and p.mesh is p.sdf is None
    for i,o in enumerate(w.objects):
        assert o.kind==("body" if i==0 else "station") and o.dynamic==(i==0)
        assert o.position==((0.,0.,1.) if i==0 else STATION_PV[i-1]) and o.velocity==ZERO
        assert o.mass==1 and o.restitution==0 and o.drive_acceleration==64
        assert o.rotation==o.angular_velocity==ZERO and o.scale==(1.,)*3
        assert not o.motion_loop and not o.part_materials and not o.morph_weights
        assert all(math.isfinite(float(x)) for x in (*o.position,*o.velocity))
        if i==0:
            assert set(o.motors)=={HINGE}
            m=o.motors[HINGE]
            assert -1.<m.angle<1. and math.isfinite(m.speed) and m.target==0.
            assert o.agent is not None and o.agent.mode=="idle" and not o.agent.memory
            assert o.agent.decisions==0 and o.agent.distance==0
            if o.motion:
                k,=o.motion
                assert k.time==0 and k.velocity==ZERO and set(k.targets)=={HINGE}
                assert k.targets[HINGE] in (-.5,.5) and o.motion_start/DT in range(LIMIT)
            else:
                assert o.motion_start==0
        else:
            assert o.agent is None and not o.motors and not o.motion and o.motion_start==0


class GeometryReceipt(NamedTuple):
    parts:tuple     # all actual rig centres, rotations, bounds
    stations:tuple  # actual station centres and bounds
    x_gaps:tuple    # each station's conservative AABB x-front minus entire rig AABB x-max
    tip:tuple       # actual centre xyz and rotation row-major 9
    direction:tuple # actual transformed local +x
    ray:str|None    # actual nearest bounded f64 or explicit no return
    nearest:tuple   # evaluator-only station IDs of actual nearest, ties retained
    raw_distances:tuple
    tag:str|None    # geometric local role only, independent of moving/rest


def geometry(w):
    """Read actual native geometry and ray; *no* speed or stock in local tag gate."""
    before=wh(w)
    geo=ReferenceGeometry()
    all_surfaces=[]
    for o in w.objects:
        surfaces=geo.surfaces(o,w.definitions[o.kind])
        for s in surfaces:
            assert s.primitive=="box" and s.visible and s.collision
            assert np.isfinite(s.center).all() and np.isfinite(s.rotation).all() and np.isfinite(s.half).all()
            assert np.all(s.half>0)
        all_surfaces.append(surfaces)
    core,shaft,tip=all_surfaces[0]
    ps=[ss[0] for ss in all_surfaces[1:]]
    asserted=np.eye(3)
    assert np.array_equal(core.rotation,asserted)
    assert all(np.array_equal(s.rotation,asserted) for s in ps)
    rig_max=max(float(s.bounds()[1][0]) for s in (core,shaft,tip))
    gaps=tuple(float(s.bounds()[0][0])-rig_max for s in ps)
    assert min(gaps)>MIN_GAP
    parts=tuple((n,hx(s.center),hx(s.rotation.ravel()),hx(s.bounds()[0]),hx(s.bounds()[1]))
                for n,s in zip(("core","shaft","tip"),(core,shaft,tip),strict=True))
    stations=tuple((n,hx(s.center),hx(s.bounds()[0]),hx(s.bounds()[1])) for n,s in zip(IDS[1:],ps,strict=True))
    origin=tip.center
    forward=tip.rotation@np.array([1.,0.,0.])
    assert abs(float(np.linalg.norm(forward))-1.)<1e-12
    assert np.isfinite(forward).all()
    ds=[]
    for name,s in zip(IDS[1:],ps,strict=True):
        assert not (np.abs((origin-s.center)@s.rotation)<=s.half+EPS).all()
        t,_,_=ReferenceRenderer.hit(s,origin,np.array([forward],dtype=float))
        d=float(t[0])
        assert not math.isnan(d) and d>EPS
        ds.append((name,d))
    nearest=min(d for _,d in ds)
    ids=tuple(n for n,d in ds if d==nearest) if nearest<=RANGE else ()
    tag=(STATION_ROLES[ids[0]] if len(ids)==1 and nearest<=NEAR
         and gaps[IDS[1:].index(ids[0])]>MIN_GAP else None)
    assert wh(w)==before
    return GeometryReceipt(parts,stations,hx(gaps),(hx(tip.center),hx(tip.rotation.ravel())),hx(forward),
                           nearest.hex() if ids else None,ids,tuple((n,d.hex()) for n,d in ds),tag)


class Ledger(NamedTuple):
    tick:int
    world_sha:str
    source:int
    held:int
    sink:int
    accepted:tuple  # (unique source_id, action, actual commit tick)


def admit_ledger(l):
    assert type(l) is Ledger and 0<=l.tick<=LIMIT and len(l.world_sha)==64
    assert all(type(x) is int and x in (0,1) for x in (l.source,l.held,l.sink))
    assert l.source+l.held+l.sink==1
    assert len({sid for sid,a,t in l.accepted})==len(l.accepted)
    assert all(len(sid)==64 and 1<=t<=l.tick for sid,a,t in l.accepted)
    expected=() if l.source else ("PICK",) if l.held else ("PICK","PLACE")
    assert tuple(a for sid,a,t in l.accepted)==expected
    assert tuple(t for sid,a,t in l.accepted)==tuple(sorted({t for sid,a,t in l.accepted}))


class Own(NamedTuple):
    tick:int
    pv:tuple       # root only
    motor:tuple    # angle, speed, base target actual proprioception
    effective:str|None
    tip:tuple      # actual own functional tip centre and orientation
    direction:tuple
    ray:str|None
    tag:str|None
    local:int|None  # local pickup stock or local empty-sink availability ONLY when tagged
    held:int
    done:bool
    previous:str
    receipt:str


def packet(w,l,g,previous,receipt):
    assert l.world_sha==wh(w)
    tr=track(w)
    tag=g.tag
    local=l.source if tag=="PICKUP" else (1-l.sink if tag=="DESTINATION" else None)
    return Own(l.tick,raw(w)[0],motor(w),None if tr is None else tr[3],g.tip,g.direction,g.ray,tag,local,
               l.held,bool(l.sink),previous,receipt)


def own_rest(p):
    return values(p.pv[3:])==ZERO and float.fromhex(p.motor[1])==0.


class Choice(NamedTuple):
    action:str
    target:str
    reason:str


def select(p):
    """Only own actual body, current geometric proximity/local availability and receipts."""
    assert type(p) is Own and not p.done and p.held in (0,1)
    target=-.5 if p.held else .5
    tag="DESTINATION" if p.held else "PICKUP"
    action="PLACE" if p.held else "PICK"
    if p.tag==tag and p.local==1:
        if own_rest(p):
            return Choice(action,target.hex(),"CURRENT_LOCAL_AND_OWN_ROOT_JOINT_REST")
        return Choice("TARGET",target.hex(),"GEOMETRIC_NEAR_BUT_OWN_MOVING_WITHHOLD")
    return Choice("TARGET",target.hex(),"OWN_HELD_RECEIPT_DESTINATION" if p.held else "OWN_PICKUP_TASK")


def source(w,l,p,choice,g,tr):
    """Bind actual prior cut, local geometric evidence and exact selected effective target."""
    fields=("B",choice.action,choice.target,p.tag,p.tick,wh(w),h(l),h(p),h(g),h(tr))
    return (*fields,h(fields))


def custody_eligible(w,l,p,g,choice):
    # Recomputed authority, not just an actor assertion. Expected target is
    # the actual current accepted effective track, not the persisted base Motor.target.
    t=track(w)
    if t is None or t[3]!=choice.target:
        return False
    expected_tag="PICKUP" if choice.action=="PICK" else "DESTINATION"
    expected_target=(.5 if choice.action=="PICK" else -.5).hex()
    expected_id=IDS[1] if choice.action=="PICK" else IDS[2]
    if not (choice.action in ("PICK","PLACE") and choice.target==expected_target
            and g.tag==p.tag==expected_tag and g.nearest==(expected_id,) and g.ray is not None
            and float.fromhex(g.ray)<=NEAR and min(values(g.x_gaps))>MIN_GAP
            and p.local==1 and not p.done and p.held==l.held and l.world_sha==wh(w)
            and own_rest(p) and w.objects[0].velocity==ZERO and w.objects[0].motors[HINGE].speed==0.
            and p.pv==raw(w)[0] and p.motor==motor(w) and p.effective==t[3]
            and p.ray==g.ray and p.tip==g.tip and p.direction==g.direction):
        return False
    return ((l.source,l.held,l.sink)==(1,0,0) if choice.action=="PICK" else
            (l.source,l.held,l.sink)==(0,1,0))


def native_return(w,req,result,choice):
    # Independent analytic audit of the declared virtual native servo only.
    # No actor input, hypothetical samples, direct angle/speed edits or fit.
    old=w.objects[0].motors[HINGE]
    u=float.fromhex(choice.target)
    drive=max(-4.,min(4.,u-old.angle-old.speed/32.))
    v=old.speed+32.*drive
    theta=max(-1.,min(1.,old.angle+v/32.))
    if theta==-1. and v<0. or theta==1. and v>0.:v=0.
    actual=result.objects[0].motors[HINGE]
    assert (actual.angle,actual.speed,actual.target)==(theta,v,old.target)
    assert abs(theta)<1. and raw(w)==raw(req)==raw(result)
    a,b=val(req),val(result)
    a["objects"][0]["motors"][HINGE]=b["objects"][0]["motors"][HINGE]
    assert a==b and track(req)==track(result) and track(result)[3]==choice.target
    return hx((drive,theta,v,actual.target))


class Trial:
    def __init__(self):
        self.w=make_world()
        self.physics=ReferencePhysics()
        admit(self.w)
        self.l=Ledger(0,wh(self.w),1,0,0,())
        admit_ledger(self.l)
        self.g=geometry(self.w)
        self.p=packet(self.w,self.l,self.g,"INIT","NONE")
        self.steps=0
        self.history=[(self.p,self.g)]
        self.choices=[]
        self.acks=[]
        meta(["WORLD_TEMPLATE",val(self.w)])
        meta(["MOUNT",wh(self.w),raw(self.w),motor(self.w),track(self.w),h(track(self.w)),
              self.g,self.l,h(self.l),self.p,h(self.p)])

    def step(self):
        w,l,p,g=self.w,self.l,self.p,self.g
        t=l.tick
        assert t==self.steps==p.tick<LIMIT and not p.done
        admit_ledger(l)
        before=wh(w)
        assert l.world_sha==before and p==packet(w,l,g,p.previous,p.receipt)
        choice=select(p)
        target=float.fromhex(choice.target)
        assert target in (-.5,.5)
        req=w.model_copy(deep=True)
        req.objects[0].motion=[Keyframe(time=0,velocity=ZERO,targets={HINGE:target})]
        req.objects[0].motion_start=t*DT
        a,b=val(w),val(req)
        a["objects"][0]["motion"]=b["objects"][0]["motion"]
        a["objects"][0]["motion_start"]=b["objects"][0]["motion_start"]
        assert a==b and raw(w)==raw(req) and motor(w)==motor(req)
        request=wh(req)
        requested_track=track(req)
        src=None
        if choice.action!="TARGET":
            src=source(w,l,p,choice,g,requested_track)
            if not custody_eligible(w,l,p,g,choice) or src[-1] in {sid for sid,a,t in l.accepted}:
                stop("INVALID_ACTUAL_PRE_SOURCE",[t,choice,src,h(l),h(p)])
        # Complete actual current packet/geometry bound by hashes and previous
        # MOUNT/R; selected effective request track recorded and sealed here.
        pre=["P",t,before,request,h(l),h(p),h(g),motor(w),track(w),h(track(w)),
             requested_track,h(requested_track),choice,src]
        assert size(pre)<=PRE
        reserve(PRE+RET)
        emit(pre,PRE)
        self.steps+=1
        result=self.physics.step(req,t*DT)
        after=wh(result)
        ret_geom=None
        try:
            admit(result)
            assert result is not req and result is not w and wh(w)==before and wh(req)==request
            expected=native_return(w,req,result,choice)
            ret_geom=geometry(result)
            # The shadow post-native ledger still contains the old tokens.
            # No committed transfer until BOTH actual pre and actual return
            # geometry, actual stationary effective track, and unique source pass.
            shadow=Ledger(t+1,after,l.source,l.held,l.sink,l.accepted)
            admit_ledger(shadow)
            post_packet=packet(result,shadow,ret_geom,choice.action,"NO_TRANSFER_YET")
            tokens=(l.source,l.held,l.sink)
            accepted=l.accepted
            receipt="NONE"
            if src is not None:
                assert src==source(w,l,p,choice,g,requested_track)
                assert src[-1] not in {sid for sid,a,t in l.accepted}
                assert custody_eligible(w,l,p,g,choice) and custody_eligible(result,shadow,post_packet,ret_geom,choice)
                assert track(result)==requested_track and src[-2]==h(track(result))
                assert raw(w)==raw(result) and motor(w)==motor(result)
                assert g.tip==ret_geom.tip and g.ray==ret_geom.ray and g.tag==ret_geom.tag
                assert g.nearest==ret_geom.nearest
                tokens=(0,1,0) if choice.action=="PICK" else (0,0,1)
                receipt="PICKED" if choice.action=="PICK" else "PLACED"
                accepted+=((src[-1],choice.action,t+1),)
            committed=Ledger(t+1,after,*tokens,accepted)
            admit_ledger(committed)
            fresh=packet(result,committed,ret_geom,choice.action,receipt)
            row=["R",t+1,request,after,raw(result),motor(result),track(result),h(track(result)),expected,
                 ret_geom,h(ret_geom),shadow,h(shadow),h(post_packet),committed,h(committed),fresh,h(fresh),
                 None if src is None else (src[-1],receipt)]
            assert size(row)<=RET and size(pre)+size(row)<=PRE+RET
        except (AssertionError,ValueError,IndexError,TypeError,AttributeError,OverflowError) as exc:
            emit(["INVALID_ACTUAL",t+1,request,after,raw(result),motor(result),track(result),
                  ret_geom,h(l),str(exc)[:160]],FINAL)
            raise
        emit(row,RET)
        self.w,self.l,self.p,self.g=result,committed,fresh,ret_geom
        self.history.append((fresh,ret_geom))
        self.choices.append(choice)
        if receipt!="NONE":self.acks.append((t+1,receipt,src[-1]))

    def same_near_pair(self,i,j,tag):
        if len(self.history)<=j:return False
        a,ga=self.history[i]
        b,gb=self.history[j]
        # Exact same actual projected geometric fact despite distinct joint speed.
        return (ga==gb and ga.tag==gb.tag==tag and a.tag==b.tag==tag and a.local==b.local==1
                and a.tip==b.tip and a.ray==b.ray and a.direction==b.direction
                and a.pv==b.pv and a.motor[0]==b.motor[0] and a.motor[2]==b.motor[2]
                and float.fromhex(a.motor[1])!=0. and float.fromhex(b.motor[1])==0.
                and not own_rest(a) and own_rest(b))

    def end(self):
        plus=self.same_near_pair(1,2,"PICKUP")
        minus=self.same_near_pair(4,5,"DESTINATION")
        acts=tuple(c.action for c in self.choices)
        targets=tuple(c.target for c in self.choices)
        outcomes=tuple((t,a) for t,a,sid in self.acks)
        voluntary=(len(self.choices)>=6 and all(self.choices[i].reason=="GEOMETRIC_NEAR_BUT_OWN_MOVING_WITHHOLD"
                                               and self.choices[i].action=="TARGET" for i in (1,4)))
        authentic=(self.steps==6 and acts==("TARGET","TARGET","PICK","TARGET","TARGET","PLACE")
                   and targets==(.5.hex(),)*3+((-.5).hex(),)*3 and outcomes==((3,"PICKED"),(6,"PLACED"))
                   and self.history[3][0].receipt=="PICKED" and self.history[3][0].held==1
                   and self.history[3][0].done is False
                   and self.p.done and self.p.receipt=="PLACED" and (self.l.source,self.l.held,self.l.sink)==(0,0,1))
        return dict(kind="summary",result="E81_HINGED_TRANSFER_COMPLETE_PENDING_EXTERNAL_AUDIT",
                    actual_steps=self.steps,actual_tip_rays=self.steps+1,actual_station_intersections=2*(self.steps+1),
                    actual_actions=acts,actual_effective_targets=targets,actual_transfer_receipts=self.acks,
                    positive_same_geometry_moving_rest=plus,negative_same_geometry_moving_rest=minus,
                    actual_voluntary_withheld_while_moving=voluntary,authentic_receipt_driven_transfer=authentic,
                    candidate_capability=bool(plus and minus and voluntary and authentic),
                    final_ledger=self.l,final_own_sha=h(self.p),right_censored=not self.p.done,
                    unknown_or_missing_contrast=not(plus and minus and voluntary and authentic),
                    no_grasp_force_transported_mass_learning_or_formal_authority_claim=True)


def run():
    meta(["LAW","E81","raw f64.hex all positions/velocities and motor angle/speed/base target; exact native p/v order B,P,D",
          "actual accepted track [motion_start,time,velocity,target], track SHA canonical JSON; base target separate",
          "geometry [rig_part(name,centre,rotation9,lower,upper),station(name,centre,lower,upper),x_gaps,tip(centre,rotation9),direction,ray,nearest_ids,unbounded_actual_distances,geometric_tag]",
          "geometric tag requires nearest unique actual station, distance<=6.5q, actual AABB x margin>0.5q, independent of joint speed and root rest",
          "own [tick,root_pv,motor,effective,tip,direction,ray,tag,local,held,done,previous,receipt]; stock/sink availability only local actual tag",
          "ledger [tick,world_sha,source,held,sink,accepted(source_id,action,tick)]; Q1 abstract, no mass/force change",
          "source [owner,action,target,geometric_tag,source_tick,world_sha,ledger_sha,own_sha,geometry_sha,accepted_request_track_sha,source_id]",
          "P [tick,world_sha,request_sha,ledger_sha,own_sha,geometry_sha,motor,prior_track,prior_track_sha,request_track,request_track_sha,choice,source_or_null]",
          "R [tick,request_sha,returned_sha,raw_pv,motor,actual_track,track_sha,audit(drive,angle,speed,base_target),actual_geometry,geometry_sha,post_native_before_transfer_ledger,shadow_sha,pre_transfer_own_sha,committed_ledger,ledger_sha,final_own,own_sha,receipt(source_id,actual_status)_or_null]",
          "every transfer validates actual pre/post local, root/joint rest and exact accepted track and unused source; actual PICK receipt switches task, actual PLACE receipt stops",
          "known virtual analytic servo only, no direct Motor changes, no self-contact/real grasp, no unchosen hypothetical action"])
    trial=Trial()
    while not trial.p.done and trial.steps<LIMIT:
        trial.step()
    meta(trial.end())
