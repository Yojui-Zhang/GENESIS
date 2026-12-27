"""E82 actual virtual joint-generated contact, passive displacement and private release."""
from hashlib import sha256
import json
import math
from typing import NamedTuple

import numpy as np
from genesis_lite.world.articulated import ArticulatedPhysics
from genesis_lite.world.contracts import Definition, Environment, Joint, Keyframe, Motor, Object, Part, World
from genesis_lite.world.geometry import ReferenceGeometry
from genesis_lite.world.render import ReferenceRenderer
from genesis_lite.world.timeline import digest

Q,DT=1/64,1/32
ZERO=(0.,)*3
IDS=("B","C")
HINGE="hinge"
PARTS=("core","shaft","tip")
RANGE,EPS,SHIFT=64*Q,1e-5,1e-9
HORIZON=6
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
    b=canon(v)
    n=len(b)+1
    assert n<=limit and used+n<=CAP
    used+=n
    print(b.decode("ascii"),flush=True)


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


def stop(why,details):
    emit(["INVALID",why,details],FINAL)
    raise RuntimeError(why)


def hx(xs):
    return tuple(float(x).hex() for x in xs)


def unhex(xs):
    return tuple(float.fromhex(x) for x in xs)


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
    o=w.objects[0]
    if not o.motion:
        assert o.motion_start==0.
        return None
    k,=o.motion
    assert k.velocity is None and set(k.targets)=={HINGE}
    return (float(o.motion_start).hex(),float(k.time).hex(),None,float(k.targets[HINGE]).hex())


def make_world():
    body=Definition(joints=[Joint(id=HINGE,offset=ZERO,axis=(0.,0.,1.),limits=(-1.,1.),
                                  inertia=1/32,stiffness=16.,damping=1.,torque_limit=4.)],
                    parts=[Part(id="core",primitive="box",half=(3*Q,)*3,mass=8.),
                           Part(id="shaft",joint=HINGE,primitive="box",offset=(8*Q,0.,0.),half=(8*Q,Q,Q),mass=1.),
                           Part(id="tip",joint=HINGE,primitive="box",offset=(16*Q,0.,0.),half=(2*Q,)*3,mass=1.)])
    target=Definition(parts=[Part(id="material",primitive="box",half=(2*Q,)*3,mass=1.)])
    b=Object(id="B",kind="body",position=(0.,0.,1.),velocity=ZERO,mass=1.,friction=0.,restitution=0.,
             dynamic=True,motors={HINGE:Motor(angle=0.,speed=0.,target=0.)},agent=None)
    c=Object(id="C",kind="material",position=(16*Q,4.75*Q,1.),velocity=ZERO,mass=1.,friction=0.,
             restitution=0.,dynamic=True,agent=None)
    return World(definitions={"body":body,"material":target},objects=[b,c],dt=DT,
                 environment=Environment(gravity=ZERO,ground_enabled=False))


def admit(w):
    assert w.version==2 and w.dt==DT and w.environment.gravity==ZERO and not w.environment.ground_enabled
    assert tuple(w.definitions)==("body","material") and tuple(o.id for o in w.objects)==IDS
    b,c=(w.definitions[k] for k in ("body","material"))
    j,=b.joints
    assert (j.id,j.parent,j.offset,j.axis,j.limits,j.inertia,j.stiffness,j.damping,j.torque_limit)==(
        HINGE,None,ZERO,(0.,0.,1.),(-1.,1.),1/32,16.,1.,4.)
    assert not b.emotion_motors and not c.joints and not c.emotion_motors
    assert tuple((p.id,p.joint,p.offset,p.half,p.mass) for p in b.parts)==(
        ("core",None,ZERO,(3*Q,)*3,8.),("shaft",HINGE,(8*Q,0.,0.),(8*Q,Q,Q),1.),
        ("tip",HINGE,(16*Q,0.,0.),(2*Q,)*3,1.))
    material,=c.parts
    assert (material.id,material.joint,material.offset,material.half,material.mass)==("material",None,ZERO,(2*Q,)*3,1.)
    for p in (*b.parts,material):
        assert p.primitive=="box" and p.visible and p.collision and p.rotation==ZERO and p.mesh is p.sdf is None
    for i,o in enumerate(w.objects):
        assert o.kind==("body" if i==0 else "material") and o.dynamic and o.agent is None
        assert o.mass==1. and o.friction==0. and o.restitution==0.
        assert o.rotation==o.angular_velocity==ZERO and o.scale==(1.,)*3
        assert o.position[2]==1. and o.velocity[2]==0.
        assert not o.motion_loop and not o.part_materials and not o.morph_weights
        assert all(math.isfinite(float(x)) for x in (*o.position,*o.velocity))
        if i==0:
            assert set(o.motors)=={HINGE}
            m=o.motors[HINGE]
            assert -1.<=m.angle<=1. and math.isfinite(m.speed) and m.target==0.
            if o.motion:
                k,=o.motion
                assert k.time==0. and k.velocity is None and set(k.targets)=={HINGE}
                assert k.targets[HINGE] in (-.5,0.,.5) and o.motion_start/DT in range(HORIZON)
            else:
                assert o.motion_start==0.
        else:
            assert not o.motion and o.motion_start==0. and not o.motors


class GeometryReceipt(NamedTuple):
    surfaces:tuple  # actual named core/shaft/tip/material centres, rotation9, half, AABB lo/hi
    pairs:tuple     # each actual rig part vs C signed XYZ overlap and max signed gap
    tip:tuple       # actually transformed own tip centre, row-major rotation
    direction:tuple # actual root-frame +Y
    ray:str|None    # actual bounded exterior source distance, not a hypothetical distance
    tag:str|None    # localized identity only on actual true C hit
    raw_distance:str
    origin_exterior:bool


def geometry(w):
    before=wh(w)
    g=ReferenceGeometry()
    bs=g.surfaces(w.objects[0],w.definitions["body"])
    cs=g.surfaces(w.objects[1],w.definitions["material"])
    core,shaft,tip=bs
    c,=cs
    assert np.array_equal(core.rotation,np.eye(3)) and np.array_equal(c.rotation,np.eye(3))
    ss=[]
    for name,s in zip((*PARTS,"material"),(*bs,c),strict=True):
        assert s.primitive=="box" and s.visible and s.collision
        assert np.isfinite(s.center).all() and np.isfinite(s.rotation).all()
        assert np.isfinite(s.half).all() and np.all(s.half>0)
        lo,hi=s.bounds()
        ss.append((name,hx(s.center),hx(s.rotation.ravel()),hx(s.half),hx(lo),hx(hi)))
    pairs=[]
    cl,ch=c.bounds()
    for name,s in zip(PARTS,bs,strict=True):
        lo,hi=s.bounds()
        overlap=np.minimum(hi,ch)-np.maximum(lo,cl)
        gap=float(np.max(-overlap))
        pairs.append((name,hx(overlap),gap.hex()))
    origin=tip.center
    direction=core.rotation@np.array([0.,1.,0.])
    assert np.array_equal(direction,np.array([0.,1.,0.]))
    exterior=not (np.abs((origin-c.center)@c.rotation)<=c.half+EPS).all()
    # Record real raw renderer return even if origin admission fails; such a
    # reading cannot license a private geometric source or be called clearance.
    t,_,_=ReferenceRenderer.hit(c,origin,np.array([direction],dtype=float))
    d=float(t[0])
    assert not math.isnan(d) and d>EPS
    qualified=exterior and d<=RANGE
    assert wh(w)==before
    return GeometryReceipt(tuple(ss),tuple(pairs),(hx(tip.center),hx(tip.rotation.ravel())),hx(direction),
                           d.hex() if qualified else None,"C" if qualified else None,d.hex(),bool(exterior))


def overlapping(g):
    return tuple(name for name,delta,gap in g.pairs if all(x>0. for x in unhex(delta)))


def separated(g):
    return all(float.fromhex(gap)>0. for name,delta,gap in g.pairs)


def contact_rows(contacts):
    # Read only actual fresh ArticulatedPhysics.contacts emitted by this call.
    return tuple((c.a,c.b,hx(c.normal),float(c.normal_impulse).hex(),float(c.friction_impulse).hex())
                 for c in contacts)


class Touch(NamedTuple):
    status:str
    signed:tuple|None # actual own signed world-axis impulse only, no evaluator part or peer ID


def touch(rows):
    if not rows:return Touch("NO_POSITIVE_IMPULSE",None)
    if len(rows)!=1:return Touch("UNKNOWN_CONTACT",None)
    a,b,normal,imp,friction=rows[0]
    n=unhex(normal);j=float.fromhex(imp);f=float.fromhex(friction)
    if (a,b)==("B","C") and n==(0.,-1.,0.) and math.isfinite(j) and j>0. and f==0.:
        return Touch("OWN_SIGNED_IMPULSE",hx(tuple(x*j for x in n)))
    return Touch("UNKNOWN_CONTACT",None)


def contact_source(g,rows):
    """Evaluator-only independent source qualification; Contact contains no part ID."""
    overlaps=overlapping(g)
    if not rows:return (overlaps,False,"NO_POSITIVE_RETURN")
    qualified=(overlaps==("tip",) and touch(rows).status=="OWN_SIGNED_IMPULSE")
    if qualified:
        # Verify actual minimal-overlap normal, not inferred from actor pose.
        name,delta,_=next(row for row in g.pairs if row[0]=="tip")
        depths=unhex(delta)
        assert name=="tip"
        axis=min(range(3),key=lambda i:depths[i])
        tip_y=float.fromhex(g.tip[0][1])
        c_y=float.fromhex(g.surfaces[-1][1][1])
        qualified=axis==1 and tip_y<c_y
    return (overlaps,bool(qualified),"TIP_ONLY_PRE_OVERLAP" if qualified else "UNQUALIFIED_ACTUAL_CONTACT")


class Own(NamedTuple):
    tick:int
    pv:tuple
    motor:tuple
    effective:str|None
    tip:tuple
    direction:tuple
    ray:str|None
    tag:str|None
    tactile:Touch
    previous_target:str|None


def packet(w,t,g,tactile):
    tr=track(w)
    u=None if tr is None else tr[3]
    return Own(t,raw(w)[0],motor(w),u,g.tip,g.direction,g.ray,g.tag,tactile,u)


def face(p):
    if p.tag=="C" and p.ray is not None:
        return float.fromhex(p.tip[0][1])+float.fromhex(p.ray)
    return None


def tip_half_y(p):
    # Actual own tip rotation second row, known local half=(2q,2q,2q).
    r=unhex(p.tip[1])
    return sum(abs(x)*2*Q for x in r[3:6])


class State(NamedTuple):
    phase:str     # PUSH / RETRACT / CONSERVATIVE / UNKNOWN / NEUTRAL
    face0:str|None
    source_tick:int|None
    retract_from:int|None


class Choice(NamedTuple):
    target:str|None # None means no further native action (completion/unknown)
    reason:str
    face:str|None
    displacement:str|None
    clearance:str|None


def initial(p,arm):
    assert p.tick==0 and p.tactile.status=="MOUNT_NO_INTERVAL"
    f=face(p)
    if arm=="N":return State("NEUTRAL",None,None,None)
    return State("PUSH",f.hex(),0,None) if f is not None else State("UNKNOWN",None,None,None)


def select(p,m):
    """Actor receives only actual own packet and its initial private face source."""
    assert type(p) is Own and type(m) is State
    f=face(p)
    df=None if f is None or m.face0 is None else f-float.fromhex(m.face0)
    clearance=None if p.ray is None else float.fromhex(p.ray)-tip_half_y(p)
    desc=(None if f is None else f.hex(),None if df is None else df.hex(),
          None if clearance is None else clearance.hex())
    positive=df is not None and df>SHIFT
    if m.phase=="NEUTRAL":
        return Choice(0.0.hex(),"NEUTRAL_TARGET",*desc),m
    if m.phase=="UNKNOWN":
        return Choice(None,"UNKNOWN_INITIAL_FACE_SOURCE",*desc),m
    if m.phase=="CONSERVATIVE":
        return Choice(0.0.hex(),"CONSERVATIVE_HOLD_NO_SUCCESS",*desc),m
    if p.tactile.status=="UNKNOWN_CONTACT":
        return Choice(0.0.hex(),"AMBIGUOUS_ACTUAL_TOUCH_CONSERVATIVE",*desc),m._replace(phase="CONSERVATIVE")
    if m.phase=="PUSH":
        if p.tactile.status=="OWN_SIGNED_IMPULSE":
            signed=unhex(p.tactile.signed)
            if signed[1]<0. and signed[0]==signed[2]==0. and positive:
                return (Choice((-.5).hex(),"ACTUAL_OWN_CONTACT_AND_FACE_SHIFT_RETRACT",*desc),
                        m._replace(phase="RETRACT",retract_from=p.tick))
            return (Choice(0.0.hex(),"ACTUAL_CONTACT_WITHOUT_QUALIFIED_FACE_SHIFT",*desc),
                    m._replace(phase="CONSERVATIVE"))
        return Choice(.5.hex(),"PUSH_AWAIT_ACTUAL_CONTACT_AND_SHIFT",*desc),m
    assert m.phase=="RETRACT"
    if (positive and p.tactile.status=="NO_POSITIVE_IMPULSE" and float.fromhex(p.motor[1])<0.
            and clearance is not None and clearance>SHIFT):
        return Choice(None,"ACTUAL_OWN_REVERSED_CLEAR_DISPLACED_FACE_COMPLETE",*desc),m
    return Choice((-.5).hex(),"CONTINUE_RETRACT_AWAIT_ACTUAL_CLEARANCE",*desc),m


def actual_native(w,req,result,rows,choice):
    # Independent passive-root impulse consistency check. This does not copy
    # ArticulatedPhysics's coupled B solver or claim exact physical contact.
    x,y=val(req),val(result)
    for a,b in zip(x["objects"],y["objects"],strict=True):
        a["position"],a["velocity"]=b["position"],b["velocity"]
    x["objects"][0]["motors"][HINGE]=y["objects"][0]["motors"][HINGE]
    assert x==y and track(req)==track(result) and track(result)[3]==choice.target
    assert motor(w)[2]==motor(result)[2]==0.0.hex()
    for old,new in zip(w.objects,result.objects,strict=True):
        expect_pos=tuple(old.position[i]+new.velocity[i]*DT for i in range(3))
        assert new.position==expect_pos
    old_m=w.objects[0].motors[HINGE]
    new_m=result.objects[0].motors[HINGE]
    # Exact native interior integration relation; at bounds zero outward
    # recorded velocity can differ from pre-clamp integration speed.
    if -1.<new_m.angle<1.:
        assert new_m.angle==old_m.angle+new_m.speed*DT
    impulses=[0.,0.,0.]
    for a,b,n,j,f in rows:
        vector=unhex(n);imp=float.fromhex(j);friction=float.fromhex(f)
        assert (a,b)==("B","C") and imp>0. and math.isfinite(imp) and friction==0.
        assert all(math.isfinite(v) for v in vector) and sum(v*v for v in vector)==1.
        for i in range(3):impulses[i]-=vector[i]*imp
    old_c,new_c=w.objects[1],result.objects[1]
    expected=tuple(old_c.velocity[i]+impulses[i]/(1.+1e-9) for i in range(3))
    residual=max(abs(v-u) for v,u in zip(new_c.velocity,expected,strict=True))
    assert residual<=1e-12
    return (hx(impulses),hx(expected),residual.hex())


class Trial:
    def __init__(self,arm):
        self.arm=arm
        self.w=make_world()
        self.physics=ArticulatedPhysics(substeps=1,iterations=1,curve="linear")
        assert self.physics.substeps==self.physics.iterations==1 and self.physics.curve=="linear"
        assert not self.physics.contacts
        admit(self.w)
        self.g=geometry(self.w)
        self.p=packet(self.w,0,self.g,Touch("MOUNT_NO_INTERVAL",None))
        self.m=initial(self.p,arm)
        self.steps=0
        self.mount=(wh(self.w),raw(self.w),self.g,self.p)
        self.initial_c=self.w.objects[1].position
        self.events=[]
        self.retract=None
        self.choices=[]
        meta(["MOUNT",arm,wh(self.w),raw(self.w),motor(self.w),track(self.w),h(track(self.w)),self.g,h(self.g),
              self.p,h(self.p),self.m])

    def decision(self):
        assert self.steps==self.p.tick
        return select(self.p,self.m)

    def step(self,choice,new_state):
        w,g,p,m=self.w,self.g,self.p,self.m
        t=self.steps
        assert t==p.tick<HORIZON and choice.target is not None
        assert (choice,new_state)==self.decision()
        before=wh(w)
        assert p==packet(w,t,g,p.tactile)
        u=float.fromhex(choice.target)
        assert u in (-.5,0.,.5)
        req=w.model_copy(deep=True)
        req.objects[0].motion=[Keyframe(time=0.,velocity=None,targets={HINGE:u})]
        req.objects[0].motion_start=t*DT
        a,b=val(w),val(req)
        a["objects"][0]["motion"]=b["objects"][0]["motion"]
        a["objects"][0]["motion_start"]=b["objects"][0]["motion_start"]
        assert a==b and raw(w)==raw(req) and motor(w)==motor(req)
        request=wh(req)
        tr=track(req)
        # Pre actual native source: actual geometry is the previous immutable
        # MOUNT/R; target-only request proves it cannot change pre-overlap.
        pre=["P",self.arm,t,before,request,h(p),h(g),motor(w),track(w),h(track(w)),tr,h(tr),m,choice,new_state,g.pairs]
        assert size(pre)<=PRE
        reserve(PRE+RET)
        emit(pre,PRE)
        previous_contacts=self.physics.contacts
        self.steps+=1
        result=self.physics.step(req,t*DT)
        rows=contact_rows(self.physics.contacts)
        after=wh(result)
        ret_g=None
        try:
            admit(result)
            assert result is not w and result is not req and wh(w)==before and wh(req)==request
            # Direct native method resets the interval contact list, never a cache/peek.
            assert self.physics.contacts is not previous_contacts
            audit=actual_native(w,req,result,rows,choice)
            qualifier=contact_source(g,rows)
            ret_g=geometry(result)
            fresh=packet(result,t+1,ret_g,touch(rows))
            own_face=face(fresh)
            true_c_shift=result.objects[1].position[1]-self.initial_c[1]
            local_delta=None if own_face is None or m.face0 is None else own_face-float.fromhex(m.face0)
            # Check ray-derived face is genuine from native passive geometry,
            # never use this evaluator fact as actor's input or eligibility.
            if own_face is not None:
                assert abs(own_face-float.fromhex(ret_g.surfaces[-1][-2][1]))<=1e-12
            row=["R",self.arm,t+1,request,after,raw(result),motor(result),track(result),h(track(result)),
                 rows,qualifier,audit,ret_g,h(ret_g),fresh,h(fresh),new_state,true_c_shift.hex(),
                 None if local_delta is None else local_delta.hex()]
            assert size(row)<=RET and size(pre)+size(row)<=PRE+RET
        except (AssertionError,ValueError,TypeError,AttributeError,IndexError,OverflowError) as exc:
            emit(["INVALID_ACTUAL",self.arm,t+1,request,after,raw(result),motor(result),track(result),
                  rows,ret_g,str(exc)[:160]],FINAL)
            raise
        emit(row,RET)
        if rows:
            self.events.append((t,t+1,rows,qualifier,true_c_shift.hex(),h(fresh)))
        if choice.reason=="ACTUAL_OWN_CONTACT_AND_FACE_SHIFT_RETRACT":
            assert self.retract is None
            self.retract=(t,h(p),choice,m.source_tick)
        self.choices.append(choice)
        self.w,self.p,self.g,self.m=result,fresh,ret_g,new_state

    def end(self,choice):
        actual_c=tuple(float(x)-x0 for x,x0 in zip(self.w.objects[1].position,self.initial_c,strict=True))
        comp=(choice.target is None and choice.reason=="ACTUAL_OWN_REVERSED_CLEAR_DISPLACED_FACE_COMPLETE")
        source_ok=False
        if self.retract is not None:
            tick,sha,selected,base=self.retract
            source_ok=any(e[1]==tick and e[3][1] and e[5]==sha and float.fromhex(e[4])>SHIFT
                          for e in self.events)
        verified=(comp and source_ok and all(e[3][1] for e in self.events)
                  and self.retract is not None and self.steps>self.retract[0]
                  and float.fromhex(self.p.motor[1])<0. and separated(self.g)
                  and actual_c[1]>SHIFT and not self.physics.contacts)
        return dict(arm=self.arm,actual_steps=self.steps,actual_actions=self.choices,
                    contact_events=self.events,retract_source=self.retract,
                    actual_final_c_displacement=hx(actual_c),final_private_packet=self.p,final_private_sha=h(self.p),
                    final_pair_geometry=self.g.pairs,final_native_world_sha=wh(self.w),
                    final_private_decision=choice,private_complete=comp,
                    verified_contact_source=source_ok,actual_full_separation=separated(self.g),
                    verified_completion=verified,right_censored=choice.target is not None and self.steps==HORIZON)


def run():
    meta(["LAW","E82","all floats f64.hex; dt=1/32; q=1/64; actual ArticulatedPhysics one substep/one iteration, linear",
          "actual object order B,C raw xyz/vxyz; Motor angle/speed/base target; target-only track [start,time,null,hinge_target]",
          "geometry [four surfaces(name,centre,rotation9,half,lo,hi),pairs(part,xyz_signed_overlap,max_signed_gap),tip(centre,rotation9),root_frame_Y,ray,local_tag,raw_distance,origin_exterior]",
          "Contact native [a,b,normal,positive_normal_impulse,friction_impulse] has no part ID; qualifier [evaluator_pre_overlapping_parts,independent_tip_only_truth,reason]",
          "touch private [status,signed_own_impulse_or_null]; p [tick,root_pv,motor,effective,tip,direction,actual_ray,local_tag,touch,previous_target]",
          "state [phase,actual_mount_face,source_tick,retract_source_tick]; choose [target_or_null,reason,actual_own_face,observed_face_shift,observed_ray_minus_own_projected_tip_half]",
          "P [arm,source_tick,world_sha,request_sha,own_sha,geometry_sha,motor,prior_track,prior_track_sha,selected_track,track_sha,old_private_state,choice,new_private_state,actual_pre_pairs]",
          "R [arm,return_tick,request_sha,return_sha,raw_pv,motor,returned_track,track_sha,raw_actual_contacts,independent_source_qualifier,passive_impulse_audit,actual_geometry,geometry_sha,fresh_own,own_sha,new_state,true_C_y_shift,private_face_shift]",
          "passive independent audit expected velocity from actual object impulse / regularized free-root mass (1+1e-9), residual tolerance1e-12; no B coupled solver reproduction",
          "actual current ray source only, origin nonself exterior and bounded<=64q; MISS/invalid source never clearance. Signed tactile does not attribute part to actor.",
          "no physical grasp, human hardware, root drive, stock, hidden peer, general learning, or unselected hypothetical motion"])
    meta(["WORLD_TEMPLATE",val(make_world())])
    f,n=(Trial(arm) for arm in ("F","N"))
    assert f.w is not n.w and f.physics is not n.physics
    same=f.mount==n.mount
    actual_pair=f.g.pairs
    geometry_ok=(not overlapping(f.g) and all(float.fromhex(gap)>0. for _,_,gap in actual_pair)
                 and float.fromhex(actual_pair[2][2])==.75*Q)
    f0=face(f.p)
    eligible=(f.m.phase=="PUSH" and f.g.tag=="C" and geometry_ok and f0 is not None
              and abs(f0-float.fromhex(f.g.surfaces[-1][-2][1]))<=1e-12)
    meta(["ACTUAL_MOUNT_GATE",same,geometry_ok,eligible,h(f.p),actual_pair])
    if not same:stop("ACTUAL_INITIAL_PAIR_MISMATCH",0)
    if not geometry_ok or (f0 is not None and not eligible):stop("INVALID_INITIAL_ACTUAL_GEOMETRY",0)
    # Initial miss is genuine UNKNOWN without attempting a motion.
    completion=None
    for _ in range(HORIZON):
        fc,fm=f.decision()
        nc,nm=n.decision()
        if fc.target is None:
            completion=fc
            break
        f.step(fc,fm)
        assert nc.target==0.0.hex()
        n.step(nc,nm)
    if completion is None:completion,_=f.decision()
    nc,_=n.decision()
    fe,ne=f.end(completion),n.end(nc)
    assert f.steps==n.steps
    neutral=(raw(n.w)==n.mount[1] and motor(n.w)==hx((0.,0.,0.)) and not n.events
             and tuple(c.target for c in n.choices)==(0.0.hex(),)*n.steps)
    meta(dict(kind="case_end",**fe))
    meta(dict(kind="case_end",**ne))
    meta(dict(kind="summary",result="E82_ARTICULATED_CONTACT_COMPLETE_PENDING_EXTERNAL_AUDIT",
              actual_steps=f.steps+n.steps,paired_steps=f.steps,actual_ray_calls=f.steps+n.steps+2,
              actual_source_contact_events=len(f.events)+len(n.events),
              mount_gate=bool(same and eligible),neutral_unchanged=neutral,
              capability_candidate=bool(same and eligible and neutral and fe["verified_completion"]),
              no_policy_superiority_learning_grasp_or_formal_authority_claim=True))
