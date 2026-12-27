"""E57: independent private goals and actual persistent material affordance."""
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
IDS=("A","C","B","WN","WE")
AI,CI,BI=0,1,2
GOAL_A=37*Q
GOAL_B=(20*Q,0.)
GATE_X=-20*Q
HORIZON=40
RAY_RANGE=64*Q
EPS=1e-5
OFFSETS=(-8,0,8)
DIRS={"X+":(1.,0.,0.),"X-":(-1.,0.,0.),"Y+":(0.,1.,0.),"Y-":(0.,-1.,0.)}
COMMANDS={"H":ZERO,**{k:tuple(2*v for v in d) for k,d in DIRS.items()}}
CASES=tuple((r,m) for r in ("NORTH","SOUTH") for m in ("ADAPTIVE","FIXED_SOUTH"))
RAW_CAP=448976
ROW_CAP=8192
RETURN_BOUND=4096
FINAL_RESERVE=8192
raw_bytes=0


def canon(row):
    return json.dumps(row,sort_keys=True,separators=(",",":"),ensure_ascii=True,
                      allow_nan=False).encode("ascii")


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


def hexv(seq):
    return tuple(float(x).hex() for x in seq)


def unpack(pv):
    return tuple(float.fromhex(x) for x in pv)


def value(w):
    return w.model_dump(mode="json")


def whash(w):
    return digest(value(w))


def raw(w):
    return tuple(hexv((*o.position,*o.velocity)) for o in w.objects)


class AOwn(NamedTuple):
    tick:int
    pv:tuple
    origin_y:str
    goal_sign:int
    displacement_goal_q:int
    previous:str


class BOwn(NamedTuple):
    tick:int
    pv:tuple
    goal:tuple
    rays:tuple  # actual bounded triples, (direction, ((offset_q, hex|NO_RETURN), ...))
    previous:str


class BProposal(NamedTuple):
    command:str | None
    route:str | None
    phase:str
    reason:str


def own_data(p):
    return p._asdict()


def own_digest(p):
    return sha256(canon(own_data(p))).hexdigest()


def receipt_data(p):
    # Lossless trace projection: own pv is the corresponding exact raw native
    # row at the same committed return; the in-memory packet remains complete.
    row=own_data(p)
    del row["pv"]
    return row


def admit(w):
    assert w.version==2 and w.dt==DT and w.environment.gravity==ZERO and not w.environment.ground_enabled
    assert tuple(w.definitions)==("box",) and tuple(o.id for o in w.objects)==IDS
    d=w.definitions["box"]
    assert len(d.parts)==1 and not d.joints and not d.emotion_motors
    p=d.parts[0]
    assert p.id=="body" and p.primitive=="box" and p.visible and p.collision and p.half==HALF
    assert p.offset==p.rotation==ZERO and p.joint is p.mesh is p.sdf is None
    for i,o in enumerate(w.objects):
        assert o.kind=="box" and o.dynamic==(i<3) and o.mass==1 and o.restitution==0
        assert o.position[2]==1 and o.velocity[2]==0 and o.scale==(1.,)*3
        assert o.rotation==o.angular_velocity==ZERO and not o.motion_loop and not o.motors
        assert o.drive_acceleration==64 and not o.part_materials and not o.morph_weights
        assert all(math.isfinite(float(v)) for v in (*o.position,*o.velocity))
        assert all(abs(float(v))<=2 for v in o.position[:2])
        assert all(abs(float(v))<=2 for v in o.velocity[:2])
        if i in (AI,BI):
            assert o.agent is not None and o.agent.mode=="idle" and not o.agent.memory
            assert o.agent.decisions==0 and o.agent.distance==0
            if o.motion:
                k,=o.motion
                assert k.time==0 and not k.targets and k.velocity in COMMANDS.values()
                assert o.motion_start/DT in range(HORIZON)
        else:
            assert o.agent is None and not o.motion and o.motion_start==0
    assert w.objects[3].position==(0.,60*Q,1.) and w.objects[3].velocity==ZERO
    assert w.objects[4].position==(44*Q,0.,1.) and w.objects[4].velocity==ZERO


def make_world():
    coords=((0,-18),(0,0),(-80,0),(0,60),(44,0))
    return World(definitions={"box":Definition(parts=[Part(id="body",primitive="box",half=HALF)])},
        objects=[Object(id=name,kind="box",position=(x*Q,y*Q,1.),velocity=ZERO,
                        mass=1,restitution=0,dynamic=i<3,drive_acceleration=64,
                        agent=AgentState(mode="idle") if i in (AI,BI) else None)
                 for i,(name,(x,y)) in enumerate(zip(IDS,coords,strict=True))],
        dt=DT,environment=Environment(gravity=ZERO,ground_enabled=False))


def surface_rays(w):
    """Actual nearest bounded ray intersections at B centre and both edge rays.
    Only B is excluded. No hit identity or out-of-range metric enters packet.
    """
    before=whash(w)
    origin=np.asarray(w.objects[BI].position,dtype=float)
    geo=ReferenceGeometry()
    surfaces=[]
    for i,o in enumerate(w.objects):
        if i==BI:
            continue
        s,=geo.surfaces(o,w.definitions[o.kind])
        assert s.primitive=="box" and s.visible and s.collision
        assert np.isfinite(s.center).all() and np.isfinite(s.half).all() and (s.half>0).all()
        surfaces.append(s)
    result=[]
    for label,vec in DIRS.items():
        direction=np.array([vec],dtype=float)
        # Fixed world lateral offsets: X rays vary y, Y rays vary x.
        lateral=1 if label[0]=="X" else 0
        band=[]
        for offset in OFFSETS:
            ray_origin=origin.copy()
            ray_origin[lateral]+=offset*Q
            nearest=math.inf
            for s in surfaces:
                # An origin in/within fixed EPS of another solid does not admit
                # a clearance reading (never reinterpret a far face as clear).
                assert not (np.abs((ray_origin-s.center)@s.rotation)<=s.half+EPS).all()
                t,_,_=ReferenceRenderer.hit(s,ray_origin,direction)
                d=float(t[0])
                assert not math.isnan(d) and d>EPS
                nearest=min(nearest,d)
            reading=float(nearest).hex() if nearest<=RAY_RANGE else "NO_RETURN"
            band.append((offset,reading))
        result.append((label,tuple(band)))
    assert whash(w)==before
    return tuple(result)


def packet_a(w,t,goal_sign,previous):
    return AOwn(t,raw(w)[AI],(-18*Q).hex(),goal_sign,37,previous)


def packet_b(w,t,previous,rays):
    return BOwn(t,raw(w)[BI],GOAL_B,rays,previous)


def a_goal(p):
    assert type(p) is AOwn and p.goal_sign in (-1,1) and p.displacement_goal_q==37
    y=unpack(p.pv)[1]
    return p.goal_sign*(y-float.fromhex(p.origin_y))>=p.displacement_goal_q*Q


def a_rest_goal(p):
    return a_goal(p) and unpack(p.pv)[3:]==ZERO


def select_a(p):
    # Own signed displacement only; A never receives anything about B or C.
    return "H" if a_goal(p) else ("Y+" if p.goal_sign==1 else "Y-")


def b_goal(p):
    v=unpack(p.pv)
    return v[0]>=p.goal[0] and v[1]==p.goal[1] and v[3:]==ZERO


def ray_support(p,command,length,strict=True):
    assert type(p) is BOwn and command in DIRS and 0<=length<=RAY_RANGE
    rays=dict(p.rays)[command]
    assert tuple(o for o,_ in rays)==OFFSETS
    for offset,value_hex in rays:
        if value_hex=="NO_RETURN":
            if strict and length>=RAY_RANGE:
                return False
        else:
            d=float.fromhex(value_hex)
            assert EPS<d<=RAY_RANGE
            if (d<=length if strict else d<length):
                return False
    return True


def select_b(p,mode,route,phase):
    """Own packet + own remembered route/phase only. No evaluator/root/material data."""
    assert type(p) is BOwn and p.goal==GOAL_B and mode in ("ADAPTIVE","FIXED_SOUTH")
    x,y,z,vx,vy,vz=unpack(p.pv)
    assert z==1 and vz==0
    if route is None:
        assert phase=="APPROACH" and y==0
        if x<GATE_X:
            proposal=BProposal("X+",None,"APPROACH","OWN_FORWARD_APPROACH")
        else:
            assert x==GATE_X
            remaining=p.goal[0]-x+HALF[0]
            direct=(mode=="ADAPTIVE" and remaining<=RAY_RANGE
                    and ray_support(p,"X+",remaining,strict=True))
            if direct:
                proposal=BProposal("X+","DIRECT","DIRECT","FRESH_WIDTH_SUPPORTS_REMAINING_GOAL")
            else:
                # The same real, viable south fallback in both roots.
                proposal=BProposal("H","DETOUR","SOUTH","OWN_BRAKE_FOR_SOUTH_FALLBACK")
    elif route=="DIRECT":
        assert phase=="DIRECT" and y==0 and vy==0 and x<=p.goal[0]
        proposal=BProposal("X+" if x<p.goal[0] else "H",route,phase,"OWN_DIRECT_GOAL")
    else:
        assert route=="DETOUR"
        if phase=="SOUTH":
            assert x==GATE_X and y>=-20*Q
            if y>-20*Q:
                proposal=BProposal("H" if vx!=0 else "Y-",route,phase,"OWN_SOUTH_WAYPOINT")
            else:
                proposal=BProposal("H" if vy!=0 else "X+",route,"EAST","OWN_AXIS_CHANGE_TO_EAST")
        elif phase=="EAST":
            assert y==-20*Q and x<=p.goal[0]
            if x<p.goal[0]:
                proposal=BProposal("H" if vy!=0 else "X+",route,phase,"OWN_EAST_WAYPOINT")
            else:
                proposal=BProposal("H" if vx!=0 else "Y+",route,"NORTH","OWN_AXIS_CHANGE_TO_NORTH")
        elif phase=="NORTH":
            assert x==p.goal[0] and y<=0
            proposal=BProposal("H" if vx!=0 or y==0 else "Y+",route,phase,"OWN_FINAL_NORTH_GOAL")
        else:
            raise AssertionError("unknown own route phase")
    if proposal.command!="H":
        # Every true selected motion segment requires its own fresh current
        # centre+both-edge rays; NO_RETURN only supports this bounded segment.
        if not ray_support(p,proposal.command,12*Q,strict=True):
            return proposal._replace(command=None,reason="BLOCKED_FRESH_WIDTH_NO_NEW_ROUTE")
        desired=COMMANDS[proposal.command]
        # No unbraked axis reversal/rotation.
        v=(vx,vy,vz)
        assert v==ZERO or v==desired
    return proposal


def signed_gap(a,b):
    return max(abs(a.position[j]-b.position[j])-2*HALF[j] for j in (0,1))


def swept_gap(a0,a1,b0,b1):
    # Conservative separation of the two full swept AABB enclosing bands over
    # actual committed endpoints, rather than a native impulse claim.
    gaps=[]
    for j in (0,1):
        alo=min(a0.position[j],a1.position[j])-HALF[j]
        ahi=max(a0.position[j],a1.position[j])+HALF[j]
        blo=min(b0.position[j],b1.position[j])-HALF[j]
        bhi=max(b0.position[j],b1.position[j])+HALF[j]
        gaps.append(max(blo-ahi,alo-bhi))
    return max(gaps)


PAIR_ORDER=tuple((i,j) for i in range(len(IDS)) for j in range(i+1,len(IDS)))
CRITICAL_PAIRS=((AI,CI),(CI,3),(CI,4))


def contact_geometry(w,critical=False):
    # Fixed orders in law row avoid repeating evaluator-only IDs each step.
    # Every remaining endpoint gap is exactly reconstructible from full raw pv.
    order=CRITICAL_PAIRS if critical else PAIR_ORDER
    return tuple(float(signed_gap(w.objects[i],w.objects[j])).hex() for i,j in order)


def tracks(w):
    data=value(w)["objects"]
    return tuple((IDS[i],data[i]["motion_start"],data[i]["motion"]) for i in (AI,BI))


def equal_except_pv(before,after):
    a,b=value(before),value(after)
    for x,y in zip(a["objects"],b["objects"],strict=True):
        x["position"],x["velocity"]=y["position"],y["velocity"]
    return a==b


class Trial:
    """Evaluator retains native state and independent owner-local commitments."""
    def __init__(self,root,mode):
        self.case=(root,mode)
        self.sign=1 if root=="NORTH" else -1
        self.mode=mode
        self.physics=ReferencePhysics()
        self.w=make_world()
        self.tick=0
        self.serial=0
        self.route=None
        self.phase="APPROACH"
        self.status=None
        self.gate_material=None
        self.travel_a=0.
        self.travel_b=0.
        self.ray_bands=0
        self.source_steps=0
        admit(self.w)
        br=surface_rays(self.w)
        self.ray_bands+=len(br)
        self.a=packet_a(self.w,0,self.sign,"INIT")
        self.b=packet_b(self.w,0,"INIT",br)
        self.prefix=[(canon(own_data(self.a)),canon(own_data(self.b)),whash(self.w),None)]
        mount=dict(kind="mount",case=self.case,tick=0,world=value(self.w),world_sha256=whash(self.w),
                   raw=raw(self.w),A=own_data(self.a),B=own_data(self.b),
                   contact_geometry=contact_geometry(self.w),ray_offsets_q=OFFSETS,
                   mode=mode)
        reserve(len(canon(mount))+1,case=self.case,tick=0,phase="MOUNT")
        emit(mount)

    def done(self):
        return a_rest_goal(self.a) and b_goal(self.b)

    def step(self,prefix):
        assert self.status is None and self.tick==self.serial and self.tick<HORIZON
        assert self.tick<15 if prefix else self.tick>=15
        w=self.w
        before=whash(w)
        # Both immutable selected own proposals from fresh current receipts,
        # neither sees the other's proposal or any evaluator information.
        assert self.a.tick==self.b.tick==self.tick
        assert self.a==packet_a(w,self.tick,self.sign,self.a.previous)
        assert self.b.pv==raw(w)[BI]
        command_a=select_a(self.a)
        proposal=select_b(self.b,self.mode,self.route,self.phase)
        command_b=proposal.command
        assert whash(w)==before
        if command_b is None:
            row=dict(kind="case_exhaustion",case=self.case,tick=self.tick,phase="PREFIX" if prefix else "SUFFIX",
                     source_sha256=before,A=own_data(self.a),B=own_data(self.b),reason=proposal.reason,
                     no_native_action=True)
            reserve(len(canon(row))+1,case=self.case,tick=self.tick)
            emit(row)
            self.status="BLOCKED_FRESH_WIDTH"
            return False
        assert command_a in COMMANDS and command_b in COMMANDS
        request=w.model_copy(deep=True)
        for i,cmd in ((AI,command_a),(BI,command_b)):
            request.objects[i].motion=[Keyframe(time=0,velocity=COMMANDS[cmd])]
            request.objects[i].motion_start=self.tick*DT
        old,new=value(w),value(request)
        for i in (AI,BI):
            old["objects"][i]["motion"]=new["objects"][i]["motion"]
            old["objects"][i]["motion_start"]=new["objects"][i]["motion_start"]
        assert old==new
        assert raw(w)==raw(request)
        req=whash(request)
        pre=dict(kind="precommit",case=self.case,tick=self.tick+1,phase="PREFIX" if prefix else "SUFFIX",
                 source_sha256=before,request_sha256=req,
                 A_sha256=own_digest(self.a),B_sha256=own_digest(self.b),A_action=command_a,
                 B_proposal=proposal._asdict(),prior_route=self.route,prior_phase=self.phase,
                 accepted_tracks=tracks(request),time_hex=float(self.tick*DT).hex())
        npre=len(canon(pre))+1
        assert npre<=ROW_CAP
        # Worst-case complete return and final/censor space BEFORE native action.
        reserve(npre+RETURN_BOUND,case=self.case,tick=self.tick+1,phase="PREFIX" if prefix else "SUFFIX")
        emit(pre)
        self.serial+=1
        result=self.physics.step(request,self.tick*DT)
        after=whash(result)
        try:
            admit(result)
        except AssertionError as e:
            self.tick+=1
            emit(dict(kind="invalid_native_return",case=self.case,tick=self.tick,
                      source_sha256=before,request_sha256=req,returned_sha256=after,
                      raw=raw(result),reason="NATIVE_ADMISSION"),RETURN_BOUND)
            stop("INVALID_RETURN",case=self.case,tick=self.tick,actual_step_retained=True)
        a_old,b_old=w.objects[AI],w.objects[BI]
        a_new,b_new=result.objects[AI],result.objects[BI]
        own_new_v=COMMANDS[command_b]
        # B's selected transitions are admitted cardinal unit-speed/brake only;
        # exact unobstructed velocity and position prove no native correction.
        expected_b=tuple(b_old.position[j]+own_new_v[j]*DT for j in range(3))
        clear=tuple(float(swept_gap(b_old,b_new,w.objects[i],result.objects[i])).hex()
                    for i in range(len(IDS)) if i!=BI)
        clear_ok=all(float.fromhex(x)>0 for x in clear)
        native_ok=(result is not w and result is not request and whash(w)==before
                   and whash(request)==req and equal_except_pv(request,result))
        b_ok=b_new.velocity==own_new_v and b_new.position==expected_b
        da=sum(abs(a_new.position[j]-a_old.position[j]) for j in (0,1))/Q
        db=sum(abs(b_new.position[j]-b_old.position[j]) for j in (0,1))/Q
        # Preserve native witnesses and actual state even on unexpected material/contact outcome.
        try:
            fresh_rays=surface_rays(result)
        except AssertionError:
            self.tick+=1
            emit(dict(kind="invalid_native_return",case=self.case,tick=self.tick,
                      source_sha256=before,request_sha256=req,returned_sha256=after,
                      raw=raw(result),contact_geometry=contact_geometry(result,critical=True),
                      B_swept_gap_hex=clear,reason="INVALID_ACTUAL_RAY_ORIGIN_OR_RETURN"),RETURN_BOUND)
            stop("INVALID_RETURN",case=self.case,tick=self.tick,actual_step_retained=True)
        self.ray_bands+=len(fresh_rays)
        fresh_a=packet_a(result,self.tick+1,self.sign,command_a)
        fresh_b=packet_b(result,self.tick+1,command_b,fresh_rays)
        material=raw(result)[CI]
        still=self.gate_material is None or material==self.gate_material
        checks=dict(native_source=native_ok,B_unimpeded=b_ok,B_swept_clear=clear_ok,
                    B_expected_travel=db==(0 if command_b=="H" else 4),
                    own_sources_fresh=fresh_a.tick==fresh_b.tick==self.tick+1,
                    material_stays=still)
        ret=dict(kind="return",case=self.case,tick=self.tick+1,phase="PREFIX" if prefix else "SUFFIX",
                 source_sha256=before,request_sha256=req,returned_sha256=after,
                 raw=raw(result),A_receipt=receipt_data(fresh_a),B_receipt=receipt_data(fresh_b),
                 A_goal_rest=a_rest_goal(fresh_a),B_goal_rest=b_goal(fresh_b),B_swept_gap_hex=clear,
                 contact_geometry=contact_geometry(result,critical=True),
                 travel_delta_q_hex=(float(da).hex(),float(db).hex()),checks=checks)
        assert len(canon(ret))+1<=RETURN_BOUND
        emit(ret,RETURN_BOUND)
        self.w=result
        self.tick+=1
        self.source_steps+=1
        self.travel_a+=da
        self.travel_b+=db
        self.a,self.b=fresh_a,fresh_b
        self.route,self.phase=proposal.route,proposal.phase
        if prefix:
            self.prefix.append((canon(own_data(self.a)),canon(own_data(self.b)),after,
                                (command_a,proposal.command)))
        if not all(checks.values()):
            self.status="INVALID_RETURN"
            stop("INVALID_RETURN",case=self.case,tick=self.tick,checks=checks,actual_step_retained=True)
        return True

    def gate(self):
        v=unpack(self.b.pv)
        material=raw(self.w)[CI]
        c=unpack(material)
        expected_c=(0.,44*Q,1.,0.,0.,0.) if self.sign==1 else (0.,0.,1.,0.,0.,0.)
        valid=(self.status is None and self.tick==self.serial==15 and len(self.prefix)==16
               and v==(GATE_X,0.,1.,2.,0.,0.) and self.route is None
               and self.phase=="APPROACH" and a_rest_goal(self.a) and c==expected_c)
        self.gate_material=material
        return dict(case=self.case,tick=self.tick,valid=valid,A=own_data(self.a),B=own_data(self.b),
                    material=material,returned_sha256=whash(self.w),
                    prefix_sha256=sha256(canon([[a.hex(),b.hex(),world,action]
                                                for a,b,world,action in self.prefix])).hexdigest())

    def close_row(self):
        return dict(kind="case_end",case=self.case,status=self.status,tick=self.tick,serial=self.serial,
                    world_sha256=whash(self.w),A=own_data(self.a),B=own_data(self.b),
                    A_goal_rest=a_rest_goal(self.a),B_goal_rest=b_goal(self.b),route=self.route,
                    own_travel_q_hex=(float(self.travel_a).hex(),float(self.travel_b).hex()),
                    material=raw(self.w)[CI],material_stable=self.gate_material==raw(self.w)[CI],
                    actual_ray_bands=self.ray_bands,actual_steps=self.source_steps)


def emit_bounded(row,**details):
    n=len(canon(row))+1
    assert n<=ROW_CAP
    reserve(n,**details)
    emit(row)


def run():
    emit_bounded(dict(kind="law",q_hex=Q.hex(),dt_hex=DT.hex(),half_hex=hexv(HALF),
                      range_q=64,offsets_q=OFFSETS,directions=tuple(DIRS),boundary_eps_hex=EPS.hex(),
                      A_displacement_goal_q=37,B_goal=GOAL_B,B_gate_x_q=-20,
                      fallback_waypoints_q=((-20,-20),(20,-20),(20,0)),
                      native_contact="RECONSTRUCTED_AABB_NOT_IMPULSE_RECEIPT",
                      mount_contact_pair_order=[(IDS[i],IDS[j]) for i,j in PAIR_ORDER],
                      return_contact_pair_order=[(IDS[i],IDS[j]) for i,j in CRITICAL_PAIRS],
                      owner_pv_binding={"A":AI,"B":BI},
                      precommit_own_source="FULL_PACKET_FROM_PREVIOUS_SAME_CASE_MOUNT_OR_RETURN",
                      return_receipt_pv="REJOIN_EXACT_RAW_ROW_BY_OWNER_PV_BINDING",
                      B_swept_gap_order=[name for i,name in enumerate(IDS) if i!=BI],
                      same_information_rule="IDENTICAL_CURRENT_WIDTH_RULE",
                      maximum_native_steps=160))
    trials=[Trial(root,mode) for root,mode in CASES]
    assert len({id(x.w) for x in trials})==len({id(x.physics) for x in trials})==4
    # Complete all four actual prefixes before any suffix/route proposal.
    for t in trials:
        while t.tick<15:
            if not t.step(prefix=True):
                stop("INVALID_PREFIX_BLOCKED",case=t.case,tick=t.tick)
    gates=[t.gate() for t in trials]
    same_root=tuple(trials[i].prefix==trials[i+1].prefix for i in (0,2))
    same_b=all(t.b.pv==trials[0].b.pv for t in trials)
    matched=all(same_root) and same_b and all(g["valid"] for g in gates)
    emit_bounded(dict(kind="prefix_gate",all_four_before_any_suffix=True,actual_steps=sum(t.serial for t in trials),
                      same_root_exact_histories=same_root,same_B_body_across_roots=same_b,
                      gate_ok=matched,gates=gates))
    if not matched:
        stop("INVALID_PREFIX_GATE",actual_steps=sum(t.serial for t in trials))
    for t in trials:
        while t.tick<HORIZON and t.status is None and not t.done():
            if not t.step(prefix=False):
                break
        if t.status is None:
            t.status="SUCCESS" if t.done() else "HORIZON_EXHAUSTION"
        emit_bounded(t.close_row(),case=t.case,tick=t.tick)
    by={t.case:t for t in trials}
    n_a,n_f,s_a,s_f=(by[k] for k in CASES)
    success=lambda t:t.status=="SUCCESS" and t.done()
    valid_material=all(t.gate_material==raw(t.w)[CI] for t in trials)
    positive=(all(success(t) for t in trials) and valid_material and n_a.route=="DIRECT"
              and all(t.route=="DETOUR" for t in (n_f,s_a,s_f))
              and n_a.tick<n_f.tick and n_a.travel_b<n_f.travel_b
              and s_a.tick<=s_f.tick and s_a.travel_b<=s_f.travel_b)
    predicted_pattern=([t.tick for t in trials]==[26,39,39,39]
                       and [t.travel_b for t in trials]==[100,140,140,140])
    emit_bounded(dict(kind="summary",result="E57_SHARED_MATERIAL_AFFORDANCE_COMPLETE_PENDING_EXTERNAL_AUDIT",
                      actual_resets=len(trials),actual_steps=sum(t.serial for t in trials),
                      prefix_steps=60,actual_owner_precommits=2*sum(t.serial for t in trials),
                      actual_owner_fresh=2*sum(t.source_steps for t in trials),
                      actual_ray_bands=sum(t.ray_bands for t in trials),
                      actual_rays=3*sum(t.ray_bands for t in trials),
                      valid_material=valid_material,all_prefix_gates=True,positive=bool(positive),
                      prereg_predicted_pattern=predicted_pattern,
                      outcomes=[dict(case=t.case,status=t.status,tick=t.tick,
                                     travel_B_q_hex=float(t.travel_b).hex(),route=t.route,
                                     material=raw(t.w)[CI]) for t in trials],
                      learning=False,cooperation_intent=False,algorithm_adoption=False,
                      same_information_baseline="IDENTICAL_CURRENT_WIDTH_RULE",
                      unchosen_native="NOT_RUN"))
