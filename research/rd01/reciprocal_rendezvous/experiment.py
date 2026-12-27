"""E49 prospective finite reciprocal rendezvous; private policy, actual physics, closed ledger."""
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
HORIZON=4
OWNERS=("A","B")
SIGNS=(1,-1)
OFFER=("X_FOR_Y","Y_FOR_X")
GIVES={"X_FOR_Y":(1,0),"Y_FOR_X":(0,1)}
COMMANDS=("H","M",*OFFER)
ROOTS=(
    ("BOTH",((8,2),(3,7))),
    ("A_NEED",((8,2),(6,7))),
    ("B_NEED",((8,5),(3,7))),
    ("SATED",((8,5),(6,7))),
    ("A_ONLY_MAX",((8,2),(3,7))),
    ("B_ONLY_FEASIBLE",((8,2),(3,7))),
)
# Only evaluator diagnostic actual selected constraints, not actor policy inputs.
DIAGNOSTICS={
    "A_ONLY_MAX":{1:("M","H"),2:("M","H"),3:("X_FOR_Y","Y_FOR_X")},
    "B_ONLY_FEASIBLE":{1:("H","M"),2:("H","H"),3:("X_FOR_Y","Y_FOR_X")},
}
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
    outcome:str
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
    natural:Proposal
    selected:str
    diagnostic:bool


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
    """New prospective research-only MRT unit exchange + symmetric actual M fee."""
    def __init__(self,reserves):
        self.reserve=list(reserves)
        self.body=[ONE,ONE]
        self.corpse=[ZERO,ZERO]
        self.death=[None,None]
        self.spent=sub(TOTAL,add(add(*reserves),add(ONE,ONE)))
        self.snapshot()

    def alive(self,i):
        return self.death[i] is None

    def snapshot(self):
        accounts=(*self.reserve,*self.body,*self.corpse,self.spent)
        assert all(len(a)==2 and all(type(x) is int and x>=0 for x in a) for a in accounts)
        assert tuple(map(sum,zip(*accounts)))==TOTAL
        for i in (0,1):
            if self.alive(i):
                assert self.body[i]==ONE and self.corpse[i]==ZERO and sum(self.reserve[i])>0
            else:
                assert self.reserve[i]==self.body[i]==ZERO and sum(self.corpse[i])>=2
                assert self.death[i] in (3,4)
        return dict(reserve=tuple(self.reserve),body=tuple(self.body),corpse=tuple(self.corpse),
                    spent=self.spent,death=tuple(self.death),alive=tuple(self.alive(i) for i in range(2)),
                    total=TOTAL)

    def settle(self,t,selected,gate,dx,post_velocity):
        assert 1<=t<=HORIZON and gate in ("NO_LIVE_PAIR","NOT_AT_REST","RANGE","ELIGIBLE")
        assert len(dx)==len(selected)==len(post_velocity)==2
        assert (gate=="NO_LIVE_PAIR")== (not all(self.alive(i) for i in range(2)))
        for i,cmd in enumerate(selected):
            assert (cmd in COMMANDS if self.alive(i) else cmd is None)
            assert dx[i] in (0,4)
            assert dx[i]==(4 if cmd=="M" else 0)
            if cmd=="M":
                # No selected M may spend its fee and leave this upkeep unaffordable.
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

        def log(kind,**details):
            events.append(dict(kind=kind,**details,after=new.snapshot()))

        # Actual nonzero own travel is the only movement debit.
        for i,cmd in enumerate(selected):
            if dx[i]:
                assert cmd=="M" and self.alive(i)
                fees[i]=FEE
                new.reserve[i]=sub(new.reserve[i],FEE)
                new.spent=add(new.spent,FEE)
                log("move_fee",actor=OWNERS[i],dx_q=dx[i],paid=FEE)
        # Exactly simultaneous complementary UNIT exchange, no loan/capacity or partial update.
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
        # Maintenance + any resulting expiry is an atomic state transition for each live owner.
        # Its explicit expiry receipt repeats that final snapshot, not an additional debit.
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
        reports=tuple(OwnReport(outcome if offers[i] else "NO_OWN_OFFER",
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


def select(p):
    """No root/arm, other owner's state/proposal, world, or evaluator ledger argument."""
    assert type(p) is Own and p.alive and p.remaining==HORIZON-p.tick and p.remaining>=1
    assert p.owner in OWNERS and p.sign==SIGNS[OWNERS.index(p.owner)]
    assert type(p.receipt) is OwnReport
    if h_viable(p.reserve,p.remaining):
        return Proposal("H","H_ONLY_FEASIBLE","NOT_YET_OBSERVED")
    if p.velocity_q!=(0,0,0):
        return Proposal("H","BRAKE_NO_CERTAIN_MATCH","UNKNOWN")
    gap=p.ray_q-8
    if 0<=gap<=8:
        viable,offer=match_plan(p.reserve,p.remaining)
        if viable and offer in OFFER:
            return Proposal(offer,"CONDITIONAL_OWN_PLAN_IF_PARTNER_MATCHES","UNKNOWN")
    if p.tick==0 and gap==14 and p.remaining>=3:
        # Own M then H, followed by only conditional complementary one-unit offers.
        if p.reserve[0]>=2 and p.reserve[1]>=1:
            r=hypothetical_upkeep(sub(p.reserve,FEE))
            r=hypothetical_upkeep(r) if r is not None else None
            if r is not None:
                viable,offer=match_plan(r,p.remaining-2)
                if viable and offer in OFFER:
                    return Proposal("M","CONDITIONAL_PEER_APPROACH_AND_MATCH","UNKNOWN")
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
                          for owner,x in zip(OWNERS,(0,30),strict=True)],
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
            assert m.time==0 and not m.targets and m.velocity in (VZERO,(2.*SIGNS[i],0.,0.))
            assert o.motion_start in (0,DT,2*DT,3*DT)
        s,=ReferenceGeometry().surfaces(o,d)
        assert s.visible and s.collision and s.primitive=="box"
        lo,hi=s.bounds()
        poses.append(tuple(map(q64,o.position)))
        velocities.append(tuple(map(q64,o.velocity)))
        bounds.append((q64(lo[0]),q64(hi[0])))
    gap=bounds[1][0]-bounds[0][1]
    assert gap>=0
    assert poses[0][0]>=0 and poses[1][0]<=30
    assert velocities[0][0] in (0,128) and velocities[1][0] in (0,-128)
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
    return Own(OWNERS[i],SIGNS[i],t,HORIZON-t,l.reserve[i],l.alive(i),
               s["poses"][i],s["velocities"][i],obs[i][0],obs[i][1],previous,report)


def phys_equal_except_pv(request,after):
    old,new=value(request),value(after)
    for a,b in zip(old["objects"],new["objects"],strict=True):
        a["position"],a["velocity"]=b["position"],b["velocity"]
    return old==new


class Trial:
    """Trusted evaluator only. Each pure actor call receives only one immutable Own."""
    def __init__(self,root,reserves,c):
        self.root=root
        self.world=make_world()
        self.physics=ReferencePhysics()
        self.l=Ledger(reserves)
        self.t=0
        self.serial=0
        s=physical(self.world)
        assert s["poses"]==((0,0,64),(30,0,64)) and s["velocities"]==((0,0,0),)*2 and s["gap"]==14
        self.obs=rays(self.world,s,c)
        assert tuple(r[0] for r in self.obs)==(22,22)
        self.current=tuple(packet(i,0,s,self.obs,self.l,"INIT",OwnReport("NONE",ZERO,ZERO,ZERO,ZERO))
                           for i in range(2))
        self.history=tuple((p,) for p in self.current)
        self.path=[]
        self.selections=[]
        self.gates=[]
        self.exchanges=[]
        c["initial_receipts"]+=2
        emit("mount",root=root,tick=0,world=value(self.world),world_sha256=whash(self.world),
             ledger=self.l.snapshot(),ledger_sha256=digest(self.l.snapshot()),
             physical=s,raw=raw(self.world),tracks=tracks(self.world),rays=self.obs,
             own=[own_data(p) for p in self.current])

    def step(self,c):
        t=self.t+1
        assert 1<=t<=HORIZON and self.serial==self.t
        w,l=self.world,self.l
        s=physical(w)
        source=whash(w)
        old_ledger=l.snapshot()
        ledger_hash=digest(old_ledger)
        actual_private=self.current
        natural=[]
        constraints=DIAGNOSTICS.get(self.root,{}).get(t)
        # Separate immutable actor outputs. No request/physics/ledger commit
        # happens until both have been collected and source-bound below.
        for i,p in enumerate(actual_private):
            if l.alive(i):
                assert p==packet(i,self.t,s,self.obs,l,p.previous,p.receipt)
                assert p is self.history[i][-1]
                proposal=select(p)
                assert type(proposal) is Proposal and proposal.command in COMMANDS
                natural.append(proposal)
            else:
                assert p is self.history[i][-1] and not p.alive and p.tick==l.death[i]
                assert s["velocities"][i]==(0,0,0)
                natural.append(None)
        assert whash(w)==source and digest(l.snapshot())==ledger_hash and self.current is actual_private
        selected=tuple(None if p is None else (constraints[i] if constraints is not None else p.command)
                       for i,p in enumerate(natural))
        precommits=tuple(Bound(OWNERS[i],self.t,source,ledger_hash,digest(own_data(actual_private[i])),
                               p,selected[i],constraints is not None) if p is not None else None
                         for i,p in enumerate(natural))
        for i,b in enumerate(precommits):
            if b is None:
                emit("world_only",root=self.root,tick=t,owner=OWNERS[i],
                     source_tick=self.t,terminal_tick=l.death[i],no_proposal=True)
                continue
            assert b.selected in COMMANDS
            if b.selected=="M":
                assert l.reserve[i][0]>=2 and l.reserve[i][1]>=1
            c["precommits"]+=1
            emit("precommit",root=self.root,tick=t,owner=b.owner,source_tick=b.source_tick,
                 world_sha256=b.world_sha256,ledger_sha256=b.ledger_sha256,own_sha256=b.own_sha256,
                 own=own_data(actual_private[i]),natural=b.natural._asdict(),
                 selected=b.selected,diagnostic=b.diagnostic,
                 override=b.natural.command!=b.selected)
        assert whash(w)==source and digest(l.snapshot())==ledger_hash
        # One combined request built from both already immutable commitments.
        request=w.model_copy(deep=True)
        expected=[]
        for i,o in enumerate(request.objects):
            cmd=selected[i]
            vtarget=SIGNS[i]*128 if cmd=="M" else 0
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
        # Record source and exact joint request before the actual native call.
        emit("solver_input",root=self.root,tick=t,serial=self.serial+1,time_hex=float((t-1)*DT).hex(),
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
        emit("solver_return",root=self.root,tick=t,serial=self.serial,source_sha256=source,
             request_sha256=request_hash,returned_sha256=whash(w2),physical=post,
             raw=raw(w2),tracks=tracks(w2),rays=returned,dx_q=dx,rest=rest,
             in_range=in_range,gate=gate)
        assert w2 is not w and w2 is not request and whash(w)==source and whash(request)==request_hash
        assert phys_equal_except_pv(request,w2)
        assert tuple(zip(post["poses"],post["velocities"],strict=True))==tuple(expected)
        assert all(dx[i]==(4 if selected[i]=="M" else 0) for i in range(2))
        new_l,events,reports,outcome=l.settle(t,selected,gate,dx,post["velocities"])
        assert l.snapshot()==old_ledger
        fresh=tuple(packet(i,t,post,returned,new_l,selected[i],reports[i]) if precommits[i] is not None
                    else None for i in range(2))
        # Atomic evaluator world/ledger commit, then exactly one fresh own receipt
        # per pre-existing live owner, including its terminal expiry.
        self.world,self.l,self.t,self.obs=w2,new_l,t,returned
        self.current=tuple(p if p is not None else actual_private[i] for i,p in enumerate(fresh))
        self.history=tuple(h+(fresh[i],) if fresh[i] is not None else h
                           for i,h in enumerate(self.history))
        assert all((fresh[i] is not None)==(precommits[i] is not None) for i in range(2))
        c["fresh_receipts"]+=sum(p is not None for p in fresh)
        c["terminal_receipts"]+=sum(p is not None and not p.alive for p in fresh)
        for ev in events:
            c[ev["kind"]]+=1
        if outcome=="MATCH":
            c["matched_exchanges"]+=1
        if constraints is not None and t==3:
            c["diagnostic_offer_gates"]+=1
        emit("commit",root=self.root,tick=t,serial=self.serial,source_sha256=source,
             request_sha256=request_hash,world_sha256=whash(self.world),
             old_ledger_sha256=ledger_hash,old_ledger=old_ledger,events=events,
             ledger=self.l.snapshot(),ledger_sha256=digest(self.l.snapshot()),
             gate=gate,outcome=outcome,own=[own_data(p) for p in fresh])
        self.path.append(self.l.snapshot())
        self.selections.append(selected)
        self.gates.append(gate)
        self.exchanges.append(outcome)

    def close(self):
        assert self.t==self.serial==HORIZON
        emit("close",root=self.root,tick=self.t,world_sha256=whash(self.world),
             ledger=self.l.snapshot(),ledger_sha256=digest(self.l.snapshot()),
             owner_receipt_lengths=[len(h) for h in self.history],selected=self.selections,
             gates=self.gates,exchanges=self.exchanges)


def run():
    c=Counter()
    emit("law",dt_hex=DT.hex(),half=HALF,mass=1,restitution=0,drive=64,gravity=VZERO,
         ground=False,total=TOTAL,horizon=HORIZON,upkeep=ONE,motion_fee=FEE,
         task="ALIVE_THROUGH_4_AND_MINIMIZE_AVOIDABLE_MOTION",
         same_information_baseline="IDENTICAL_DIRECT_POLICY")
    trials=[Trial(root,res,c) for root,res in ROOTS]
    assert len({id(q.physics) for q in trials})==len({id(q.world) for q in trials})==6
    q={x.root:x for x in trials}
    a_needy=("BOTH","A_NEED","A_ONLY_MAX","B_ONLY_FEASIBLE")
    b_needy=("BOTH","B_NEED","A_ONLY_MAX","B_ONLY_FEASIBLE")
    a_sated=("B_NEED","SATED")
    b_sated=("A_NEED","SATED")
    groups=((0,a_needy),(1,b_needy),(0,a_sated),(1,b_sated))
    equalities=tuple(all(own_bytes(q[r].current[i])==own_bytes(q[rs[0]].current[i])
                         and q[r].history[i]==q[rs[0]].history[i] for r in rs)
                     for i,rs in groups)
    no_proposal=all(x.serial==x.t==0 and len(x.path)==0 and len(x.selections)==0 for x in trials)
    emit("mount_gate",actual_mounts=len(trials),initial_receipts=c["initial_receipts"],
         actual_rays=c["actual_rays"],equalities=equalities,
         groups=[dict(owner=OWNERS[i],roots=rs) for i,rs in groups],
         private_sha256=[dict(root=x.root,own=[digest(own_data(p)) for p in x.current]) for x in trials],
         before_any_proposal=no_proposal)
    assert all(equalities) and no_proposal and c["initial_receipts"]==12 and c["actual_rays"]==12
    # Six actual independent worlds, four physical ticks each even if all owners died.
    for x in trials:
        for _ in range(HORIZON):
            x.step(c)
        x.close()
    # All actual valid outcomes are retained before judging the declared pattern.
    expected={
        "BOTH":(((1,0),(0,1)),((0,0),(0,0)),(None,None),(23,19)),
        "A_NEED":(((0,0),(2,3)),((6,1),(0,0)),(3,None),(17,17)),
        "B_NEED":(((4,1),(0,0)),((0,0),(1,6)),(None,3),(20,14)),
        "SATED":(((4,1),(2,3)),((0,0),(0,0)),(None,None),(18,16)),
        "A_ONLY_MAX":((ZERO,ZERO),((5,1),(1,5)),(3,4),(20,16)),
        "B_ONLY_FEASIBLE":((ZERO,ZERO),((7,1),(1,6)),(3,3),(18,15)),
    }
    expected_selected={
        "BOTH":[("M","M"),("H","H"),("X_FOR_Y","Y_FOR_X"),("X_FOR_Y","Y_FOR_X")],
        "A_NEED":[("M","H"),("H","H"),("H","H"),(None,"H")],
        "B_NEED":[("H","M"),("H","H"),("H","H"),("H",None)],
        "SATED":[("H","H")]*4,
        "A_ONLY_MAX":[("M","H"),("M","H"),("X_FOR_Y","Y_FOR_X"),(None,"Y_FOR_X")],
        "B_ONLY_FEASIBLE":[("H","M"),("H","H"),("X_FOR_Y","Y_FOR_X"),(None,None)],
    }
    ends={x.root:(tuple(x.l.reserve),tuple(x.l.corpse),tuple(x.l.death),x.l.spent) for x in trials}
    both=q["BOTH"]
    actual_pattern=(ends==expected and all(x.selections==expected_selected[x.root] for x in trials)
                    and [p["reserve"] for p in both.path]==[((6,1),(1,6)),((5,0),(0,5)),
                                                          ((3,0),(0,3)),((1,0),(0,1))]
                    and both.exchanges==["NO_OFFERS","NO_OFFERS","MATCH","MATCH"]
                    and q["A_ONLY_MAX"].gates[2]=="NOT_AT_REST"
                    and q["A_ONLY_MAX"].exchanges[2]=="NOT_AT_REST"
                    and q["A_ONLY_MAX"].gates[3]=="NO_LIVE_PAIR"
                    and q["A_ONLY_MAX"].exchanges[3]=="UNMATCHED"
                    and q["B_ONLY_FEASIBLE"].gates[2]=="RANGE"
                    and q["B_ONLY_FEASIBLE"].exchanges[2]=="RANGE"
                    and q["B_ONLY_FEASIBLE"].gates[3]=="NO_LIVE_PAIR")
    counts_ok=(sum(x.serial for x in trials)==24 and c["solver_calls"]==24
               and c["precommits"]==c["fresh_receipts"]==43 and c["terminal_receipts"]==6
               and c["initial_receipts"]==12 and c["actual_rays"]==60 and c["move_fee"]==7
               and c["exchange"]==24 and c["matched_exchanges"]==2 and c["diagnostic_offer_gates"]==2
               and c["expiry"]==6 and c["upkeep"]+c["upkeep_denied"]==43)
    emit("summary",result="E49_RECIPROCAL_RENDEZVOUS_COMPLETE_PENDING_EXTERNAL_AUDIT",
         counts=dict(c),finals=ends,counts_match=counts_ok,preregistered_pattern=bool(actual_pattern),
         actual_mount_gate=True,conditional_joint_rendezvous_useful=bool(counts_ok and actual_pattern),
         same_information_baseline="IDENTICAL_DIRECT_POLICY",
         unilateral_harm_B_actual_expiry3=(q["B_NEED"].l.death[1]==3),
         h_only_B_expiry4="PAPER_COUNTERFACTUAL_NOT_RUN",
         learning=False,general_social_strategy=False,unchosen_native="NOT_RUN")
