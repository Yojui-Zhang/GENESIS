"""E46 exact six native prefixes then bounded forward-tactile decisions."""
from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
import json
import math
import struct
from typing import NamedTuple

from genesis_lite.config import Settings
from genesis_lite.world.articulated import ArticulatedPhysics
from genesis_lite.world.contracts import Definition, Environment, Keyframe, Object, Part, World
from genesis_lite.world.timeline import Timeline, digest

DT=1/32
AXES={"X":(1.,0.,0.),"Y":(0.,1.,0.)}
GOAL=.025
WIRE=struct.Struct(">6d")
CASES=tuple((root,arm) for root in ("X","Y") for arm in ("C","X","Y"))


def emit(kind,**fields):
    line=json.dumps(dict(kind=kind,**fields),sort_keys=True,separators=(",",":"),
                    ensure_ascii=True,allow_nan=False)
    cap={"initial":6000,"solver_input":1100,"solver_return":1100,
         "commit":1024,"precommit":1024,"edit":3000,"prefix_gate":2048,"summary":2048}.get(kind,1024)
    assert len(line.encode("ascii"))+1<=cap
    print(line,flush=True)


def value(w):
    return w.model_dump(mode="json")


def whash(w):
    return digest(value(w))


def pvs(w):
    return [[o.id,[float(v).hex() for v in o.position],[float(v).hex() for v in o.velocity]]
            for o in w.objects]


def own_wire(w):
    a=w.objects[0]
    assert a.id=="A"
    return WIRE.pack(*a.position,*a.velocity)


def near(x,y):
    return abs(x-y)<=1e-8


def admit(w):
    assert w.version==2 and w.dt==DT and tuple(w.definitions)==("Abox","Bwall")
    assert not w.environment.ground_enabled and w.environment.gravity==(0.,0.,0.)
    assert tuple(o.id for o in w.objects)==("A","B")
    for d in w.definitions.values():
        assert not d.joints and not d.emotion_motors and len(d.parts)==1
        p=d.parts[0]
        assert p.primitive=="box" and p.visible and p.collision and p.joint is p.mesh is p.sdf is None
        assert p.offset==p.rotation==(0.,0.,0.)
    for o in w.objects:
        assert o.mass==1 and o.restitution==0 and o.friction==1
        assert o.agent is None and not o.motors and not o.morph_weights and not o.part_materials
        assert o.rotation==o.angular_velocity==(0.,0.,0.) and o.scale==(1.,1.,1.)
        assert o.position[2]==1 and o.velocity[2]==0
    a,b=w.objects
    assert (a.kind,b.kind)==("Abox","Bwall") and a.dynamic and not b.dynamic
    assert a.drive_acceleration==64 and not b.motion
    assert w.definitions["Abox"].parts[0].half==(.125,.125,.125)
    half=w.definitions["Bwall"].parts[0].half
    assert b.velocity==(0.,0.,0.)
    assert (half,b.position) in (((.125,.5,.125),(.28075,0.,1.)),
                                ((.5,.125,.125),(0.,.28075,1.)))
    assert not a.motion_loop
    if a.motion:
        k,=a.motion
        assert k.time==0 and not k.targets and k.velocity in AXES.values() and a.motion_start==2*DT
    else:
        assert a.motion_start==0


class RawContact(NamedTuple):
    a:str
    b:str
    normal:tuple
    normal_impulse:float
    friction_impulse:float


class OwnContact(NamedTuple):
    outward_normal:tuple
    normal_impulse:float
    friction_impulse_magnitude:float


class Tactile(NamedTuple):
    status:str
    source_tick:int
    returned_tick:int
    contacts:tuple


class PoseHistory(NamedTuple):
    frames:tuple
    accepted:tuple


@dataclass(frozen=True)
class StepCut:
    serial:int
    time:float
    source_digest:str
    returned:World
    returned_digest:str
    contacts:tuple


def captured(contacts):
    out=[]
    for c in contacts:
        assert c.a=="A" and c.b=="B"
        normal=tuple(float(n) for n in c.normal)
        impulse,friction=float(c.normal_impulse),float(c.friction_impulse)
        assert len(normal)==3 and all(math.isfinite(v) for v in (*normal,impulse,friction))
        assert normal in ((-1.,0.,0.),(0.,-1.,0.)) and impulse>0 and friction>=0
        out.append(RawContact(c.a,c.b,normal,impulse,friction))
    assert len(out)<=1
    return tuple(out)


def contacts_data(cs):
    return [c._asdict() for c in cs]


def tactile_data(t):
    if t is None:
        return {"status":"UNAVAILABLE"}
    d=t._asdict()
    d["contacts"]=[v._asdict() for v in t.contacts]
    return d


def equal_except_pv(w,after):
    # All solver outputs must be reconstructible from actual input plus only
    # the recorded positions and velocities; no invisible state updates.
    a,b=value(w),value(after)
    for old,new in zip(a["objects"],b["objects"],strict=True):
        old["position"]=new["position"]
        old["velocity"]=new["velocity"]
    return a==b


class Instrumented(ArticulatedPhysics):
    def __init__(self,case):
        super().__init__(substeps=1,iterations=1)
        self.case=case
        self.serial=0
        self.last=None

    def step(self,w,time):
        admit(w)
        self.serial+=1
        assert self.serial<=3 and time==self.serial*DT
        source=whash(w)
        emit("solver_input",case=self.case,serial=self.serial,time=float(time).hex(),
             digest=source,pv=pvs(w))
        after=super().step(w,time)
        contacts=captured(self.contacts)  # immediately at native return
        target=whash(after)
        self.last=StepCut(self.serial,float(time),source,after,target,contacts)
        emit("solver_return",case=self.case,serial=self.serial,time=float(time).hex(),
             source_digest=source,digest=target,pv=pvs(after),contacts=contacts_data(contacts))
        assert whash(w)==source and equal_except_pv(w,after)
        admit(after)
        return after


def initial_world(root):
    a=Definition(parts=[Part(id="body",primitive="box",half=(.125,.125,.125))])
    half=(.125,.5,.125) if root=="X" else (.5,.125,.125)
    b=Definition(parts=[Part(id="wall",primitive="box",half=half)])
    center=(.28075,0.,1.) if root=="X" else (0.,.28075,1.)
    return World(definitions={"Abox":a,"Bwall":b},objects=[
        Object(id="A",kind="Abox",position=(0.,0.,1.),velocity=(1.,1.,0.),mass=1,
               restitution=0,friction=1,drive_acceleration=64),
        Object(id="B",kind="Bwall",position=center,dynamic=False,mass=1,restitution=0,friction=1),
    ],environment=Environment(ground_enabled=False,gravity=(0.,0.,0.)),dt=DT)


class Trial:
    """Trusted evaluator state, not the data shape available to actor."""
    def __init__(self,root,arm):
        self.case=(root,arm)
        self.p=Instrumented(self.case)
        self.t=Timeline(initial_world(root),self.p,Settings(checkpoint_interval=1,object_budget=2,max_ticks=4))
        admit(self.t.world)
        self.history=PoseHistory((own_wire(self.t.world),),())
        self.tactile=None
        self.tactile_delivered=False
        self.cut2=None
        self.cut2_head=None
        self.selected=None
        emit("initial",case=self.case,head=self.t.head,tick=0,digest=whash(self.t.world),
             world=value(self.t.world),own=self.history.frames[0].hex(),
             accepted=[],goal_forward=GOAL,tactile_status="UNAVAILABLE")

    def forward(self,accepted):
        t,p=self.t,self.p
        old_head,old_tick,old_serial,old_hash=t.head,t.tick,p.serial,whash(t.world)
        assert (accepted=="COAST" and old_tick<2 or accepted in AXES and old_tick==2)
        returned_copy=t.step(1)
        cut=p.last
        valid=(cut is not None and p.serial==old_serial+1==cut.serial and t.head==old_head
               and t.tick==old_tick+1 and cut.time==t.tick*t.world.dt
               and cut.source_digest==old_hash and cut.returned is t.world
               and cut.returned_digest==whash(t.world) and returned_copy is not t.world
               and whash(returned_copy)==cut.returned_digest)
        assert valid
        # First two actual accepted operations are explicitly unforced coasts.
        self.history=PoseHistory(self.history.frames+(own_wire(t.world),),
                                 self.history.accepted+(accepted,))
        own=tuple(OwnContact(c.normal,c.normal_impulse,c.friction_impulse)
                  for c in cut.contacts if c.a=="A")
        sensor=Tactile("POSITIVE_IMPULSE" if own else "NO_POSITIVE_IMPULSE",old_tick,t.tick,own)
        # Evaluation may see all actual sensor records. Only C receives the t2
        # immutable private packet, once, with no world digest or root label.
        delivered=False
        if t.tick==2:
            assert self.cut2 is None and not self.tactile_delivered
            self.cut2=cut
            self.cut2_head=t.head
            if self.case[1]=="C":
                assert p.last is cut and p.serial==cut.serial and cut.returned is t.world
                assert cut.returned_digest==whash(t.world)
                self.tactile=sensor
                self.tactile_delivered=delivered=True
        emit("commit",case=self.case,head=t.head,source_tick=old_tick,tick=t.tick,
             serial=cut.serial,source_digest=cut.source_digest,returned_digest=cut.returned_digest,
             returned_identity=True,own=own_wire(t.world).hex(),accepted=accepted,
             tactile_evaluator=tactile_data(sensor),private_tactile_delivered=delivered,
             source_exact=True)
        return sensor

    def prefix(self):
        s1=self.forward("COAST")
        a=self.t.world.objects[0]
        assert s1.status=="NO_POSITIVE_IMPULSE" and not s1.contacts
        assert all(near(x,y) for x,y in zip((*a.position,*a.velocity),
                                             (DT,DT,1.,1.,1.,0.),strict=True))
        s2=self.forward("COAST")
        a=self.t.world.objects[0]
        expected=(-1.,0.,0.) if self.case[0]=="X" else (0.,-1.,0.)
        assert s2.status=="POSITIVE_IMPULSE"
        c,=s2.contacts
        assert c.outward_normal==expected and near(c.normal_impulse,1+1e-9)
        assert near(c.friction_impulse_magnitude,1+1e-9)
        assert all(near(x,y) for x,y in zip((*a.position,*a.velocity),
                                             (DT,DT,1.,0.,0.,0.),strict=True))
        assert self.history.accepted==("COAST","COAST")

    def live_cut(self):
        c=self.cut2
        return (c is not None and self.t.tick==2 and self.t.head==self.cut2_head
                and self.p.serial==2==c.serial and self.p.last is c
                and c.returned is self.t.world and c.returned_digest==whash(self.t.world)
                and self.history.frames[-1]==own_wire(self.t.world))

    def execute(self,choice):
        assert choice in AXES and self.selected is None and self.live_cut()
        self.selected=choice
        t,p=self.t,self.p
        old_head=t.head
        before=whash(t.world)
        source=self.history.frames[-1]
        emit("precommit",case=self.case,tick=2,head=old_head,solver_serial=p.serial,
             source_digest=before,own_source=source.hex(),choice=choice,
             accepted_prefix=list(self.history.accepted),
             tactile_used=tactile_data(self.tactile) if self.tactile_delivered else None)
        # Exactly the already accepted command changes only A's track/start.
        old=value(t.world)
        edited=t.world.model_copy(deep=True)
        a=edited.objects[0]
        a.motion=[Keyframe(time=0,velocity=AXES[choice])]
        a.motion_start=2*DT
        new=value(edited)
        old["objects"][0]["motion"]=new["objects"][0]["motion"]
        old["objects"][0]["motion_start"]=new["objects"][0]["motion_start"]
        assert old==new
        expected=whash(edited)
        t.edit(edited,"accepted_forward_proposal")
        assert t.tick==2 and t.head!=old_head and p.serial==2 and p.last is self.cut2
        assert whash(t.world)==expected and own_wire(t.world)==source
        assert not self.live_cut()
        e=t.events[t.head]
        assert e.parent==old_head and e.tick==2 and set(e.patch["upsert"])=={"A"}
        emit("edit",case=self.case,tick=2,old_head=old_head,new_head=t.head,
             source_digest=before,edited_digest=expected,solver_serial=p.serial,
             event=e.data(),no_new_observation=True,no_native_step=True,
             prior_tactile_historical=True,own_source=source.hex())
        outcome=self.forward(choice)
        assert t.tick==3 and p.serial==3
        old_px,old_py,*_=WIRE.unpack(source)
        cur=t.world.objects[0]
        signed_delta=(cur.position[0]+cur.position[1])-(old_px+old_py)
        success=signed_delta>=GOAL
        tangent=choice!=self.case[0]
        expected_delta=DT/(1+1e-9) if tangent else 0.
        matched=(near(signed_delta,expected_delta) and
                 (outcome.status=="NO_POSITIVE_IMPULSE" if tangent else
                  outcome.status=="POSITIVE_IMPULSE") and success==tangent)
        emit("outcome",case=self.case,choice=choice,delta_hex=float(signed_delta).hex(),
             success=bool(success),witness=bool(matched),actual_own=own_wire(t.world).hex(),
             tactile_new_to_actor=False)
        assert matched
        return success


def select_tactile(history,packet):
    assert type(history) is PoseHistory and history.accepted==("COAST","COAST")
    assert len(history.frames)==3 and all(type(p) is bytes and len(p)==WIRE.size for p in history.frames)
    assert type(packet) is Tactile and packet.status=="POSITIVE_IMPULSE"
    assert (packet.source_tick,packet.returned_tick)==(1,2)
    c,=packet.contacts
    if c.outward_normal==(-1.,0.,0.):
        return "Y"
    if c.outward_normal==(0.,-1.,0.):
        return "X"
    raise AssertionError("unknown tactile direction")


def select_fixed(history,axis):
    assert type(history) is PoseHistory and len(history.frames)==3
    assert history.accepted==("COAST","COAST") and axis in AXES
    return axis


def run():
    trials=[]
    for root,arm in CASES:
        instance=Trial(root,arm)
        instance.prefix()
        trials.append(instance)
    assert len({id(q.t) for q in trials})==len({id(q.p) for q in trials})==6
    histories=[x.history for x in trials]
    same=all(h==histories[0] for h in histories)
    emit("prefix_gate",instances=6,actual_solver_calls=sum(q.p.serial for q in trials),
         exact_all_raw_own_histories=same,
         reference_frames=[v.hex() for v in histories[0].frames],
         raw_history_digests=[sha256(b"".join(h.frames)).hexdigest() for h in histories],
         accepted=list(histories[0].accepted),no_t3_yet=all(q.selected is None and q.live_cut() for q in trials))
    assert same and all(q.selected is None and q.live_cut() for q in trials)
    results=Counter({"C":0,"X":0,"Y":0})
    for q in trials:
        arm=q.case[1]
        if arm=="C":
            assert q.tactile_delivered
            choice=select_tactile(q.history,q.tactile)
        else:
            assert not q.tactile_delivered and q.tactile is None
            choice=select_fixed(q.history,arm)
        results[arm]+=int(q.execute(choice))
    assert sum(q.p.serial for q in trials)==18
    adoption=results=={"C":2,"X":1,"Y":1}
    emit("summary",result="E46_TACTILE_FORWARD_COMPLETE_PENDING_EXTERNAL_AUDIT",
         actual_solver_calls=18,actual_prefix_calls=12,actual_selected_suffix_calls=6,
         actual_precommits=6,actual_edits=6,roots=2,instances=6,
         C_private_tactile_deliveries=sum(q.tactile_delivered for q in trials),
         counts=dict(results),denominators={"C":2,"X":2,"Y":2},
         exact_own_history_gate=True,tactile_information_useful=bool(adoption),
         same_information_analytic="IDENTICAL_RULE",algorithm_advantage=False,
         learning=False,clearance=False,unchosen_native="NOT_RUN")
    assert adoption
