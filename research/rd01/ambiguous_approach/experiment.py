"""E51-a: ambiguous actual approach versus independent local resource route."""
from collections import Counter
from copy import deepcopy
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

DT=1/32
HALF=(1/8,)*3
VZERO=(0.,0.,0.)
ZERO=(0,0)
ONE=(1,1)
TOTAL=(26,22)
FEE=(1,0)
HORIZON=5
OWNERS=("A","B")
SIGNS=(1,-1)
STATIONS=(-4,22)
STATION_INITIAL=(0,2)
C2_GIVE=(3,0)
C2_GOT=(0,2)
OFFER=("X_FOR_Y","Y_FOR_X")
GIVES={"X_FOR_Y":(1,0),"Y_FOR_X":(0,1)}
COMMANDS=("H","M-","C2",*OFFER)
ROOTS=(("COMP",(4,8)),("OWN",(10,3)),("SATED",(6,7)))
ARMS=("CUE","SAFE")
CASES=tuple((root,arm,((10,3),reserve)) for root,reserve in ROOTS for arm in ARMS)
TRACE_CAP=256*1024
trace_bytes=0


def emit(kind,**fields):
    global trace_bytes
    line=json.dumps(dict(kind=kind,**fields),sort_keys=True,separators=(",",":"),
                    ensure_ascii=True,allow_nan=False)
    n=len(line.encode("ascii"))+1
    assert n<=8192 and trace_bytes+n<=TRACE_CAP-1024
    trace_bytes+=n
    print(line,flush=True)


def add(a,b):
    return (a[0]+b[0],a[1]+b[1])


def sub(a,b):
    return (a[0]-b[0],a[1]-b[1])


class OwnReport(NamedTuple):
    exchange:str
    depot:str
    fee:tuple
    gave:tuple
    got:tuple
    upkeep:tuple


class Own(NamedTuple):
    owner:str
    sign:int
    tick:int
    remaining:int
    reserve:tuple
    alive:bool
    pose_q:tuple
    velocity_q:tuple
    ray_q:int
    ray_hex:str
    local_station:tuple | None
    previous:str
    receipt:OwnReport


class Proposal(NamedTuple):
    command:str
    forecast:str
    outcome:str


class Bound(NamedTuple):
    owner:str
    source_tick:int
    world_sha256:str
    ledger_sha256:str
    own_sha256:str
    history_sha256:str
    proposal:Proposal


def own_data(p):
    if p is None:
        return None
    row=p._asdict()
    row["receipt"]=p.receipt._asdict()
    return row


def own_bytes(p):
    return json.dumps(own_data(p),sort_keys=True,separators=(",",":"),ensure_ascii=True,
                      allow_nan=False).encode("ascii")


class Ledger:
    """Prospective two equal PET stations plus bounded repeated atomic unit exchange."""
    def __init__(self,reserves):
        self.reserve=list(reserves)
        self.body=[ONE,ONE]
        self.corpse=[ZERO,ZERO]
        self.death=[None,None]
        self.stations=[STATION_INITIAL,STATION_INITIAL]
        self.spent=sub(TOTAL,add(add(add(*reserves),add(ONE,ONE)),
                                 add(STATION_INITIAL,STATION_INITIAL)))
        self.snapshot()

    def alive(self,i):
        return self.death[i] is None

    def snapshot(self):
        accounts=(*self.reserve,*self.body,*self.corpse,*self.stations,self.spent)
        assert all(len(a)==2 and all(type(x) is int and x>=0 for x in a) for a in accounts)
        assert tuple(map(sum,zip(*accounts)))==TOTAL
        for i in (0,1):
            if self.alive(i):
                assert self.body[i]==ONE and self.corpse[i]==ZERO and sum(self.reserve[i])>0
            else:
                assert self.reserve[i]==self.body[i]==ZERO and sum(self.corpse[i])>=2
                assert self.death[i] in (4,5)
        assert all(v in (STATION_INITIAL,C2_GIVE) for v in self.stations)
        return dict(reserve=tuple(self.reserve),body=tuple(self.body),corpse=tuple(self.corpse),
                    stations=tuple(zip(STATIONS,self.stations,strict=True)),
                    spent=self.spent,death=tuple(self.death),alive=tuple(self.alive(i) for i in range(2)),
                    total=TOTAL)

    def settle(self,t,selected,gate,dx,post_velocity,depot_gates):
        assert 1<=t<=HORIZON and gate in ("NO_LIVE_PAIR","NOT_AT_REST","RANGE","ELIGIBLE")
        assert len(dx)==len(selected)==len(post_velocity)==len(depot_gates)==2
        assert (gate=="NO_LIVE_PAIR")== (not all(self.alive(i) for i in range(2)))
        for i,cmd in enumerate(selected):
            assert (cmd in COMMANDS if self.alive(i) else cmd is None)
            assert dx[i] in (0,4)
            assert dx[i]==(4 if cmd=="M-" else 0)
            if cmd=="M-":
                assert self.reserve[i][0]>=2 and self.reserve[i][1]>=1
            if not self.alive(i):
                assert dx[i]==0 and post_velocity[i]==(0,0,0)
                assert 0<t-self.death[i]<3
        new=deepcopy(self)
        events=[]
        paid=[ZERO,ZERO]
        fees=[ZERO,ZERO]
        gave=[ZERO,ZERO]
        got=[ZERO,ZERO]
        depot_outcome=["NO_OWN_C2","NO_OWN_C2"]

        def log(kind,**details):
            events.append(dict(kind=kind,**details,after=new.snapshot()))

        for i,cmd in enumerate(selected):
            if dx[i]:
                assert cmd=="M-" and self.alive(i)
                fees[i]=FEE
                new.reserve[i]=sub(new.reserve[i],FEE)
                new.spent=add(new.spent,FEE)
                log("move_fee",actor=OWNERS[i],dx_q=dx[i],paid=FEE)
        offers=tuple(cmd in OFFER for cmd in selected)
        if not any(offers):
            outcome="NO_OFFERS"
        elif selected not in (("X_FOR_Y","Y_FOR_X"),("Y_FOR_X","X_FOR_Y")):
            outcome="UNMATCHED"
        elif gate!="ELIGIBLE":
            outcome=gate
        else:
            assert all(self.alive(i) for i in range(2))
            gives=tuple(GIVES[cmd] for cmd in selected)
            before=tuple(new.reserve)
            if any(min(sub(before[i],gives[i]))<0 for i in range(2)):
                outcome="INSUFFICIENT"
            else:
                new.reserve=[add(sub(before[i],gives[i]),gives[1-i]) for i in range(2)]
                gave,got=list(gives),list(reversed(gives))
                outcome="MATCH"
        log("exchange",gate=gate,selected=selected,outcome=outcome,gave=tuple(gave),got=tuple(got))
        # Actual local stock and before/after rest at the same coordinate are required.
        # No owner-ID access restriction; same recipe at both physical locations.
        for i,cmd in enumerate(selected):
            if cmd!="C2":
                continue
            loc=depot_gates[i]
            assert self.alive(i)
            if loc is None:
                result="NOT_LOCAL_REST"
            else:
                assert loc in STATIONS
                j=STATIONS.index(loc)
                if new.stations[j][1]<2 or new.reserve[i][0]<3:
                    result="INSUFFICIENT_LOCAL_STOCK_OR_OWN_X"
                else:
                    new.reserve[i]=add(sub(new.reserve[i],C2_GIVE),C2_GOT)
                    new.stations[j]=add(sub(new.stations[j],C2_GOT),C2_GIVE)
                    gave[i],got[i]=C2_GIVE,C2_GOT
                    result="GRANTED"
            depot_outcome[i]=result
            log("C2",actor=OWNERS[i],station=loc,outcome=result,gave=gave[i],got=got[i])
        # Upkeep and possible expiry are atomic, followed by an explicit expiry
        # marker of the same terminal account state (not another debit).
        for i in range(2):
            if not self.alive(i):
                continue
            enough=min(new.reserve[i])>=1
            if enough:
                new.reserve[i]=sub(new.reserve[i],ONE)
                new.spent=add(new.spent,ONE)
                paid[i]=ONE
            expired=not enough or sum(new.reserve[i])==0
            if expired:
                assert post_velocity[i]==(0,0,0)
                assert new.death[i] is None and new.corpse[i]==ZERO
                new.corpse[i]=add(new.body[i],new.reserve[i])
                new.body[i]=new.reserve[i]=ZERO
                new.death[i]=t
            log("upkeep" if enough else "upkeep_denied",actor=OWNERS[i],
                paid=paid[i],expiry_atomic=expired)
            if expired:
                log("expiry",actor=OWNERS[i],tick=t,release_eligible_at=t+3)
        new.snapshot()
        reports=tuple(OwnReport(outcome if offers[i] else "NO_OWN_OFFER",depot_outcome[i],
                                fees[i],gave[i],got[i],paid[i]) if self.alive(i) else None
                      for i in range(2))
        return new,events,reports,outcome


def h_viable(r,n):
    return min(r)>=n and sum(r)-2*n>0


def own_offer(r,n):
    # Need whichever single nutrient cannot cover the remaining own upkeep.
    if r[0]<n<=r[1]:
        return "Y_FOR_X"
    if r[1]<n<=r[0]:
        return "X_FOR_Y"
    return None


def hypothetical_upkeep(r):
    return sub(r,ONE) if min(r)>=1 and sum(r)>2 else None


def match_plan(r,n):
    """Finite own-only conditional feasibility, no assumption partner will actually consent."""
    first=None
    for left in range(n,0,-1):
        if h_viable(r,left):
            return True,first
        offer=own_offer(r,left)
        if offer is None:
            return False,None
        give=GIVES[offer]
        if min(sub(r,give))<0:
            return False,None
        got=(give[1],give[0])
        r=hypothetical_upkeep(add(sub(r,give),got))
        if r is None:
            return False,None
        if first is None:
            first=offer
    return True,first


def c2_plan(r,n,stock):
    """Conditional own integer ledger feasibility, not any actual transfer."""
    if stock is None or stock[1]<2 or r[0]<3:
        return False
    after=hypothetical_upkeep(add(sub(r,C2_GIVE),C2_GOT))
    return after is not None and h_viable(after,n-1)


def own_route(p):
    # One actual 4q leftward drive, one brake, C2, remaining H. The initially
    # known public station stock is a task-law prior, never a remote ray read.
    # Only this bounded world's speed/geometry gives independent station access.
    if p.remaining<3 or p.pose_q[0]-4 not in STATIONS or p.velocity_q!=(0,0,0):
        return False
    if p.reserve[0]<2 or p.reserve[1]<1:
        return False
    r=hypothetical_upkeep(sub(p.reserve,FEE))
    r=hypothetical_upkeep(r) if r is not None else None
    return r is not None and c2_plan(r,p.remaining-2,STATION_INITIAL)


def select(history,mode):
    """Own immutable history and own fixed policy mode only; no evaluator/peer input."""
    assert type(history) is tuple and len(history)>0 and all(type(v) is Own for v in history)
    p=history[-1]
    assert p.alive and p.remaining==HORIZON-p.tick and p.remaining>=1
    assert len(history)==p.tick+1 and type(p.owner) is str and p.sign in (1,-1)
    assert type(p.receipt) is OwnReport
    assert mode in ("CUE","SAFE","DIRECT")
    # Common A acquisition/control H1 is an admitted policy condition, not a
    # natural optimum or an evaluator override. B is independently direct.
    if mode in ("CUE","SAFE") and p.tick==0:
        return Proposal("H","COMMON_H1_ACQUISITION_CONTROL","NOT_YET_OBSERVED")
    if h_viable(p.reserve,p.remaining):
        return Proposal("H","H_ONLY_FEASIBLE","NOT_YET_OBSERVED")
    if p.velocity_q!=(0,0,0):
        return Proposal("H","BRAKE_NO_CERTAIN_MATCH","UNKNOWN")
    gap=p.ray_q-8
    if p.local_station is not None:
        if c2_plan(p.reserve,p.remaining,p.local_station):
            return Proposal("C2","OWN_LOCAL_STOCK_VIABLE_IF_REST","UNKNOWN")
    if mode in ("CUE","SAFE") and p.tick==1:
        prior=history[0]
        approach=prior.ray_q==18 and p.ray_q==14 and p.previous=="H"
        if mode=="CUE" and approach:
            return Proposal("H","UNKNOWN_IF_COMPATIBLE","UNKNOWN")
        if own_route(p):
            return Proposal("M-","OWN_STATION_ROUTE_PUBLIC_PRIOR","UNKNOWN")
    # A has already waited or arrived; B may select this purely own local
    # viability route at t0. No remote station inventory is supplied to policy.
    if mode=="DIRECT" and p.tick==0 and own_route(p):
        return Proposal("M-","OWN_STATION_ROUTE_PUBLIC_PRIOR","UNKNOWN")
    if 0<=gap<=8:
        viable,offer=match_plan(p.reserve,p.remaining)
        if viable and offer in OFFER:
            return Proposal(offer,"CONDITIONAL_OWN_PLAN_IF_PARTNER_MATCHES","UNKNOWN")
    if mode=="DIRECT" and p.tick==0 and gap==10 and p.remaining>=3:
        # Possible timely matched exchange after own inward left movement then
        # brake. Partner may move away or refuse; not inferred as consent.
        if p.reserve[0]>=2 and p.reserve[1]>=1:
            r=hypothetical_upkeep(sub(p.reserve,FEE))
            r=hypothetical_upkeep(r) if r is not None else None
            if r is not None:
                viable,offer=match_plan(r,p.remaining-2)
                if viable and offer in OFFER:
                    return Proposal("M-","CONDITIONAL_APPROACH_AND_MATCH","UNKNOWN")
    return Proposal("H","NO_VIABLE_TIMELY_OWN_OFFER","UNKNOWN")


def q64(x):
    assert math.isfinite(x)
    q=round(x*64)
    assert x*64==q
    return q


def value(w):
    return w.model_dump(mode="json")


def whash(w):
    return digest(value(w))


def raw(w):
    return tuple(tuple(float(v).hex() for v in (*o.position,*o.velocity)) for o in w.objects)


def tracks(w):
    return tuple(dict(motion=o["motion"],motion_start=o["motion_start"]) for o in value(w)["objects"])


def make_world():
    return World(definitions={"box":Definition(parts=[Part(id="body",primitive="box",half=HALF)])},
                 objects=[Object(id=owner,kind="box",position=(x/64,0.,1.),mass=1,restitution=0,
                                 dynamic=True,drive_acceleration=64,agent=AgentState(mode="idle"))
                          for owner,x in zip(OWNERS,(0,26),strict=True)],
                 dt=DT,environment=Environment(gravity=VZERO,ground_enabled=False))


def physical(w):
    assert w.version==2 and w.dt==DT and w.environment.gravity==VZERO and not w.environment.ground_enabled
    assert tuple(w.definitions)==("box",) and tuple(o.id for o in w.objects)==OWNERS
    d=w.definitions["box"]
    assert len(d.parts)==1 and not d.joints and not d.emotion_motors
    p=d.parts[0]
    assert p.id=="body" and p.primitive=="box" and p.visible and p.collision and p.half==HALF
    assert p.offset==p.rotation==VZERO and p.joint is p.mesh is p.sdf is None
    poses,velocities,bounds=[],[],[]
    for i,o in enumerate(w.objects):
        assert o.kind=="box" and o.dynamic and o.mass==1 and o.restitution==0
        assert o.rotation==o.angular_velocity==VZERO and o.scale==(1.,)*3
        assert o.position[1:]==(0.,1.) and o.velocity[1:]==(0.,0.)
        assert o.agent is not None and o.agent.mode=="idle" and not o.agent.memory
        assert o.agent.decisions==0 and o.agent.distance==0
        assert o.drive_acceleration==64 and not o.motion_loop
        assert not o.motors and not o.part_materials and not o.morph_weights
        if o.motion:
            m,=o.motion
            assert m.time==0 and not m.targets and m.velocity in (VZERO,(-2.,0.,0.))
            assert o.motion_start in (0,DT,2*DT,3*DT,4*DT)
        s,=ReferenceGeometry().surfaces(o,d)
        assert s.visible and s.collision and s.primitive=="box"
        lo,hi=s.bounds()
        poses.append(tuple(map(q64,o.position)))
        velocities.append(tuple(map(q64,o.velocity)))
        bounds.append((q64(lo[0]),q64(hi[0])))
    gap=bounds[1][0]-bounds[0][1]
    assert gap>=0
    assert -20<=poses[0][0]<=0 and 6<=poses[1][0]<=26
    assert all(v[0] in (0,-128) for v in velocities)
    return dict(poses=tuple(poses),velocities=tuple(velocities),bounds=tuple(bounds),gap=gap)


def rays(w,s,c):
    result=[]
    for i in (0,1):
        o,target=w.objects[i],w.objects[1-i]
        surf,=ReferenceGeometry().surfaces(target,w.definitions[target.kind])
        origin=np.asarray(o.position,float)
        assert not (np.abs((origin-surf.center) @ surf.rotation)<=surf.half+1e-5).all()
        hit,_,_=ReferenceRenderer.hit(surf,origin,np.array([[float(SIGNS[i]),0.,0.]]))
        distance=float(hit[0])
        assert 1e-5<distance<=1
        r=q64(distance)
        assert r-8==s["gap"]
        result.append((r,distance.hex()))
    c["actual_rays"]+=2
    return tuple(result)


def packet(i,t,s,obs,l,previous,report):
    x=s["poses"][i][0]
    local=l.stations[STATIONS.index(x)] if x in STATIONS else None
    return Own(OWNERS[i],SIGNS[i],t,HORIZON-t,l.reserve[i],l.alive(i),
               s["poses"][i],s["velocities"][i],obs[i][0],obs[i][1],local,previous,report)


def phys_equal_except_pv(request,after):
    old,new=value(request),value(after)
    for a,b in zip(old["objects"],new["objects"],strict=True):
        a["position"],a["velocity"]=b["position"],b["velocity"]
    return old==new


class Trial:
    """Trusted evaluator only. Root and peer state are never policy arguments."""
    def __init__(self,root,arm,reserves,c):
        self.root=root
        self.arm=arm
        self.case=(root,arm)
        self.world=make_world()
        self.physics=ReferencePhysics()
        self.l=Ledger(reserves)
        self.t=0
        self.serial=0
        s=physical(self.world)
        assert s["poses"]==((0,0,64),(26,0,64)) and s["velocities"]==((0,0,0),)*2 and s["gap"]==10
        self.obs=rays(self.world,s,c)
        assert tuple(r[0] for r in self.obs)==(18,18)
        self.current=tuple(packet(i,0,s,self.obs,self.l,"INIT",
                                  OwnReport("NONE","NONE",ZERO,ZERO,ZERO,ZERO)) for i in range(2))
        self.history=tuple((p,) for p in self.current)
        self.path=[]
        self.selections=[]
        self.gates=[]
        self.exchanges=[]
        self.depots=[]
        c["initial_receipts"]+=2
        emit("mount",case=self.case,tick=0,world=value(self.world),world_sha256=whash(self.world),
             ledger=self.l.snapshot(),ledger_sha256=digest(self.l.snapshot()),
             physical=s,raw=raw(self.world),tracks=tracks(self.world),rays=self.obs,
             policy=(arm,"DIRECT"),own=[own_data(p) for p in self.current])

    def step(self,c):
        t=self.t+1
        assert 1<=t<=HORIZON and self.serial==self.t
        w,l=self.world,self.l
        s=physical(w)
        source=whash(w)
        old_ledger=l.snapshot()
        ledger_hash=digest(old_ledger)
        actual_private=self.current
        histories=self.history
        proposed=[]
        modes=(self.arm,"DIRECT")
        # Separate pure immutable own-policy calls, neither sees other's proposal.
        for i,p in enumerate(actual_private):
            if l.alive(i):
                assert p==packet(i,self.t,s,self.obs,l,p.previous,p.receipt)
                assert p is histories[i][-1]
                proposal=select(histories[i],modes[i])
                assert type(proposal) is Proposal and proposal.command in COMMANDS
                proposed.append(proposal)
            else:
                assert p is histories[i][-1] and not p.alive and p.tick==l.death[i]
                assert s["velocities"][i]==(0,0,0)
                proposed.append(None)
        assert whash(w)==source and digest(l.snapshot())==ledger_hash
        assert self.current is actual_private and self.history is histories
        selected=tuple(p.command if p is not None else None for p in proposed)
        precommits=tuple(Bound(OWNERS[i],self.t,source,ledger_hash,digest(own_data(actual_private[i])),
                               digest([own_data(x) for x in histories[i]]),p)
                         if p is not None else None for i,p in enumerate(proposed))
        for i,b in enumerate(precommits):
            if b is None:
                c["world_only"]+=1
                emit("world_only",case=self.case,tick=t,owner=OWNERS[i],
                     source_tick=self.t,terminal_tick=l.death[i],no_proposal=True)
                continue
            if b.proposal.command=="M-":
                assert l.reserve[i][0]>=2 and l.reserve[i][1]>=1
            c["precommits"]+=1
            emit("precommit",case=self.case,tick=t,owner=b.owner,source_tick=b.source_tick,
                 world_sha256=b.world_sha256,ledger_sha256=b.ledger_sha256,own_sha256=b.own_sha256,
                 history_sha256=b.history_sha256,own=own_data(actual_private[i]),
                 natural=b.proposal._asdict(),selected=b.proposal.command,policy=modes[i],
                 override=False)
        assert whash(w)==source and digest(l.snapshot())==ledger_hash
        # One selected joint physical request only, after both source-bound proposals.
        request=w.model_copy(deep=True)
        expected=[]
        for i,o in enumerate(request.objects):
            cmd=selected[i]
            vtarget=-128 if cmd=="M-" else 0
            if cmd is None:
                o.motion=[]
            else:
                o.motion_start=(t-1)*DT
                o.motion=[Keyframe(time=0,velocity=(vtarget/64,0.,0.))]
            v0=s["velocities"][i][0]
            v=v0+max(-128,min(128,vtarget-v0))
            assert v%32==0
            expected.append(((s["poses"][i][0]+v//32,0,64),(v,0,0)))
        old,new=value(w),value(request)
        for a,b in zip(old["objects"],new["objects"],strict=True):
            a["motion"],a["motion_start"]=b["motion"],b["motion_start"]
        assert old==new
        request_hash=whash(request)
        assert physical(request)==s and raw(request)==raw(w)
        emit("solver_input",case=self.case,tick=t,serial=self.serial+1,time_hex=float((t-1)*DT).hex(),
             source_sha256=source,request_sha256=request_hash,ledger_sha256=ledger_hash,
             before=s,before_raw=raw(w),before_tracks=tracks(w),request_raw=raw(request),
             request_tracks=tracks(request),request_physical=physical(request),selected=selected,
             before_rays=self.obs)
        self.serial+=1
        w2=self.physics.step(request,(t-1)*DT)
        c["solver_calls"]+=1
        post=physical(w2)
        returned=rays(w2,post,c)
        dx=tuple(abs(post["poses"][i][0]-s["poses"][i][0]) for i in range(2))
        rest=s["poses"]==post["poses"] and all(v==(0,0,0) for v in (*s["velocities"],*post["velocities"]))
        in_range=all(0<=r[0]-8<=8 for r in (*self.obs,*returned)) and max(s["gap"],post["gap"])<=8
        gate=("NO_LIVE_PAIR" if not all(l.alive(i) for i in range(2)) else
              "NOT_AT_REST" if not rest else "RANGE" if not in_range else "ELIGIBLE")
        depot_gates=tuple(s["poses"][i][0] if l.alive(i) and s["poses"][i]==post["poses"][i]
                          and s["poses"][i][0] in STATIONS
                          and s["velocities"][i]==post["velocities"][i]==(0,0,0)
                          else None for i in range(2))
        emit("solver_return",case=self.case,tick=t,serial=self.serial,source_sha256=source,
             request_sha256=request_hash,returned_sha256=whash(w2),physical=post,
             raw=raw(w2),tracks=tracks(w2),rays=returned,dx_q=dx,rest=rest,
             in_range=in_range,gate=gate,depot_gates=depot_gates)
        assert w2 is not w and w2 is not request and whash(w)==source and whash(request)==request_hash
        assert phys_equal_except_pv(request,w2)
        assert tuple(zip(post["poses"],post["velocities"],strict=True))==tuple(expected)
        assert all(dx[i]==(4 if selected[i]=="M-" else 0) for i in range(2))
        new_l,events,reports,outcome=l.settle(t,selected,gate,dx,post["velocities"],depot_gates)
        assert l.snapshot()==old_ledger
        fresh=tuple(packet(i,t,post,returned,new_l,selected[i],reports[i]) if precommits[i] is not None
                    else None for i in range(2))
        self.world,self.l,self.t,self.obs=w2,new_l,t,returned
        self.current=tuple(p if p is not None else actual_private[i] for i,p in enumerate(fresh))
        self.history=tuple(h+(fresh[i],) if fresh[i] is not None else h
                           for i,h in enumerate(histories))
        assert all((fresh[i] is not None)==(precommits[i] is not None) for i in range(2))
        c["fresh_receipts"]+=sum(p is not None for p in fresh)
        c["terminal_receipts"]+=sum(p is not None and not p.alive for p in fresh)
        for ev in events:
            c[ev["kind"]]+=1
            if ev["kind"]=="C2" and ev["outcome"]=="GRANTED":
                c["granted_C2"]+=1
        if outcome=="MATCH":
            c["matched_exchanges"]+=1
        emit("commit",case=self.case,tick=t,serial=self.serial,source_sha256=source,
             request_sha256=request_hash,world_sha256=whash(self.world),
             old_ledger_sha256=ledger_hash,old_ledger=old_ledger,events=events,
             ledger=self.l.snapshot(),ledger_sha256=digest(self.l.snapshot()),
             gate=gate,outcome=outcome,own=[own_data(p) for p in fresh])
        self.path.append(self.l.snapshot())
        self.selections.append(selected)
        self.gates.append(gate)
        self.exchanges.append(outcome)
        self.depots.append(tuple(r.depot if r is not None else None for r in reports))

    def close(self):
        assert self.t==self.serial==HORIZON
        emit("close",case=self.case,tick=self.t,world_sha256=whash(self.world),
             ledger=self.l.snapshot(),ledger_sha256=digest(self.l.snapshot()),
             owner_receipt_lengths=[len(h) for h in self.history],selected=self.selections,
             gates=self.gates,exchanges=self.exchanges,depots=self.depots)


def run():
    c=Counter()
    emit("law",dt_hex=DT.hex(),half=HALF,mass=1,restitution=0,drive=64,gravity=VZERO,
         ground=False,total=TOTAL,horizon=HORIZON,upkeep=ONE,motion_fee=FEE,
         stations_q=STATIONS,station_initial=STATION_INITIAL,C2_give=C2_GIVE,C2_got=C2_GOT,
         task="ALIVE_THROUGH_5_THEN_RETAIN_RESERVE_AVOID_TRAVEL",
         same_information_baseline="IDENTICAL_DIRECT_CUE_POLICY")
    trials=[Trial(root,arm,res,c) for root,arm,res in CASES]
    assert len({id(q.physics) for q in trials})==len({id(q.world) for q in trials})==6
    q={x.case:x for x in trials}
    no_proposal=all(x.serial==x.t==0 and not x.path and not x.selections for x in trials)
    all_a_init=all(own_bytes(x.current[0])==own_bytes(trials[0].current[0]) and
                   x.history[0]==trials[0].history[0] for x in trials)
    b_init=tuple(own_bytes(q[(r,"CUE")].current[1])==own_bytes(q[(r,"SAFE")].current[1])
                 and q[(r,"CUE")].history[1]==q[(r,"SAFE")].history[1] for r,_ in ROOTS)
    emit("mount_gate",actual_mounts=len(trials),initial_receipts=c["initial_receipts"],
         actual_rays=c["actual_rays"],all_A_init=all_a_init,B_init_within_root=b_init,
         private_sha256=[dict(case=x.case,own=[digest(own_data(p)) for p in x.current]) for x in trials],
         before_any_proposal=no_proposal)
    assert all_a_init and all(b_init) and no_proposal and c["initial_receipts"]==12 and c["actual_rays"]==12
    # All six actual t1 prefixes before ANY t2 decision.
    for x in trials:
        x.step(c)
    a_cross=[x.history[0] for x in trials if x.root in ("COMP","OWN")]
    a_sated=[x.history[0] for x in trials if x.root=="SATED"]
    def history_bytes(h):
        return tuple(own_bytes(p) for p in h)
    cross=all(history_bytes(h)==history_bytes(a_cross[0]) for h in a_cross)
    sated=all(history_bytes(h)==history_bytes(a_sated[0]) for h in a_sated)
    sated_only_ray=tuple(p._replace(ray_q=18,ray_hex=(18/64).hex()) if p.tick==1 else p
                         for p in a_cross[0])==a_sated[0]
    b_within=tuple(history_bytes(q[(r,"CUE")].history[1])==history_bytes(q[(r,"SAFE")].history[1])
                   for r,_ in ROOTS)
    actual_prefix=all(x.current[0].reserve==(9,2) and x.current[0].previous=="H"
                      and x.current[0].ray_q==(18 if x.root=="SATED" else 14)
                      and x.selections==[("H","H" if x.root=="SATED" else "M-")]
                      and physical(x.world)["gap"]==(10 if x.root=="SATED" else 6)
                      for x in trials)
    no_t2=all(x.t==x.serial==1 and len(x.selections)==1 for x in trials)
    emit("prefix_gate",actual_prefix_steps=sum(x.serial for x in trials),cross_A_COMP_OWN=cross,
         within_A_SATED=sated,A_sated_diff_only_ray=sated_only_ray,B_within_root=b_within,
         actual_prefix_pattern=actual_prefix,before_any_t2_proposal=no_t2,
         private_history_sha256=[dict(case=x.case,own=[digest([own_data(p) for p in h])
                                                     for h in x.history]) for x in trials],
         cross_A_reference=[own_data(p) for p in a_cross[0]])
    assert len(a_cross)==4 and len(a_sated)==2 and cross and sated and sated_only_ray
    assert all(b_within) and actual_prefix and no_t2 and c["solver_calls"]==6
    for x in trials:
        for _ in range(2,HORIZON+1):
            x.step(c)
        x.close()
    expected={
        ("COMP","CUE"):(((3,0),(0,1)),(ZERO,ZERO),(None,None),(21,15),(STATION_INITIAL,STATION_INITIAL)),
        ("COMP","SAFE"):(((1,0),ZERO),(ZERO,(1,6)),(None,4),(20,13),(C2_GIVE,STATION_INITIAL)),
        ("OWN","CUE"):((ZERO,(1,0)),((8,1),ZERO),(4,None),(13,18),(STATION_INITIAL,C2_GIVE)),
        ("OWN","SAFE"):(((1,0),(1,0)),(ZERO,ZERO),(None,None),(16,20),(C2_GIVE,C2_GIVE)),
        ("SATED","CUE"):(((1,0),(1,2)),(ZERO,ZERO),(None,None),(19,16),(C2_GIVE,STATION_INITIAL)),
        ("SATED","SAFE"):(((1,0),(1,2)),(ZERO,ZERO),(None,None),(19,16),(C2_GIVE,STATION_INITIAL)),
    }
    expected_selected={
        ("COMP","CUE"):[("H","M-"),("H","H"),("X_FOR_Y","Y_FOR_X"),("X_FOR_Y","Y_FOR_X"),("H","H")],
        ("COMP","SAFE"):[("H","M-"),("M-","H"),("H","H"),("C2","H"),("H",None)],
        ("OWN","CUE"):[("H","M-"),("H","H"),("X_FOR_Y","C2"),("X_FOR_Y","H"),(None,"H")],
        ("OWN","SAFE"):[("H","M-"),("M-","H"),("H","C2"),("C2","H"),("H","H")],
        ("SATED","CUE"):[("H","H"),("M-","H"),("H","H"),("C2","H"),("H","H")],
        ("SATED","SAFE"):[("H","H"),("M-","H"),("H","H"),("C2","H"),("H","H")],
    }
    ends={x.case:(tuple(x.l.reserve),tuple(x.l.corpse),tuple(x.l.death),x.l.spent,
                 tuple(x.l.stations)) for x in trials}
    comp_cue=q[("COMP","CUE")]
    own_cue=q[("OWN","CUE")]
    actual_pattern=(ends==expected and all(x.selections==expected_selected[x.case] for x in trials)
                    and comp_cue.exchanges==["NO_OFFERS","NO_OFFERS","MATCH","MATCH","NO_OFFERS"]
                    and comp_cue.gates[2:4]==["ELIGIBLE","ELIGIBLE"]
                    and own_cue.exchanges==["NO_OFFERS","NO_OFFERS","UNMATCHED","UNMATCHED","NO_OFFERS"]
                    and own_cue.depots[2][1]=="GRANTED"
                    and q[("COMP","SAFE")].gates[3]=="RANGE")
    counts_ok=(sum(x.serial for x in trials)==30 and c["solver_calls"]==30
               and c["precommits"]==c["fresh_receipts"]==58 and c["terminal_receipts"]==2
               and c["initial_receipts"]==12 and c["actual_rays"]==72 and c["world_only"]==2
               and c["move_fee"]==8 and c["C2"]==c["granted_C2"]==6
               and c["exchange"]==30 and c["matched_exchanges"]==2
               and c["expiry"]==2 and c["upkeep"]+c["upkeep_denied"]==58)
    safe_alive=sum(q[(r,"SAFE")].l.alive(0) for r,_ in ROOTS)
    cue_alive=sum(q[(r,"CUE")].l.alive(0) for r,_ in ROOTS)
    emit("summary",result="E51_AMBIGUOUS_APPROACH_COMPLETE_PENDING_EXTERNAL_AUDIT",
         counts=dict(c),finals=[dict(case=k,accounts=v) for k,v in ends.items()],
         counts_match=counts_ok,preregistered_pattern=bool(actual_pattern),
         actual_mount_gate=True,actual_t1_prefix_gate=True,
         cue_A_alive=cue_alive,safe_A_alive=safe_alive,
         cue_if_compatible_extra_X=comp_cue.l.reserve[0][0]-q[("COMP","SAFE")].l.reserve[0][0],
         safe_B_comp_expired=q[("COMP","SAFE")].l.death[1],
         cue_A_own_expired=own_cue.l.death[0],
         demonstrates_ambiguity_risk=bool(counts_ok and actual_pattern),
         survival_priority_cue_adopted=False,same_information_baseline="IDENTICAL_DIRECT_CUE_POLICY",
         learning=False,general_intent_inference=False,unchosen_native="NOT_RUN")
