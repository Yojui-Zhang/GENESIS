"""E78 research-only current/private historical cue to actual material acquisition."""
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

Q, DT = 1/64, 1/32
ZERO = (0.,)*3
IDS = ("B", "C", "WL", "WR")
HALF_Q = ((8,8,8), (2,8,8), (8,8,8), (8,8,8))
OFFSETS = (-8,-4,0,4,8)
COMMANDS = {"N":(0.,2.,0.), "L":(-2.,0.,0.), "R":(2.,0.,0.), "H":ZERO, "COLLECT_ONE":ZERO}
HORIZON, CAP, INITIAL, CADENCE = 12, 4, 3, 4
RAW_CAP, PRE_CAP, RETURN_CAP, FINAL, META = 448976, 1536, 2560, 8192, 32768
EPS, RAY_RANGE = 1e-5, 64*Q
used = meta_used = 0


def canon(v):
    return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode("ascii")


def h(v):
    return sha256(canon(v)).hexdigest()


def size(v):
    return len(canon(v))+1


def emit(v, limit=8192):
    global used
    b=canon(v)
    assert len(b)+1<=limit and used+len(b)+1<=RAW_CAP
    used+=len(b)+1
    print(b.decode("ascii"),flush=True)


def reserve(n):
    if used+n+FINAL>RAW_CAP:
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


def world_data(w):
    return w.model_dump(mode="json")


def whash(w):
    return digest(world_data(w))


def qval(v):
    """Lossless exact q-grid compact scalar; signed zero and off-grid f64 hex."""
    f=float(v)
    if not math.isfinite(f):
        return f.hex()
    n=f/Q
    if n.is_integer() and f.hex()!="-0x0.0p+0":
        return int(n)
    return f.hex()


def fval(v):
    return v*Q if type(v) is int else float.fromhex(v)


def raw(w):
    return tuple(tuple(qval(v) for v in (*o.position,*o.velocity)) for o in w.objects)


def dq(v):
    f=fval(v)/Q
    assert math.isfinite(f) and f.is_integer()
    return int(f)


def make_world(sign):
    """sign is evaluator's initial-material mirror; never an actor argument."""
    half=tuple(v*Q for v in HALF_Q[0])
    narrow=tuple(v*Q for v in HALF_Q[1])
    box=Definition(parts=[Part(id="body",primitive="box",half=half)])
    carrier=Definition(parts=[Part(id="body",primitive="box",half=narrow)])
    objs=[]
    for i,(x,y,vx) in enumerate(((0,-32,0),(-16*sign,0,2*sign),(-30,0,0),(30,0,0))):
        objs.append(Object(id=IDS[i],kind="carrier" if i==1 else "box",position=(x*Q,y*Q,1.),
                           velocity=(float(vx),0.,0.),mass=1,restitution=0,dynamic=i<2,
                           drive_acceleration=64,agent=AgentState(mode="idle") if i==0 else None))
    return World(definitions={"box":box,"carrier":carrier},objects=objs,dt=DT,
                 environment=Environment(gravity=ZERO,ground_enabled=False))


def admit(w):
    assert w.version==2 and w.dt==DT and w.environment.gravity==ZERO and not w.environment.ground_enabled
    assert tuple(w.definitions)==("box","carrier") and tuple(o.id for o in w.objects)==IDS
    for i,o in enumerate(w.objects):
        assert o.kind==("carrier" if i==1 else "box") and o.dynamic==(i<2)
        d=w.definitions[o.kind]
        p,=d.parts
        assert not d.joints and not d.emotion_motors
        assert p.id=="body" and p.primitive=="box" and p.visible and p.collision
        assert p.offset==p.rotation==ZERO and p.joint is p.mesh is p.sdf is None
        assert p.half==tuple(v*Q for v in HALF_Q[i])
        assert o.mass==1 and o.restitution==0 and o.drive_acceleration==64
        assert o.rotation==o.angular_velocity==ZERO and o.scale==(1.,)*3
        assert not o.motion_loop and not o.motors and not o.part_materials and not o.morph_weights
        assert o.position[2]==1 and o.velocity[2]==0
        assert all(math.isfinite(float(v)) and abs(float(v))<=2 for v in (*o.position,*o.velocity))
        assert all((float(v)/Q).is_integer() for v in (*o.position,*o.velocity))
        if i==0:
            assert o.agent is not None and o.agent.mode=="idle" and not o.agent.memory and o.agent.decisions==0
            if o.motion:
                k,=o.motion
                assert k.time==0 and k.velocity in COMMANDS.values() and not k.targets
                assert o.motion_start/DT in range(HORIZON)
        else:
            assert o.agent is None and not o.motion and o.motion_start==0


def gap(a,b):
    return max(abs(a.position[j]-b.position[j])-(HALF_Q[IDS.index(a.id)][j]+HALF_Q[IDS.index(b.id)][j])*Q
               for j in (0,1,2))


def swept_gap(a0,a1,b0,b1):
    ha,hb=HALF_Q[IDS.index(a0.id)],HALF_Q[IDS.index(b0.id)]
    gaps=[]
    for j in range(3):
        al=min(a0.position[j],a1.position[j])-ha[j]*Q
        ah=max(a0.position[j],a1.position[j])+ha[j]*Q
        bl=min(b0.position[j],b1.position[j])-hb[j]*Q
        bh=max(b0.position[j],b1.position[j])+hb[j]*Q
        gaps.append(max(bl-ah,al-bh))
    return max(gaps)


def sense(w):
    before=whash(w)
    geo=ReferenceGeometry()
    surfaces=[]
    for o in w.objects:
        s,=geo.surfaces(o,w.definitions[o.kind])
        assert s.primitive=="box" and s.visible and s.collision
        assert np.array_equal(s.center,np.asarray(o.position,dtype=float))
        assert np.array_equal(s.rotation,np.eye(3))
        assert np.array_equal(s.half,np.array(HALF_Q[IDS.index(o.id)])*Q)
        if o.id!="B":
            surfaces.append((o.id,s))
    origin=np.asarray(w.objects[0].position,dtype=float)
    north=np.array([[0.,1.,0.]])
    band=[]
    for q in OFFSETS:
        point=origin.copy()
        point[0]+=q*Q
        distances=[]
        for name,s in surfaces:
            assert not (np.abs((point-s.center)@s.rotation)<=s.half+EPS).all()
            t,_,_=ReferenceRenderer.hit(s,point,north)
            d=float(t[0])
            assert not math.isnan(d) and d>EPS
            distances.append((name,d))
        front=min(d for name,d in distances)
        ids=tuple(name for name,d in distances if d==front) if front<=RAY_RANGE else ()
        if ids:
            assert (front/Q).is_integer()
        band.append((q,qval(front) if ids else None,ids,len(ids)>1))
    assert whash(w)==before
    return tuple(band)


def reach(w,rays):
    b,c=w.objects[:2]
    offset,d,ids,tie=rays[2]
    assert offset==0
    unique=ids==("C",) and not tie and d is not None
    distance=bool(unique and 8*Q<fval(d)<=12*Q)
    g=gap(b,c)
    rest=b.velocity==ZERO and c.velocity==ZERO
    return (bool(unique and distance and rest and g>0),unique,distance,b.velocity==ZERO,c.velocity==ZERO,qval(g))


class Ledger(NamedTuple):
    tick:int
    world_sha:str
    reserve:int
    stock:int
    spent:int
    alive:bool
    paid:tuple
    missed:int|None
    used:tuple  # (source_id, actual grant tick)


def admit_ledger(l):
    assert 0<=l.tick<=HORIZON and len(l.world_sha)==64
    assert 0<=l.reserve<=CAP and l.stock in (0,1) and 0<=l.spent<=3
    assert l.reserve+l.stock+l.spent==4
    assert l.spent==len(l.paid) and len(l.used)==1-l.stock
    assert len({sid for sid,t in l.used})==len(l.used)
    assert all(len(sid)==64 and 1<=t<=l.tick for sid,t in l.used)
    dues=tuple(range(CADENCE,l.tick+1,CADENCE))
    assert l.paid==dues if l.alive else l.paid==dues[:-1]
    assert l.alive==(l.missed is None)
    if not l.alive:
        assert l.missed==l.tick and l.tick%CADENCE==0 and l.reserve==0
    assert INITIAL-l.spent+len(l.used)==l.reserve


class Own(NamedTuple):
    tick:int
    pv:tuple
    lane:int
    alive:bool
    reserve:int
    cap:int
    rays:tuple  # distance-only actual north band ordered OFFSETS; no IDs/ties
    local:str
    material:str|None
    stock:int|None
    previous:str
    maintenance:str
    grant:str


def packet(w,l,rays,g,prev,maintenance,grant):
    assert l.world_sha==whash(w)
    eligible=g[0]
    return Own(l.tick,raw(w)[0],-20,l.alive,l.reserve,CAP,tuple(d for q,d,ids,tie in rays),
               ("AVAILABLE" if l.stock else "EMPTY") if eligible else "UNAVAILABLE",
               "C" if eligible else None,l.stock if eligible else None,prev,maintenance,grant)


class Memory(NamedTuple):
    side:int  # qualifying previous own cue offset sign, not world coordinate
    source_tick:int
    goal:int  # fixed own intercept goal, signed q coordinate; 0 means unset


def cue(p):
    """A side/center cue only from distance band; no evaluator hit identity."""
    hits=[i for i,d in zip(OFFSETS,p.rays,strict=True) if d is not None]
    if hits==[-4] and dq(p.rays[1])==12:return -1
    if hits==[4] and dq(p.rays[3])==12:return 1
    if hits==[0] and dq(p.rays[2])==12:return 0
    return None


def remember(arm,m,p):
    if arm=="M" and not m.goal and p.lane==dq(p.pv[1]):
        s=cue(p)
        if s in (-1,1):
            return Memory(s,p.tick,m.goal)
    return m


class Choice(NamedTuple):
    action:str
    reason:str
    forecast:tuple|None  # (predicted stop coordinate, stop tick, earliest local eligibility, own witness tick, current tick)


def select(arm,p,m):
    """Only private own packet, one most-recent cue (M), committed goal, assigned arm."""
    assert type(p) is Own and type(m) is Memory and p.alive and p.cap==CAP
    x,y,_,vx,vy,vz=map(dq,p.pv)
    assert vz==0 and (vx,vy) in ((0,0),(0,128),(-128,0),(128,0))
    assert y<=p.lane
    if p.grant=="GRANTED" or p.local=="EMPTY" and m.goal and x==m.goal:
        return Choice("H","OWN_ACQUIRED_OR_SOURCE_EMPTY",None),m
    if p.reserve==p.cap:
        return Choice("H","OWN_RESERVE_FULL",None),m
    if y<p.lane:
        return Choice("N","ASSIGNED_APPROACH_LANE",None),m
    if vy!=0:
        return Choice("H","BRAKE_BEFORE_LATERAL_AXIS",None),m
    forecast=None
    g=m.goal
    if not g:
        c=cue(p)
        reason="UNKNOWN_WAIT"
        if arm=="M" and c==0 and m.side in (-1,1) and m.source_tick==p.tick-1:
            g=-20*m.side
            # From actual prior side at ±4 to actual current center, infer
            # family motion direction. Public step size4q, center stop ±20q;
            # one further overlap cut to stop. B also needs one brake cut.
            stop_tick=p.tick+20//4+1
            eligibility=max(stop_tick,p.tick+abs(g-x)//4+1)
            forecast=(g,stop_tick,eligibility,m.source_tick,p.tick)
            reason="PRIOR_SIDE_THEN_CURRENT_CENTER"
        elif arm in ("W","M") and c in (-1,1):
            # Fresh cue after genuine wait. Conditional same-family projection.
            g=20*c
            stop_tick=p.tick+(20-4)//4+1
            eligibility=max(stop_tick,p.tick+abs(g-x)//4+1)
            forecast=(g,stop_tick,eligibility,p.tick,p.tick)
            reason="ACTUAL_FRESH_SIDE"
        elif arm in ("L","R"):
            g=-20 if arm=="L" else 20
            reason="FIXED_INTERCEPT_CONTROL"
        if not g:
            return Choice("H",reason,None),m
        new=Memory(m.side,m.source_tick,g)
        direction="R" if x<g else "L" if x>g else "H"
        return Choice(direction,reason,forecast),new
    if x!=g:
        direction="R" if x<g else "L"
        return Choice(direction,"OWN_COMMITTED_INTERCEPT",None),m
    if vx!=0:
        return Choice("H","BRAKE_AT_INTERCEPT",None),m
    if p.local=="AVAILABLE" and p.material=="C" and p.stock==1:
        return Choice("COLLECT_ONE","ACTUAL_CURRENT_ELIGIBLE_SOURCE",None),m
    return Choice("H","REOBSERVE_WITHOUT_ELIGIBLE_STOCK",None),m


def collect_source(l,p):
    fields=("B",p.material,"COLLECT_ONE",p.tick,l.world_sha,h(l),h(p))
    return (*fields,h(fields))


def valid_source(src,l,p,g):
    return (src==collect_source(l,p) and src[-1] not in {s for s,t in l.used}
            and p.alive and l.alive and p.local=="AVAILABLE" and p.stock==l.stock==1
            and p.material=="C" and g[0] and p.reserve==l.reserve and p.cap==CAP
            and all(dq(v)==0 for v in p.pv[3:]) and (l.reserve<CAP or (l.tick+1)%CADENCE==0))


def unchanged_except_pv(a,b):
    x,y=world_data(a),world_data(b)
    for u,v in zip(x["objects"],y["objects"],strict=True):
        u["position"],u["velocity"]=v["position"],v["velocity"]
    return x==y


def native_checks(w,req,result,action):
    # Independent evaluator for this small axis-aligned family. Never feeds the actor.
    b0,c0=w.objects[:2]
    b,c=result.objects[:2]
    v=COMMANDS[action]
    expected=tuple(b0.position[j]+v[j]*DT for j in range(3))
    assert b.position==expected and b.velocity==v
    assert raw(result)[2:]==raw(w)[2:]
    x=c0.position[0]+c0.velocity[0]*DT
    vx=c0.velocity[0]
    # touching at ±20q is not a positive overlap. Only a subsequent overlap
    # projects back to the wall and zeroes normal velocity.
    if abs(x)>20*Q:
        x=math.copysign(20*Q,x)
        vx=0.
    assert c.position==(x,0.,1.) and c.velocity==(vx,0.,0.)
    g=tuple(swept_gap(b0,b,o0,o1) for o0,o1 in zip(w.objects[1:],result.objects[1:],strict=True))
    assert all(v>0 for v in g)
    assert unchanged_except_pv(req,result)
    return tuple(qval(v) for v in g)


class Trial:
    def __init__(self,case,sign,arm):
        self.case,self.sign,self.arm=case,sign,arm
        self.w=make_world(sign)
        self.physics=ReferencePhysics()
        admit(self.w)
        self.l=Ledger(0,whash(self.w),INITIAL,1,0,True,(),None,())
        admit_ledger(self.l)
        self.r=sense(self.w)
        self.g=reach(self.w,self.r)
        self.p=packet(self.w,self.l,self.r,self.g,"INIT","NONE","NONE")
        self.m=Memory(0,0,0)
        self.m=remember(arm,self.m,self.p)
        self.steps,self.travel,self.rays=0,0,5
        self.prefix=[self.key()]
        self.forecast=None
        self.first_lateral=None
        self.first_rest=None
        self.first_eligible=None
        self.grant_tick=None
        meta(["MOUNT",case,sign,arm,raw(self.w),self.l,h(self.l),self.r,self.g,self.p,h(self.p),self.m])

    def key(self):
        return (raw(self.w),whash(self.w),self.l,self.r,self.g,self.p)

    def step(self):
        w,l,p,m=self.w,self.l,self.p,self.m
        assert self.steps==p.tick==l.tick<HORIZON and p.alive and l.alive
        before=whash(w)
        assert before==l.world_sha and self.g==reach(w,self.r)
        assert p==packet(w,l,self.r,self.g,p.previous,p.maintenance,p.grant)
        admit_ledger(l)
        choice,next_m=select(self.arm,p,m)
        action=choice.action
        src=collect_source(l,p) if action=="COLLECT_ONE" else None
        if src and not valid_source(src,l,p,self.g):
            stop("INVALID_PRECOMMIT_SOURCE",[self.case,p.tick,src,self.g])
        req=w.model_copy(deep=True)
        req.objects[0].motion=[Keyframe(time=0,velocity=COMMANDS[action])]
        req.objects[0].motion_start=p.tick*DT
        a,b=world_data(w),world_data(req)
        a["objects"][0]["motion"]=b["objects"][0]["motion"]
        a["objects"][0]["motion_start"]=b["objects"][0]["motion_start"]
        assert a==b and raw(w)==raw(req)
        request=whash(req)
        pre=["P",self.case,p.tick,before,request,h(l),h(p),m,choice,next_m,src,
             (p.tick,tuple(qval(x) for x in COMMANDS[action])),self.g]
        assert size(pre)<=PRE_CAP
        reserve(PRE_CAP+RETURN_CAP)  # entire step + final reserved before actual native solve
        emit(pre,PRE_CAP)
        self.steps+=1
        result=self.physics.step(req,p.tick*DT)
        after=whash(result)
        r=g=None
        t=p.tick+1
        try:
            admit(result)
            assert result is not w and result is not req and before==whash(w) and request==whash(req)
            clear=native_checks(w,req,result,action)
            r=sense(result)
            g=reach(result,r)
            if src:
                assert valid_source(src,l,p,self.g) and self.g[0] and g[0]
                assert result.objects[0].position==w.objects[0].position
                assert result.objects[0].velocity==w.objects[0].velocity==ZERO
                assert raw(result)[1]==raw(w)[1]
            # Actual maintenance on this real validated cut, BEFORE grant.
            reserve_now,stock,spent,alive=l.reserve,l.stock,l.spent,l.alive
            paid,missed,used_sources=l.paid,l.missed,l.used
            upkeep="NOT_DUE"
            if t%CADENCE==0:
                if reserve_now:
                    reserve_now-=1; spent+=1; paid+=(t,); upkeep="PAID"
                else:
                    alive=False; missed=t; upkeep="MISSED"
            after_due=reserve_now
            grant="NONE"
            if src:
                if not alive:grant="NO_GRANT_TERMINAL_UPKEEP"
                elif reserve_now>=CAP:grant="NO_GRANT_FULL"
                elif stock!=1:grant="NO_GRANT_NO_STOCK"
                else:
                    assert src[-1] not in {s for s,ts in used_sources}
                    used_sources+=((src[-1],t),)
                    reserve_now+=1; stock-=1; grant="GRANTED"
            new_l=Ledger(t,after,reserve_now,stock,spent,alive,paid,missed,used_sources)
            admit_ledger(new_l)
            fresh=packet(result,new_l,r,g,action,upkeep,grant)
            new_m=remember(self.arm,next_m,fresh)
            distance=sum(abs(dq(v)-dq(u)) for u,v in zip(p.pv[:2],fresh.pv[:2],strict=True))
            row=["R",self.case,t,request,after,raw(result),clear,r,g,new_l,h(new_l),fresh,h(fresh),
                 new_m,(upkeep,l.reserve,after_due,grant,l.stock,stock),distance]
            assert size(row)<=RETURN_CAP
            assert size(pre)+size(row)<=PRE_CAP+RETURN_CAP
        except (AssertionError,ValueError,TypeError,IndexError,AttributeError,OverflowError) as exc:
            emit(["INVALID_ACTUAL",self.case,t,request,after,raw(result),r,g,h(l),str(exc)[:160]],FINAL)
            raise
        emit(row,RETURN_CAP)
        if action in ("L","R") and self.first_lateral is None:
            self.first_lateral=(p.tick,action)
        if choice.forecast is not None:
            assert self.forecast is None
            self.forecast=choice.forecast
        if result.objects[1].velocity==ZERO and self.first_rest is None:
            self.first_rest=(t,dq(raw(result)[1][0]))
        if g[0] and self.first_eligible is None:
            self.first_eligible=t
        if grant=="GRANTED":
            assert self.grant_tick is None
            self.grant_tick=t
        self.w,self.l,self.p,self.r,self.g,self.m=result,new_l,fresh,r,g,new_m
        self.travel+=distance
        self.rays+=5
        if t<=4:self.prefix.append(self.key())

    def end(self):
        forecast_ok=(self.forecast is not None and self.first_rest==(self.forecast[1],self.forecast[0])
                     and self.first_eligible==self.forecast[2] and self.grant_tick is not None
                     and self.grant_tick==self.first_eligible+1)
        return dict(case=self.case,arm=self.arm,mirror=self.sign,actual_steps=self.steps,
                    actual_rays=self.rays,travel_q=self.travel,forecast=self.forecast,
                    first_lateral=self.first_lateral,first_actual_rest=self.first_rest,
                    first_actual_eligible=self.first_eligible,actual_grant_tick=self.grant_tick,
                    forecast_verified=forecast_ok,final_ledger=self.l,
                    alive_right_censor=self.l.alive and self.steps==HORIZON)


def run():
    meta(["LAW","E78","integer scalar n means exact f64 n/64; strings mean original f64.hex (including negative zero)",
          "world constructor exact; object order B,C,WL,WR; positions then velocities; dt=1/32; native request changes B motion only",
          "ledger [tick,world_sha,reserve,stock,spent,alive,paid,missed,consumed(source_id,actual_grant_tick)] SHA=compact canonical JSON",
          "own [tick,pv,lane,alive,reserve,cap,rays,local,material,stock,previous,maintenance,grant]; offsets -8,-4,0,4,8; null miss",
          "rays evaluator [offset,distance,nearest_ids,tie] actual renderer; reach [eligible,unique_C,distance_ok,B_rest,C_rest,positive_gap_q]",
          "memory [prior_side_sign,actual_source_tick,own_goal_x_q]; forecast [stop_x_q,stop_tick,earliest_eligible_tick,prior_witness_tick,current_tick]",
          "source [owner,material,action,source_tick,world_sha,ledger_sha,own_sha,id], id hashes preceding fields",
          "P [case,own_tick,world_sha,request_sha,ledger_sha,own_sha,old_memory,choice,chosen_memory,source_or_null,(track_start_tick,velocity_q),reach]",
          "R [case,return_tick,request_sha,returned_sha,raw_pv,swept_B_gaps_C_WL_WR,rays,reach,ledger,ledger_sha,own,own_sha,memory,(upkeep,reserve_before,reserve_after_due,grant,stock_before,stock_after),travel_q]",
          "MOUNT [case,mirror_sign,arm,raw,ledger,ledger_sha,rays,reach,own,own_sha,memory]",
          "Q4 fixed supply, cap4 reserve3, cadence4 true due before grant; no death cutoff, no score for a hypothetical route."])
    # A single exact full mount template suffices to reconstruct all worlds:
    # change only C initial p/v via corresponding logged raw, all other fields identical.
    meta(["WORLD_TEMPLATE",world_data(make_world(1))])
    trials=[Trial(i,sign,arm) for i,(sign,arm) in enumerate((s,a) for s in (1,-1) for a in ("M","W","L","R"))]
    assert len({id(t.w) for t in trials})==len({id(t.physics) for t in trials})==8
    # Real first four cuts all 8 worlds, before any suffix decision.
    for _ in range(4):
        for t in trials:t.step()
    same_within=all(all(trials[i].prefix==trials[i+j].prefix for j in range(1,4)) for i in (0,4))
    current_same=all(t.p==trials[0].p for t in trials)
    actual_gates=[]
    for t in trials:
        prev=t.prefix[3]
        side=-t.sign
        expected_offset=4*side
        prev_band=prev[3]
        now_band=t.r
        prev_hits=tuple((q,d,ids,tie) for q,d,ids,tie in prev_band if d is not None)
        now_hits=tuple((q,d,ids,tie) for q,d,ids,tie in now_band if d is not None)
        valid=(prev_hits==((expected_offset,12,("C",),False),) and cue(prev[5])==side
               and now_hits==((0,12,("C",),False),) and cue(t.p)==0
               and prev[5].local==t.p.local=="UNAVAILABLE"
               and prev[5].material is t.p.material is None and prev[5].stock is t.p.stock is None
               and prev[0][0]==(0,-20,64,0,128,0) and t.p.pv==(0,-20,64,0,0,0)
               and dq(prev[0][1][0])==expected_offset and dq(raw(t.w)[1][0])==0
               and dq(prev[0][1][3])==dq(raw(t.w)[1][3])==t.sign*128
               and t.p.previous=="H" and t.l.reserve==2 and t.l.paid==(4,)
               and (t.m==Memory(side,3,0) if t.arm=="M" else t.m==Memory(0,0,0)))
        actual_gates.append([t.case,valid,h(prev[5]),h(t.p),prev_hits,now_hits,t.m])
    gate_ok=same_within and current_same and all(g[1] for g in actual_gates)
    meta(["PREFIX_GATE",sum(t.steps for t in trials),same_within,current_same,gate_ok,actual_gates])
    if not gate_ok:stop("INVALID_REAL_PREFIX_GATE",sum(t.steps for t in trials))
    for _ in range(4,HORIZON):
        for t in trials:
            if t.l.alive:t.step()
    ends=[t.end() for t in trials]
    positives=[]
    for i,sign in ((0,1),(4,-1)):
        m,w,l,r=ends[i:i+4]
        positives.append(bool(m["first_lateral"]==(4,"R" if sign==1 else "L")
                              and m["forecast_verified"] and w["forecast_verified"]
                              and m["actual_grant_tick"] is not None and w["actual_grant_tick"] is not None
                              and m["actual_grant_tick"]<w["actual_grant_tick"]
                              and m["alive_right_censor"] and w["alive_right_censor"]
                              and m["final_ledger"].stock==w["final_ledger"].stock==0
                              and m["final_ledger"].spent==w["final_ledger"].spent==3))
    for e in ends:meta(dict(kind="case_end",**e))
    meta(dict(kind="summary",result="E78_MOVING_MATERIAL_COMPLETE_PENDING_EXTERNAL_AUDIT",
              actual_steps=sum(t.steps for t in trials),actual_rays=sum(t.rays for t in trials),
              grant_ticks=[t.grant_tick for t in trials],actual_paid=sum(t.l.spent for t in trials),
              actual_missed=sum(t.l.missed is not None for t in trials),gates_valid=gate_ok,
              both_roots_earlier_actual_grant=all(positives),root_positives=positives,
              candidate="MINIMUM_ONE_WITNESS_BOUNDED_TASK" if all(positives) else "NO_ADOPTION",
              no_general_learning_or_survival_claim=True))
