"""E80 isolated native own-route conditional forecast, withdrawal and reforecast."""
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
HALF, ZERO = (8*Q,)*3, (0.,)*3
IDS = ("A","B")
GOAL_B = (20,0)
LANE = -20
OFFSETS = (-8,0,8)
DIRS = {"N":(0.,1.,0.),"E":(1.,0.,0.),"S":(0.,-1.,0.),"W":(-1.,0.,0.)}
COMMANDS = {"H":ZERO,**{k:tuple(2*x for x in v) for k,v in DIRS.items()}}
HORIZON = 32
CAP, PRE, RET, FINAL, META = 448976,1536,1536,8192,32768
EPS, RAY_RANGE = 1e-5,64*Q
used = meta_used = 0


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


def val(w):
    return w.model_dump(mode="json")


def wh(w):
    return digest(val(w))


def q(v):
    """Exact q-grid binary64 representation; signed-zero/off-grid hex retained."""
    f=float(v)
    if math.isfinite(f) and (f/Q).is_integer() and f.hex()!="-0x0.0p+0":
        return int(f/Q)
    return f.hex()


def deq(v):
    f=float(v)*Q if type(v) is int else float.fromhex(v)
    assert math.isfinite(f) and (f/Q).is_integer()
    return int(f/Q)


def raw(w):
    return tuple(tuple(q(v) for v in (*o.position,*o.velocity)) for o in w.objects)


def make_world():
    return World(definitions={"box":Definition(parts=[Part(id="body",primitive="box",half=HALF)])},
                 objects=[Object(id=name,kind="box",position=(x*Q,y*Q,1.),velocity=ZERO,
                                 mass=1,restitution=0,dynamic=True,drive_acceleration=64,
                                 agent=AgentState(mode="idle"))
                          for name,(x,y) in zip(IDS,((0,-32),(-36,0)),strict=True)],
                 dt=DT,environment=Environment(gravity=ZERO,ground_enabled=False))


def admit(w):
    assert w.version==2 and w.dt==DT and w.environment.gravity==ZERO and not w.environment.ground_enabled
    assert tuple(w.definitions)==("box",) and tuple(o.id for o in w.objects)==IDS
    d=w.definitions["box"]
    p,=d.parts
    assert not d.joints and not d.emotion_motors
    assert p.id=="body" and p.primitive=="box" and p.visible and p.collision and p.half==HALF
    assert p.offset==p.rotation==ZERO and p.joint is p.mesh is p.sdf is None
    for o in w.objects:
        assert o.kind=="box" and o.dynamic and o.mass==1 and o.restitution==0 and o.drive_acceleration==64
        assert o.position[2]==1 and o.velocity[2]==0 and o.scale==(1.,)*3
        assert o.rotation==o.angular_velocity==ZERO and not o.motion_loop and not o.motors
        assert not o.part_materials and not o.morph_weights
        assert all(math.isfinite(float(x)) and abs(float(x))<=2 and (float(x)/Q).is_integer()
                   for x in (*o.position,*o.velocity))
        assert o.agent is not None and o.agent.mode=="idle" and not o.agent.memory
        assert o.agent.decisions==0 and o.agent.distance==0
        if o.motion:
            k,=o.motion
            assert k.time==0 and not k.targets and k.velocity in COMMANDS.values()
            assert o.motion_start/DT in range(HORIZON)


def swept(a0,a1,b0,b1):
    # Conservative swept AABB union separation for the actual paired segment.
    gaps=[]
    for j in range(3):
        al=min(a0.position[j],a1.position[j])-HALF[j]
        ah=max(a0.position[j],a1.position[j])+HALF[j]
        bl=min(b0.position[j],b1.position[j])-HALF[j]
        bh=max(b0.position[j],b1.position[j])+HALF[j]
        gaps.append(max(bl-ah,al-bh))
    return max(gaps)


def sense(w):
    """One immutable actual cut, 3 rays A + 12 rays B, all nonself surfaces."""
    before=wh(w)
    geo=ReferenceGeometry()
    surfaces=[]
    for o in w.objects:
        s,=geo.surfaces(o,w.definitions[o.kind])
        assert s.primitive=="box" and s.visible and s.collision
        assert np.array_equal(s.center,np.asarray(o.position,dtype=float))
        assert np.array_equal(s.rotation,np.eye(3)) and np.array_equal(s.half,np.asarray(HALF))
        surfaces.append(s)
    distances,identities=[],[]
    for i,names in enumerate((("N",),tuple(DIRS))):
        origin=np.asarray(w.objects[i].position,dtype=float)
        others=[(j,s) for j,s in enumerate(surfaces) if j!=i]
        bands,ids_bands=[],[]
        for name in names:
            vector=np.array([DIRS[name]],dtype=float)
            transverse=1 if name in ("E","W") else 0
            band,ids_band=[],[]
            for offset in OFFSETS:
                point=origin.copy()
                point[transverse]+=offset*Q
                hits=[]
                for j,s in others:
                    assert not (np.abs((point-s.center)@s.rotation)<=s.half+EPS).all()
                    t,_,_=ReferenceRenderer.hit(s,point,vector)
                    d=float(t[0])
                    assert not math.isnan(d) and d>EPS
                    hits.append((IDS[j],d))
                near=min(d for _,d in hits)
                nearest=tuple(obj for obj,d in hits if d==near) if near<=RAY_RANGE else ()
                if nearest:
                    assert (near/Q).is_integer()
                band.append(q(near) if nearest else None)
                ids_band.append(nearest)
            bands.append(tuple(band))
            ids_bands.append(tuple(ids_band))
        distances.append(tuple(bands))
        identities.append(tuple(ids_bands))
    assert wh(w)==before
    return tuple(distances),tuple(identities)


class Own(NamedTuple):
    tick:int
    pv:tuple
    goal:tuple
    rays:tuple
    previous:str


def packets(w,t,goal_a,distances,previous):
    actual=raw(w)
    return tuple(Own(t,actual[i],goal,distances[i],previous[i])
                 for i,goal in enumerate((goal_a,GOAL_B)))


def pv(p):
    return tuple(map(deq,p.pv))


def band(p,d):
    # A receives only its own north band; B receives four fixed own bands.
    assert len(p.rays) in (1,4)
    return p.rays[0 if len(p.rays)==1 and d=="N" else tuple(DIRS).index(d)]


def supported(p,d):
    # Strict four-q selected advance + eight-q half clearance from real rays.
    return all(v is None or deq(v)>12 for v in band(p,d))


def corridor(p):
    # Conditional source covers remaining straight corridor + leading half.
    x,y,*_=pv(p)
    n=p.goal[0]-x+8
    return y==p.goal[1] and 8<=n<=64 and all(v is None or deq(v)>n for v in band(p,"E"))


def at_rest(p):
    return pv(p)[3:]==(0,0,0)


def goal(p):
    return pv(p)[:2]==p.goal and at_rest(p)


def feasible(p,action):
    v=tuple(deq(q(a)) for a in COMMANDS[action])
    return action=="H" or (pv(p)[3:] in ((0,0,0),v) and supported(p,action))


def select_a(p):
    assert p.goal[0]==0 and p.goal[1] in (0,20) and len(p.rays)==1
    x,y,_,vx,vy,vz=pv(p)
    assert x==0 and vx==vz==0 and vy in (0,128) and y<=p.goal[1]
    if y==p.goal[1]:return "H","OWN_GOAL_BRAKE_OR_HOLD"
    if feasible(p,"N"):return "N","OWN_GOAL_NORTH_FRESH_WIDTH"
    return "H","OWN_WIDTH_UNKNOWN"


class Forecast(NamedTuple):
    status:str       # ACTIVE_CONDITIONAL, WITHDRAWN, COMPLETED
    route:str        # DIRECT, SOUTH_DETOUR
    source_tick:int
    target_tick:int
    direction:str    # selected first direction from source


class State(NamedTuple):
    forecast:Forecast|None
    witness:tuple|None   # (actual source_tick, 3-wide blocked band), M only


class Choice(NamedTuple):
    action:str
    reason:str
    event:str         # ISSUE, WITHDRAW, CONTINUE, WAIT, HOLD
    reference:tuple|None  # earlier forecast source/current contradiction or prior full band tick


def target(p,route):
    """Known cardinal path count including actual braking at each segment end."""
    x,y,*_=pv(p)
    assert at_rest(p) and y==GOAL_B[1] and x<GOAL_B[0]
    dx=GOAL_B[0]-x
    assert dx%4==0
    return p.tick+dx//4+1+(0 if route=="DIRECT" else 2*abs(LANE)//4+2)


def next_route(p,route):
    x,y,_,vx,vy,vz=pv(p)
    assert vz==0
    if route=="DIRECT":
        assert y==p.goal[1]
        return "E" if x<p.goal[0] else "H"
    assert route=="SOUTH_DETOUR" and LANE<=y<=p.goal[1] and x<=p.goal[0]
    if x<p.goal[0]:
        if y>LANE:return "S"
        if vy:return "H"
        return "E"
    if vx:return "H"
    if y<p.goal[1]:return "N"
    return "H"


def issue(p,route,d,reason,prior=None):
    assert feasible(p,d) and at_rest(p)
    f=Forecast("ACTIVE_CONDITIONAL",route,p.tick,target(p,route),d)
    return Choice(d,reason,"ISSUE",None if prior is None else (prior,)),State(f,None)


def select_b(p,m,arm):
    """Pure actor. No peer/mirror/world/evaluator/hash or other actor's action."""
    assert type(p) is Own and len(p.rays)==4 and p.goal==GOAL_B and arm in ("M","D")
    assert type(m) is State and (arm=="M" or m.witness is None)
    f=m.forecast
    if f is None:
        if corridor(p) and feasible(p,"E") and at_rest(p):
            return issue(p,"DIRECT","E","MOUNT_DIRECT_CONDITIONAL")
        return Choice("H","NO_INITIAL_QUALIFIED_CORRIDOR","WAIT",None),m
    if f.status=="COMPLETED":
        assert goal(p)
        return Choice("H","OWN_GOAL_HOLD","HOLD",None),m
    if f.status=="ACTIVE_CONDITIONAL":
        a=next_route(p,f.route)
        if not feasible(p,a) or (p.tick>=f.target_tick and not goal(p)):
            why="FRESH_WIDTH_OR_BRAKE_CONTRADICTION" if not feasible(p,a) else "ACTUAL_DEADLINE_MISSED"
            invalid=Forecast("WITHDRAWN",f.route,f.source_tick,f.target_tick,f.direction)
            return Choice("H",why,"WITHDRAW",(f.source_tick,p.tick,a)),State(invalid,None)
        return Choice(a,"OWN_COMMITTED_ROUTE_FRESH_WIDTH","CONTINUE",None),m
    assert f.status=="WITHDRAWN"
    if not at_rest(p):
        return Choice("H","BRAKE_AFTER_WITHDRAWAL","WAIT",None),State(f,None)
    x,y,*_=pv(p)
    if f.route!="DIRECT" or y!=p.goal[1] or x>=p.goal[0]:
        return Choice("H","UNKNOWN_OUTSIDE_ADMITTED_REPLAN_SEAM","WAIT",None),State(f,None)
    if corridor(p) and feasible(p,"E"):
        return issue(p,"DIRECT","E","ACTUAL_FRESH_DIRECT_CORRIDOR",f.source_tick)
    if arm=="D":
        if feasible(p,"S"):
            return issue(p,"SOUTH_DETOUR","S","IMMEDIATE_CURRENT_SAFE_DETOUR",f.source_tick)
        return Choice("H","FALLBACK_WIDTH_UNKNOWN","WAIT",None),m
    evidence=band(p,"E")
    full=all(v is not None and deq(v)<=12 for v in evidence)
    # Partial-but-identical bands are NOT a full-width persistence witness.
    if full and m.witness==(p.tick-1,evidence) and feasible(p,"S"):
        return issue(p,"SOUTH_DETOUR","S","TWO_ADJACENT_ACTUAL_FULL_BLOCKED_BANDS",
                     (f.source_tick,p.tick-1,p.tick))
    new=State(f,(p.tick,evidence) if full else None)
    return Choice("H","WAIT_FRESH_BAND_NO_PERSISTENCE_PROOF","WAIT",None),new


def receipt(m,p):
    f=m.forecast
    # Goal completion is actual fresh own at-rest return, not the prediction.
    if f is not None and f.status=="ACTIVE_CONDITIONAL" and goal(p):
        return State(Forecast("COMPLETED",f.route,f.source_tick,f.target_tick,f.direction),None)
    return m


def equal_except_pv(a,b):
    x,y=val(a),val(b)
    for o,z in zip(x["objects"],y["objects"],strict=True):
        o["position"],o["velocity"]=z["position"],z["velocity"]
    return x==y


def actual_motion(w,req,result,actions):
    distances=[]
    for old,new,a in zip(w.objects,result.objects,actions,strict=True):
        v=COMMANDS[a]
        assert new.velocity==v and new.position==tuple(old.position[j]+v[j]*DT for j in range(3))
        distances.append(sum(abs(deq(q(u))-deq(q(v))) for u,v in zip(old.position[:2],new.position[:2],strict=True)))
    g=swept(w.objects[0],result.objects[0],w.objects[1],result.objects[1])
    assert g>0 and equal_except_pv(req,result)
    return tuple(distances),q(g)


class Trial:
    def __init__(self,case,root,arm):
        self.case,self.root,self.arm=case,root,arm
        self.goal_a=(0,0 if root=="STOP" else 20)
        self.w=make_world()
        self.physics=ReferencePhysics()
        admit(self.w)
        self.d,self.ids=sense(self.w)
        self.p=packets(self.w,0,self.goal_a,self.d,("INIT","INIT"))
        self.m=State(None,None)
        self.t=0
        self.serial=0
        self.travel=[0,0]
        self.min_gap=None
        self.arrival=[None,None]
        self.forecasts=[]
        self.withdrawals=[]
        self.prefix=[self.prefix_key()]
        self.prefix_actions=[]
        self.actual_rays=15
        meta(["MOUNT",case,root,arm,wh(self.w),raw(self.w),self.p,tuple(h(p) for p in self.p),self.ids,self.m])

    def prefix_key(self):
        return (self.p,raw(self.w),wh(self.w),self.ids)

    def step(self):
        t,w,p,m=self.t,self.w,self.p,self.m
        assert t==self.serial==p[0].tick==p[1].tick<HORIZON
        before=wh(w)
        assert p==packets(w,t,self.goal_a,self.d,(p[0].previous,p[1].previous))
        # Both private selections from previous actual committed cut, before any edit or solve.
        ca,ra=select_a(p[0])
        cb,proposed=select_b(p[1],m,self.arm)
        actions=(ca,cb.action)
        assert all(feasible(o,a) for o,a in zip(p,actions,strict=True))
        assert self.w is w and wh(w)==before
        req=w.model_copy(deep=True)
        for o,a in zip(req.objects,actions,strict=True):
            o.motion=[Keyframe(time=0,velocity=COMMANDS[a])]
            o.motion_start=t*DT
        x,y=val(w),val(req)
        for old,new in zip(x["objects"],y["objects"],strict=True):
            old["motion"],old["motion_start"]=new["motion"],new["motion_start"]
        assert x==y and raw(w)==raw(req)
        request=wh(req)
        # Actual sealed precommit: source packet hashes, independent choices,
        # old/proposed forecast and witness, exact current accepted tracks.
        tracks=tuple((t,tuple(q(x) for x in COMMANDS[a])) for a in actions)
        pre=["P",self.case,t,before,request,tuple(h(o) for o in p),(ca,ra),cb,m,proposed,tracks]
        assert size(pre)<=PRE
        reserve(PRE+RET)
        emit(pre,PRE)
        self.serial+=1
        result=self.physics.step(req,t*DT)
        returned=wh(result)
        ds=ids=None
        try:
            admit(result)
            assert result is not w and result is not req and wh(w)==before and wh(req)==request
            travel,gap=actual_motion(w,req,result,actions)
            ds,ids=sense(result)
            fresh=packets(result,t+1,self.goal_a,ds,actions)
            new=receipt(proposed,fresh[1])
            # Own p/v comes from raw binding, goals from mount, source tick
            # and accepted actions are logged; explicit own distance bands and
            # evaluator-only identities kept separately.
            row=["R",self.case,t+1,request,returned,raw(result),ds,ids,tuple(h(o) for o in fresh),
                 new,travel,gap,tuple(goal(o) for o in fresh),actions]
            assert size(row)<=RET and size(pre)+size(row)<=PRE+RET
        except (AssertionError,ValueError,TypeError,IndexError,AttributeError,OverflowError) as exc:
            emit(["INVALID_ACTUAL",self.case,t+1,request,returned,raw(result),ds,ids,str(exc)[:160]],FINAL)
            raise
        emit(row,RET)
        if cb.event=="ISSUE":
            f=proposed.forecast
            assert f is not None and f.source_tick==t and f.status=="ACTIVE_CONDITIONAL"
            self.forecasts.append((f,h(p[1]),cb.reason,cb.reference))
        if cb.event=="WITHDRAW":
            assert m.forecast is not None and m.forecast.status=="ACTIVE_CONDITIONAL"
            self.withdrawals.append((m.forecast.source_tick,t,h(p[1]),cb.reason,cb.reference))
        if t<=4:self.prefix_actions.append((actions,cb,m,proposed))
        self.t+=1
        self.w,self.p,self.d,self.ids,self.m=result,fresh,ds,ids,new
        self.travel=[old+d for old,d in zip(self.travel,travel,strict=True)]
        self.min_gap=deq(gap) if self.min_gap is None else min(self.min_gap,deq(gap))
        self.actual_rays+=15
        for i,o in enumerate(fresh):
            if self.arrival[i] is None and goal(o):self.arrival[i]=self.t
        if self.t<=5:self.prefix.append(self.prefix_key())

    def gate(self):
        p0=self.prefix[0][0][1]
        p3=self.prefix[3][0][1]
        p4=self.prefix[4][0][1]
        p5=self.prefix[5][0][1]
        e4=self.prefix[4][3][1][1]  # B, E band, actual evaluator hit IDs
        afour=tuple(x[0][0] for x in self.prefix_actions[:4])
        bfour=tuple(x[0][1] for x in self.prefix_actions[:4])
        fourth=self.prefix_actions[4]
        f0=self.forecasts[0] if len(self.forecasts)==1 else None
        wd=self.withdrawals[0] if len(self.withdrawals)==1 else None
        ok=(self.t==5 and f0 is not None and f0[0]==Forecast("ACTIVE_CONDITIONAL","DIRECT",0,15,"E")
            and f0[1]==h(p0) and band(p0,"E")==(None,None,None) and corridor(p0)
            and afour==("N",)*4 and bfour==("E",)*4 and supported(p3,"E")
            and pv(p4)==(-20,0,64,128,0,0)
            and band(p4,"E")==(12,None,None) and e4==(("A",),(),())
            and wd is not None and wd[:3]==(0,4,h(p4)) and wd[-1]==(0,4,"E")
            and fourth[0]==("N","H") and fourth[1].event=="WITHDRAW"
            and fourth[3].forecast==Forecast("WITHDRAWN","DIRECT",0,15,"E")
            and p5.previous=="H" and pv(p5)==(-20,0,64,0,0,0))
        return (self.case,ok,h(p0),h(p4),f0,wd)

    def end(self):
        f=self.m.forecast
        verified=(f is not None and f.status=="COMPLETED" and len(self.forecasts)==2
                  and self.arrival[1]==f.target_tick and self.forecasts[-1][0].source_tick==f.source_tick)
        return dict(case=self.case,root=self.root,arm=self.arm,actual_steps=self.serial,
                    actual_rays=self.actual_rays,actual_travel_q=self.travel,min_actual_swept_gap_q=self.min_gap,
                    actual_arrival_ticks=self.arrival,forecasts=self.forecasts,withdrawals=self.withdrawals,
                    final_private_state=self.m,new_forecast_verified=verified,
                    actual_goal_at_rest=[goal(o) for o in self.p],unknown_at_right_censor=not goal(self.p[1]))


def run():
    meta(["LAW","E80","q=1/64; integer n is exact f64 n*q, signed-zero/off-grid f64 hex retained; dt=1/32",
          "world template exact object order A,B; p/v raw in xyz,vxyz; no external modifications",
          "own [tick,pv,goal,rays,previous]; A bands N only; B bands N,E,S,W; offsets -8,0,8; null actual bounded miss; IDs evaluator-only",
          "forecast [status,route,own_source_tick,target_arrival_tick,first_selected_direction]; status conditional-active, withdrawn, completed only from actual receipt",
          "state [forecast, (stationary source_tick,3-wide full-blocked E distance band) or null]; D has no prior-band witness",
          "choice [action,reason,event,reference]; WITHDRAW reference [old_forecast_source_tick,current_contradiction_tick,blocked_direction]",
          "ISSUE has prior forecast source tick and, for M detour, adjacent actual prior/current blocked band tick; mount null",
          "pre [P,case,source_tick,world_sha,request_sha,2own_sha,(Aaction,reason),Bchoice,old_B_state,proposed_B_state,2tracks(tick,velocity_q)]",
          "return [R,case,return_tick,request_sha,returned_sha,raw_pv,own_distance_bands,evaluator_nearest_id_bands,2own_sha,new_B_state,travel_q,actual_swept_gap_q,goal_rest_flags,accepted_actions]",
          "fresh complete own packet reconstructed from return raw p/v, same mount own goals, receipt tick, own bands and accepted prior action; canonical JSON SHA256",
          "strict fresh selected motion width>12q or bounded MISS; actual swept gap after one shared solve; conditional forecasts no peer intent or guarantee",
          "no material, no death, no new need, no unselected hypothetical action. Right-censored horizon32."])
    meta(["WORLD_TEMPLATE",val(make_world())])
    trials=[Trial(i,root,arm) for i,(root,arm) in enumerate((r,a) for r in ("STOP","CROSS") for a in ("M","D"))]
    assert len({id(t.w) for t in trials})==len({id(t.physics) for t in trials})==4
    for _ in range(5):
        for t in trials:t.step()
    all_b_equal=all(all(t.prefix[i][0][1]==trials[0].prefix[i][0][1] for i in range(5)) for t in trials)
    within=all(trials[i].prefix==trials[i+1].prefix for i in (0,2))
    gates=[t.gate() for t in trials]
    gate_ok=all_b_equal and within and all(g[1] for g in gates)
    meta(["PREFIX_GATE",sum(t.serial for t in trials),all_b_equal,within,gate_ok,gates])
    if not gate_ok:stop("INVALID_REAL_PREFIX_OR_WITHDRAWAL_GATE",sum(t.serial for t in trials))
    for _ in range(5,HORIZON):
        for t in trials:t.step()
    ends=[t.end() for t in trials]
    for e in ends:meta(dict(kind="case_end",**e))
    engineering=(gate_ok and all(e["new_forecast_verified"] and len(e["withdrawals"])==1
                                 and all(e["actual_goal_at_rest"]) and e["actual_steps"]==HORIZON
                                 and e["min_actual_swept_gap_q"]>0 for e in ends))
    differences=[]
    for i in (0,2):
        m,d=ends[i]["actual_arrival_ticks"][1],ends[i+1]["actual_arrival_ticks"][1]
        differences.append(None if m is None or d is None else m-d)
    advantage=(engineering and all(d is not None and d<=0 for d in differences)
               and any(d is not None and d<0 for d in differences))
    meta(dict(kind="summary",result="E80_LIVE_ROUTE_WITHDRAWAL_COMPLETE_PENDING_EXTERNAL_AUDIT",
              actual_steps=sum(t.serial for t in trials),actual_owner_actions=2*sum(t.serial for t in trials),
              actual_rays=sum(t.actual_rays for t in trials),actual_invalidations=sum(len(t.withdrawals) for t in trials),
              source_lifecycle_engineering_candidate=engineering,M_minus_D_arrival_ticks=differences,
              strategy_adoption_candidate=advantage,no_general_learning_or_consciousness_claim=True))
