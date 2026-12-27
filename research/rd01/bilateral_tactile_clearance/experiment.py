"""E48 native bilateral contact; evaluator and private selectors are separate."""
from collections import Counter
from dataclasses import dataclass
import json
import math
import struct
from typing import NamedTuple

from genesis_lite.config import Settings
from genesis_lite.world.articulated import ArticulatedPhysics
from genesis_lite.world.contracts import Definition, Environment, Keyframe, Object, Part, World
from genesis_lite.world.timeline import Timeline, digest

DT=1/32
D=.31201171875
E=-.15625
DELTA=.46826171875
HALF=(.125,.125,.125)
GOAL=.025
WIRE=struct.Struct(">6d")
CASES=tuple((r,a) for r in ("X0","Y","X1") for a in ("T","A","B","N"))
OWNERS=("A","B")
AXES={"+X":(1.,0.,0.),"+Y":(0.,1.,0.),"-X":(-1.,0.,0.),"-Y":(0.,-1.,0.)}
SIGNS=(1,-1)
MENUS=(("+X","+Y"),("-X","-Y"))
BODY=("cube",HALF,1.,0.,1.,64.)
TRACE_CAP=256*1024
trace_bytes=0


def emit(kind,**fields):
    global trace_bytes
    line=json.dumps(dict(kind=kind,**fields),sort_keys=True,separators=(",",":"),
                    ensure_ascii=True,allow_nan=False)
    n=len(line.encode("ascii"))+1
    cap={"initial":8192,"solver_input":1600,"solver_return":1600,"commit":2600,
         "precommit":1600,"edit":8192,"prefix_gate":8192,"summary":4096,
         "outcome":1600}.get(kind,1024)
    assert n<=cap and trace_bytes+n<=TRACE_CAP-1024
    trace_bytes+=n
    print(line,flush=True)


def value(w):
    return w.model_dump(mode="json")


def whash(w):
    return digest(value(w))


def pvs(w):
    return [[o.id,[float(v).hex() for v in o.position],[float(v).hex() for v in o.velocity]]
            for o in w.objects]


def own_wire(w,i):
    o=w.objects[i]
    assert o.id==OWNERS[i]
    return WIRE.pack(*o.position,*o.velocity)


def near(x,y):
    return abs(x-y)<=1e-8


def admit(w):
    assert w.version==2 and w.dt==DT and tuple(w.definitions)==("cube",)
    assert not w.environment.ground_enabled and w.environment.gravity==(0.,0.,0.)
    assert tuple(o.id for o in w.objects)==OWNERS
    d=w.definitions["cube"]
    assert not d.joints and not d.emotion_motors and len(d.parts)==1
    p=d.parts[0]
    assert p.primitive=="box" and p.visible and p.collision and p.joint is p.mesh is p.sdf is None
    assert p.offset==p.rotation==(0.,0.,0.) and p.half==HALF
    for i,o in enumerate(w.objects):
        assert o.kind=="cube" and o.dynamic and o.mass==1 and o.restitution==0 and o.friction==1
        assert o.agent is None and not o.motors and not o.morph_weights and not o.part_materials
        assert o.rotation==o.angular_velocity==(0.,0.,0.) and o.scale==(1.,1.,1.)
        assert o.position[2]==1 and o.velocity[2]==0
        assert o.drive_acceleration==64 and not o.motion_loop
        if o.motion:
            k,=o.motion
            assert k.time==0 and not k.targets and k.velocity in tuple(AXES[a] for a in MENUS[i])
            assert o.motion_start==2*DT
        else:
            assert o.motion_start==0
    assert bool(w.objects[0].motion)==bool(w.objects[1].motion)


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


class OwnHistory(NamedTuple):
    body:tuple
    sign:int
    menu:tuple
    goal:float
    frames:tuple
    accepted:tuple


class Proposal(NamedTuple):
    action:str


class BoundPrecommit(NamedTuple):
    owner:str
    tick:int
    head:str
    serial:int
    source_digest:str
    own_source:bytes
    proposal:Proposal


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


def history_data(h):
    return dict(body=h.body,sign=h.sign,menu=h.menu,goal=h.goal,
                frames=[f.hex() for f in h.frames],accepted=h.accepted)


def history_digest(h):
    # JSON hashes all public own task data and raw bytes, not merely the frames.
    return digest(history_data(h))


def own_tactile(cut,i,old_tick,new_tick):
    assert i in (0,1)
    if i==0:
        own=tuple(OwnContact(c.normal,c.normal_impulse,c.friction_impulse) for c in cut.contacts
                  if c.a=="A")
    else:
        own=tuple(OwnContact(tuple(-v for v in c.normal),c.normal_impulse,c.friction_impulse)
                  for c in cut.contacts if c.b=="B")
    return Tactile("POSITIVE_IMPULSE" if own else "NO_POSITIVE_IMPULSE",old_tick,new_tick,own)


def equal_except_pv(w,after):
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
        contacts=captured(self.contacts)
        target=whash(after)
        self.last=StepCut(self.serial,float(time),source,after,target,contacts)
        emit("solver_return",case=self.case,serial=self.serial,time=float(time).hex(),
             source_digest=source,digest=target,pv=pvs(after),contacts=contacts_data(contacts))
        assert whash(w)==source and equal_except_pv(w,after)
        admit(after)
        return after


def initial_world(root):
    assert DELTA==D-E
    poses={"X0":((0.,0.,1.),(D,E,1.)),
           "Y":((0.,0.,1.),(E,D,1.)),
           "X1":((-DELTA,DELTA,1.),(E,D,1.))}[root]
    d=Definition(parts=[Part(id="body",primitive="box",half=HALF)])
    return World(definitions={"cube":d},objects=[
        Object(id=owner,kind="cube",position=pos,velocity=(float(sign),float(sign),0.),
               dynamic=True,mass=1,restitution=0,friction=1,drive_acceleration=64)
        for owner,pos,sign in zip(OWNERS,poses,SIGNS,strict=True)
    ],environment=Environment(ground_enabled=False,gravity=(0.,0.,0.)),dt=DT)


def select(history,packet):
    """The only selector call: own immutable history and optional own packet."""
    assert type(history) is OwnHistory and history.accepted==("COAST","COAST")
    assert history.body==BODY and history.sign in SIGNS and history.goal==GOAL
    assert history.menu==MENUS[SIGNS.index(history.sign)]
    assert len(history.frames)==3 and all(type(p) is bytes and len(p)==WIRE.size for p in history.frames)
    if packet is None:
        return Proposal(history.menu[1])
    assert type(packet) is Tactile and packet.status=="POSITIVE_IMPULSE"
    assert (packet.source_tick,packet.returned_tick)==(1,2)
    c,=packet.contacts
    assert c.normal_impulse>0 and c.friction_impulse_magnitude>=0
    s=float(-history.sign)
    if c.outward_normal==(s,0.,0.):
        return Proposal(history.menu[1])
    if c.outward_normal==(0.,s,0.):
        return Proposal(history.menu[0])
    raise AssertionError("unrecognized own tactile direction")


class Trial:
    """Trusted evaluator; root labels, source digests, joint state stay here."""
    def __init__(self,root,arm):
        self.case=(root,arm)
        self.p=Instrumented(self.case)
        self.t=Timeline(initial_world(root),self.p,Settings(checkpoint_interval=1,object_budget=2,max_ticks=4))
        admit(self.t.world)
        self.histories=tuple(OwnHistory(BODY,SIGNS[i],MENUS[i],GOAL,(own_wire(self.t.world,i),),())
                             for i in range(2))
        self.packets=(None,None)
        self.delivered=(False,False)
        self.cut2=None
        self.cut2_head=None
        self.sealed=None
        emit("initial",case=self.case,head=self.t.head,tick=0,digest=whash(self.t.world),
             world=value(self.t.world),own=[history_data(h) for h in self.histories],
             tactile_status=["UNAVAILABLE","UNAVAILABLE"])

    def forward(self,accepted):
        t,p=self.t,self.p
        old_head,old_tick,old_serial,old_hash=t.head,t.tick,p.serial,whash(t.world)
        assert ((accepted==("COAST","COAST") and old_tick<2) or
                (old_tick==2 and self.sealed is not None and
                 accepted==tuple(c.proposal.action for c in self.sealed)))
        returned_copy=t.step(1)
        cut=p.last
        valid=(cut is not None and p.serial==old_serial+1==cut.serial and t.head==old_head
               and t.tick==old_tick+1 and cut.time==t.tick*t.world.dt
               and cut.source_digest==old_hash and cut.returned is t.world
               and cut.returned_digest==whash(t.world) and returned_copy is not t.world
               and whash(returned_copy)==cut.returned_digest)
        assert valid
        self.histories=tuple(h._replace(frames=h.frames+(own_wire(t.world,i),),
                                       accepted=h.accepted+(accepted[i],))
                             for i,h in enumerate(self.histories))
        sensors=tuple(own_tactile(cut,i,old_tick,t.tick) for i in range(2))
        delivered=(False,False)
        if t.tick==2:
            assert self.cut2 is None and self.delivered==(False,False) and self.packets==(None,None)
            self.cut2=cut
            self.cut2_head=t.head
            delivered=tuple(self.case[1] in ("T",owner) for owner in OWNERS)
            assert p.last is cut and p.serial==cut.serial and cut.returned is t.world
            assert cut.returned_digest==whash(t.world)
            self.packets=tuple(s if deliver else None for s,deliver in zip(sensors,delivered,strict=True))
            self.delivered=delivered
        emit("commit",case=self.case,head=t.head,source_tick=old_tick,tick=t.tick,
             serial=cut.serial,source_digest=cut.source_digest,returned_digest=cut.returned_digest,
             returned_identity=True,own=[own_wire(t.world,i).hex() for i in range(2)],
             accepted=accepted,tactile_evaluator=[tactile_data(s) for s in sensors],
             private_tactile_delivered=delivered,source_exact=True)
        return sensors

    def prefix(self):
        start=tuple(WIRE.unpack(h.frames[0]) for h in self.histories)
        s1=self.forward(("COAST","COAST"))
        assert all(s.status=="NO_POSITIVE_IMPULSE" and not s.contacts for s in s1)
        for i,o in enumerate(self.t.world.objects):
            expected=tuple(start[i][j]+SIGNS[i]*DT if j<2 else start[i][j] for j in range(3))
            assert o.position==expected and o.velocity==start[i][3:]
        s2=self.forward(("COAST","COAST"))
        axis=1 if self.case[0]=="Y" else 0
        assert len(self.cut2.contacts)==1
        for i,o in enumerate(self.t.world.objects):
            expected=tuple(float(-SIGNS[i]) if j==axis else 0. for j in range(3))
            assert s2[i].status=="POSITIVE_IMPULSE"
            c,=s2[i].contacts
            assert c.outward_normal==expected and near(c.normal_impulse,1+1e-9)
            assert near(c.friction_impulse_magnitude,1+1e-9)
            assert o.position==WIRE.unpack(self.histories[i].frames[1])[:3]
            assert o.velocity==(0.,0.,0.)
            assert self.histories[i].accepted==("COAST","COAST")
        assert s2[0].contacts[0].normal_impulse==s2[1].contacts[0].normal_impulse
        assert s2[0].contacts[0].friction_impulse_magnitude==s2[1].contacts[0].friction_impulse_magnitude

    def live_cut(self):
        c=self.cut2
        return (c is not None and self.t.tick==2 and self.t.head==self.cut2_head
                and self.p.serial==2==c.serial and self.p.last is c
                and c.returned is self.t.world and c.returned_digest==whash(self.t.world)
                and all(h.frames[-1]==own_wire(self.t.world,i) for i,h in enumerate(self.histories)))

    def execute(self):
        assert self.sealed is None and self.live_cut()
        t,p=self.t,self.p
        old_head=t.head
        before=whash(t.world)
        sources=tuple(h.frames[-1] for h in self.histories)
        # Each selector receives a distinct owner-local immutable input only.
        # No world edits, solver calls, new receipts, or other proposal arguments.
        assert self.delivered==tuple(self.case[1] in ("T",owner) for owner in OWNERS)
        assert tuple(packet is not None for packet in self.packets)==self.delivered
        proposal_a=select(self.histories[0],self.packets[0])
        assert self.live_cut()
        proposal_b=select(self.histories[1],self.packets[1])
        assert self.live_cut()
        proposals=(proposal_a,proposal_b)
        assert all(type(q) is Proposal and q.action in self.histories[i].menu
                   for i,q in enumerate(proposals))
        self.sealed=tuple(BoundPrecommit(owner,2,old_head,p.serial,before,sources[i],proposals[i])
                          for i,owner in enumerate(OWNERS))
        for i,c in enumerate(self.sealed):
            emit("precommit",case=self.case,owner=c.owner,tick=c.tick,head=c.head,
                 solver_serial=c.serial,source_digest=c.source_digest,own_source=c.own_source.hex(),
                 choice=c.proposal.action,history_sha256=history_digest(self.histories[i]),
                 accepted_prefix=self.histories[i].accepted,
                 tactile_used=tactile_data(self.packets[i]) if self.delivered[i] else None)
        assert self.live_cut() and all(c.head==old_head and c.source_digest==before and c.serial==2
                                      for c in self.sealed)
        choices=tuple(c.proposal.action for c in self.sealed)
        old=value(t.world)
        edited=t.world.model_copy(deep=True)
        for o,choice in zip(edited.objects,choices,strict=True):
            o.motion=[Keyframe(time=0,velocity=AXES[choice])]
            o.motion_start=2*DT
        new=value(edited)
        for old_o,new_o in zip(old["objects"],new["objects"],strict=True):
            old_o["motion"]=new_o["motion"]
            old_o["motion_start"]=new_o["motion_start"]
        assert old==new
        expected=whash(edited)
        t.edit(edited,"accepted_bilateral_forward_proposals")
        assert t.tick==2 and t.head!=old_head and p.serial==2 and p.last is self.cut2
        assert whash(t.world)==expected and tuple(own_wire(t.world,i) for i in range(2))==sources
        assert not self.live_cut()
        e=t.events[t.head]
        assert e.parent==old_head and e.tick==2 and set(e.patch["upsert"])==set(OWNERS)
        emit("edit",case=self.case,tick=2,old_head=old_head,new_head=t.head,
             source_digest=before,edited_digest=expected,solver_serial=p.serial,
             event=e.data(),no_new_observation=True,no_native_step=True,
             prior_tactile_historical=True,own_source=[s.hex() for s in sources],
             both_precommits_same_cut=True,choices=choices)
        sensors=self.forward(choices)
        assert t.tick==3 and p.serial==3
        signed=[]
        for i,o in enumerate(t.world.objects):
            old_x,old_y,*_=WIRE.unpack(sources[i])
            signed.append(SIGNS[i]*((o.position[0]-old_x)+(o.position[1]-old_y)))
        a,b=t.world.objects
        gap=max(abs(b.position[j]-a.position[j])-.25 for j in (0,1))
        success=all(d>=GOAL for d in signed) and gap>=GOAL
        axis="Y" if self.case[0]=="Y" else "X"
        tangent=tuple(choice[-1]!=axis for choice in choices)
        expected_delta=DT/(1+1e-9) if all(tangent) else 0.
        expected_gap=(.03125 if all(tangent) else -.00048828125)
        witness=all(near(d,expected_delta) for d in signed) and near(gap,expected_gap)
        witness=witness and success==all(tangent)
        k=1/(1+1e-9)
        if all(tangent):
            expected_vel=tuple(tuple(k*v for v in AXES[q]) for q in choices)
        else:
            common=tuple(.5*k*(x+y) for x,y in zip(AXES[choices[0]],AXES[choices[1]],strict=True))
            expected_vel=(common,common)
        # Native velocity/position witness, in addition to actual scored geometry.
        for i,o in enumerate(t.world.objects):
            old_p=WIRE.unpack(sources[i])[:3]
            witness=witness and all(near(v,e) for v,e in zip(o.velocity,expected_vel[i],strict=True))
            witness=witness and all(near(x,p0+v*DT) for x,p0,v in
                                    zip(o.position,old_p,expected_vel[i],strict=True))
        if all(tangent):
            witness=witness and all(s.status=="NO_POSITIVE_IMPULSE" for s in sensors)
        else:
            expected_normal=.5 if any(tangent) else 1.
            expected_friction=.5 if any(tangent) else 0.
            witness=witness and all(s.status=="POSITIVE_IMPULSE" and len(s.contacts)==1
                                    and near(s.contacts[0].normal_impulse,expected_normal)
                                    and near(s.contacts[0].friction_impulse_magnitude,expected_friction)
                                    for s in sensors)
        emit("outcome",case=self.case,choices=choices,delta_hex=[float(d).hex() for d in signed],
             gap_hex=float(gap).hex(),success=bool(success),witness=bool(witness),
             actual_own=[own_wire(t.world,i).hex() for i in range(2)],
             tactile_new_to_actor=[False,False])
        return bool(success),bool(witness)


def run():
    trials=[]
    for root,arm in CASES:
        instance=Trial(root,arm)
        instance.prefix()
        trials.append(instance)
    assert len({id(q.t) for q in trials})==len({id(q.p) for q in trials})==12
    within=[]
    for root in ("X0","Y","X1"):
        group=[q for q in trials if q.case[0]==root]
        assert len(group)==4
        for i in range(2):
            within.append(all(q.histories[i]==group[0].histories[i] for q in group))
    across_a=[q.histories[0] for q in trials if q.case[0] in ("X0","Y")]
    across_b=[q.histories[1] for q in trials if q.case[0] in ("Y","X1")]
    assert len(across_a)==len(across_b)==8
    cross_a=all(h==across_a[0] for h in across_a)
    cross_b=all(h==across_b[0] for h in across_b)
    no_t3=all(q.sealed is None and q.live_cut() for q in trials)
    emit("prefix_gate",instances=12,actual_solver_calls=sum(q.p.serial for q in trials),
         within_root_owner=within,cross_A_X0_Y=cross_a,cross_B_Y_X1=cross_b,
         raw_history_digests=[dict(case=q.case,own=[history_digest(h) for h in q.histories])
                              for q in trials],
         cross_reference_A=history_data(across_a[0]),cross_reference_B=history_data(across_b[0]),
         no_t3_yet=no_t3)
    assert all(within) and cross_a and cross_b and no_t3
    results=Counter({a:0 for a in ("T","A","B","N")})
    all_witness=True
    all_pattern=True
    for q in trials:
        success,witness=q.execute()
        results[q.case[1]]+=int(success)
        all_witness=all_witness and witness
        all_pattern=all_pattern and success==(q.case[0]!="Y" or q.case[1]=="T")
    assert sum(q.p.serial for q in trials)==36
    deliveries=[sum(q.delivered[i] for q in trials) for i in range(2)]
    assert deliveries==[6,6] and all(q.sealed is not None for q in trials)
    useful=all_witness and all_pattern and results=={"T":3,"A":2,"B":2,"N":2}
    emit("summary",result="E48_BILATERAL_TACTILE_COMPLETE_PENDING_EXTERNAL_AUDIT",
         actual_solver_calls=36,actual_prefix_calls=24,actual_selected_suffix_calls=12,
         actual_precommits=24,actual_joint_edits=12,roots=3,instances=12,
         private_tactile_deliveries=deliveries,counts=dict(results),
         denominators={"T":3,"A":3,"B":3,"N":3},exact_private_prefix_gate=True,
         all_native_outcome_witnesses=all_witness,all_preregistered_pattern=all_pattern,
         tactile_joint_information_useful=bool(useful),same_information_analytic="IDENTICAL_RULE",
         algorithm_advantage=False,learning=False,general_clearance=False,unchosen_native="NOT_RUN")
