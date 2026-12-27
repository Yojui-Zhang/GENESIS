"""E45 trusted evaluator: exact direct-step interval receipt; not runtime/actor."""
from collections import Counter
from dataclasses import dataclass
import json
import math
from typing import NamedTuple

from genesis_lite.config import Settings
from genesis_lite.world.articulated import ArticulatedPhysics
from genesis_lite.world.contracts import Definition, Environment, Object, Part, World
from genesis_lite.world.timeline import Timeline, digest

OWNERS = ("A","B","C")
DT = 1/32
UNKNOWN = ("UNKNOWN",)


def emit(kind, **fields):
    raw = json.dumps(dict(kind=kind,**fields),sort_keys=True,separators=(",",":"),
                     ensure_ascii=True,allow_nan=False)
    cap=1024 if kind=="claim" else 2048 if kind=="summary" else 7000
    assert len(raw.encode("ascii"))+1 <= cap
    print(raw,flush=True)


def world_value(w):
    return w.model_dump(mode="json")


def world_hash(w):
    return digest(world_value(w))


def raw_pose(w):
    return [{"owner":o.id,"position":[float(v).hex() for v in o.position],
             "velocity":[float(v).hex() for v in o.velocity]} for o in w.objects]


def admit(w):
    assert w.dt==DT and w.version==2 and not w.environment.ground_enabled
    assert w.environment.gravity==(0.,0.,0.) and tuple(w.definitions)==("box",)
    d=w.definitions["box"]
    assert not d.joints and not d.emotion_motors and len(d.parts)==1
    p=d.parts[0]
    assert p.primitive=="box" and p.id=="body" and p.half==(.125,.125,.125)
    assert p.visible and p.collision and p.joint is p.mesh is p.sdf is None
    assert p.offset==p.rotation==(0.,0.,0.)
    assert tuple(o.id for o in w.objects)==OWNERS
    for o in w.objects:
        assert o.kind=="box" and o.dynamic and o.mass==1 and o.restitution==o.friction==0
        assert o.agent is None and not o.motion and not o.motors and not o.morph_weights
        assert o.position[1:]==(0.,1.) and o.velocity[1:]==(0.,0.)
        assert o.rotation==o.angular_velocity==(0.,0.,0.) and o.scale==(1.,1.,1.)


class RawContact(NamedTuple):
    a: str
    b: str
    normal: tuple
    normal_impulse: float
    friction_impulse: float


class OwnContact(NamedTuple):
    outward_normal: tuple
    normal_impulse: float
    friction_impulse_magnitude: float


class Receipt(NamedTuple):
    status: str
    owner: str
    source_tick: int
    returned_tick: int
    contacts: tuple


class Grant(NamedTuple):
    receipt: Receipt
    sequence: int
    source_digest: str
    returned_digest: str
    head: str
    cut: object


def capture_contacts(contacts):
    frozen = []
    for c in contacts:
        normal=tuple(float(n) for n in c.normal)
        assert type(c.a) is type(c.b) is str and c.a!=c.b and len(normal)==3
        ni,fi=float(c.normal_impulse),float(c.friction_impulse)
        assert all(math.isfinite(v) for v in (*normal,ni,fi)) and ni>0 and fi>=0
        assert abs(sum(v*v for v in normal)-1)<1e-12
        frozen.append(RawContact(c.a,c.b,normal,ni,fi))
    return tuple(frozen)


def contacts_value(cs):
    # Full contact identities are only evaluator raw, never in Receipt.contacts.
    return [c._asdict() for c in cs]


@dataclass(frozen=True)
class StepCut:
    serial: int
    time: float
    source_digest: str
    returned: World
    returned_digest: str
    contacts: tuple


class WitnessPhysics(ArticulatedPhysics):
    def __init__(self):
        super().__init__(substeps=1,iterations=1)
        self.serial=0
        self.last_cut=None

    def step(self,w,time):
        admit(w)
        assert math.isfinite(time) and self.serial<3
        self.serial+=1
        serial=self.serial
        source=world_hash(w)
        emit("solver_input",serial=serial,time_hex=float(time).hex(),
             digest=source,world=world_value(w),pose_hex=raw_pose(w))
        returned=super().step(w,time)
        # Copy actual positive impulses and bind return identity before Timeline
        # can apply another edit or select a cached snapshot.
        contacts=capture_contacts(self.contacts)
        target=world_hash(returned)
        cut=StepCut(serial,float(time),source,returned,target,contacts)
        self.last_cut=cut
        emit("solver_return",serial=serial,time_hex=float(time).hex(),
             source_digest=source,digest=target,world=world_value(returned),
             pose_hex=raw_pose(returned),contacts=contacts_value(contacts))
        assert source==world_hash(w)
        admit(returned)
        return returned


class TrustedReceipts:
    """Only a direct forward operation can produce a current interval grant.

    Trust boundary: cooperative evaluator, not hostile arbitrary Python. Actors
    would receive only the immutable return of claim(), never this object.
    """
    def __init__(self,timeline,backend):
        assert timeline.physics is backend
        self.t=timeline
        self.p=backend
        self.current={}
        self.delivered=set()
        self.counts=Counter()
        self.serial=0

    def invalidate(self):
        self.current={}
        self.delivered=set()

    def forward(self):
        self.invalidate()
        t,p=self.t,self.p
        old_head,old_tick,old_serial=t.head,t.tick,p.serial
        old_hash=world_hash(t.world)
        returned_copy=t.step(1)
        cut=p.last_cut
        new_hash=world_hash(t.world)
        valid=(cut is not None and p.serial==old_serial+1==cut.serial
               and t.head==old_head and t.tick==old_tick+1
               and cut.time==t.tick*t.world.dt and cut.source_digest==old_hash
               and cut.returned is t.world and cut.returned_digest==new_hash
               and returned_copy is not t.world and world_hash(returned_copy)==new_hash)
        self.serial+=1
        emit("operation",operation="direct_forward",operation_serial=self.serial,
             before_head=old_head,head=t.head,before_tick=old_tick,tick=t.tick,
             before_digest=old_hash,digest=new_hash,solver_before=old_serial,
             solver_after=p.serial,return_identity=bool(cut is not None and cut.returned is t.world),
             qualified=bool(valid),pose_hex=raw_pose(t.world),world=world_value(t.world),
             backend_list=contacts_value(capture_contacts(p.contacts)))
        assert valid
        # Separate private grants, no peer name and no global/world/root info.
        for owner in OWNERS:
            signs=[]
            for c in cut.contacts:
                if c.a==owner:
                    normal=c.normal
                elif c.b==owner:
                    normal=tuple(-n for n in c.normal)
                else:
                    continue
                signs.append(OwnContact(normal,c.normal_impulse,c.friction_impulse))
            own=tuple(signs)
            receipt=Receipt("POSITIVE_IMPULSE" if own else "NO_POSITIVE_IMPULSE",
                            owner,old_tick,t.tick,own)
            self.current[owner]=Grant(receipt,cut.serial,cut.source_digest,cut.returned_digest,t.head,cut)
        return new_hash

    def rewind_or_edit(self,op,target=None):
        self.invalidate()
        t,p=self.t,self.p
        old_head,old_tick,old_serial=t.head,t.tick,p.serial
        old_hash=world_hash(t.world)
        previous=p.last_cut
        previous_list=p.contacts
        before_contacts=capture_contacts(previous_list)
        if op=="seek":
            assert type(target) is int
            t.seek(target)
        elif op=="edit":
            assert target is None and t.tick==1
            edited=t.world.model_copy(deep=True)
            a=edited.objects[0]
            a.position=(-1.,0.,1.)
            t.edit(edited,"E45_move_A_away")
        else:
            raise AssertionError("unregistered evaluator operation")
        self.serial+=1
        emit("operation",operation=op,operation_serial=self.serial,
             before_head=old_head,head=t.head,before_tick=old_tick,tick=t.tick,
             before_digest=old_hash,digest=world_hash(t.world),solver_before=old_serial,
             solver_after=p.serial,return_identity=bool(previous is not None and previous.returned is t.world),
             qualified=False,pose_hex=raw_pose(t.world),world=world_value(t.world),
             backend_list=contacts_value(capture_contacts(p.contacts)),
             stale_backend_list_unchanged=(p.contacts is previous_list and capture_contacts(p.contacts)==before_contacts))
        # This prereg only permits cache operations or one edit with no native
        # call, not a hidden replay.
        assert p.serial==old_serial and p.last_cut is previous
        assert p.contacts is previous_list and capture_contacts(p.contacts)==before_contacts
        admit(t.world)
        if op=="edit":
            assert t.tick==old_tick and t.head!=old_head
            assert t.world.objects[0].position==(-1.,0.,1.)
        else:
            assert t.head==old_head and t.tick==target
        assert not self.current and not self.delivered
        return world_hash(t.world)

    def claim(self,owner):
        grant=self.current.get(owner)
        if grant is None or owner in self.delivered:
            result=UNKNOWN
            self.counts["UNKNOWN"]+=1
            return result
        result=grant.receipt
        # Defense in depth: even an unwrapped historical cache seek could
        # recreate identical world bytes/head/tick but a different object.
        verified=(self.p.last_cut is grant.cut and
                  self.p.serial==grant.sequence==grant.cut.serial and
                  grant.cut.returned is self.t.world and self.t.head==grant.head and
                  result.owner==owner and result.returned_tick==self.t.tick and
                  grant.returned_digest==grant.cut.returned_digest==world_hash(self.t.world))
        if not verified:
            self.invalidate()
            self.counts["UNKNOWN"]+=1
            return UNKNOWN
        self.delivered.add(owner)
        self.counts[result.status]+=1
        return result


def claim_record(gate,owner,expect):
    p=gate.p
    tick=gate.t.tick
    serial=p.serial
    result=gate.claim(owner)
    if result==UNKNOWN:
        data={"status":"UNKNOWN"}
        status="UNKNOWN"
        binding=None
    else:
        assert type(result) is Receipt
        data=result._asdict()
        data["contacts"]=[v._asdict() for v in result.contacts]
        assert set(data)=={"status","owner","source_tick","returned_tick","contacts"}
        grant=gate.current[owner]
        assert grant.receipt is result
        binding={"sequence":grant.sequence,"source_digest":grant.source_digest,
                 "returned_digest":grant.returned_digest,"head":grant.head}
        assert all(set(v)=={"outward_normal","normal_impulse","friction_impulse_magnitude"}
                   for v in data["contacts"])
        status=result.status
    # Evaluator-only routing/operation fields surround the actual private packet.
    emit("claim",operation_serial=gate.serial,route=owner,solver_before=serial,
         solver_after=p.serial,evaluator_binding=binding,packet=data)
    assert serial==p.serial and gate.t.tick==tick and status==expect
    return result


def near(x,y):
    return abs(x-y)<=1e-8


def expect_world(w,xs,vxs):
    assert all(near(o.position[0],x) and near(o.velocity[0],v)
               for o,x,v in zip(w.objects,xs,vxs,strict=True))


def run():
    box=Definition(parts=[Part(id="body",primitive="box",half=(.125,.125,.125))])
    initial=World(definitions={"box":box},objects=[
        Object(id="A",kind="box",position=(0.,0.,1.),velocity=(1.,0.,0.),mass=1,restitution=0,friction=0),
        Object(id="B",kind="box",position=(17/64,0.,1.),mass=1,restitution=0,friction=0),
        Object(id="C",kind="box",position=(2.,0.,1.),mass=1,restitution=0,friction=0),
    ],environment=Environment(ground_enabled=False,gravity=(0.,0.,0.)),dt=DT)
    admit(initial)
    physics=WitnessPhysics()
    t=Timeline(initial,physics,Settings(checkpoint_interval=1,object_budget=3,max_ticks=8))
    owner_gate=TrustedReceipts(t,physics)
    root=t.head
    d0=world_hash(t.world)
    emit("initial",head=root,tick=0,digest=d0,world=world_value(t.world),
         pose_hex=raw_pose(t.world),solver_calls=physics.serial,backend_list=[])
    assert claim_record(owner_gate,"A","UNKNOWN")==UNKNOWN
    d1=owner_gate.forward()
    assert t.tick==1 and physics.serial==1 and physics.last_cut.contacts==()
    expect_world(t.world,(2/64,17/64,2),(1,0,0))
    for owner in OWNERS:
        r=claim_record(owner_gate,owner,"NO_POSITIVE_IMPULSE")
        g=owner_gate.current[owner]
        assert g.sequence==1 and g.source_digest==d0 and g.returned_digest==d1 and r.contacts==()
    claim_record(owner_gate,"A","UNKNOWN")
    claim_record(owner_gate,"unregistered","UNKNOWN")
    d2=owner_gate.forward()
    assert t.head==root and t.tick==2 and physics.serial==2 and d2!=d1
    expect_world(t.world,(.0454125,.2827125,2),(.4532,.5468,0))
    c,=physics.last_cut.contacts
    assert (c.a,c.b,c.normal)==("A","B",(-1.,0.,0.))
    impulse=(1+min(2,(.015625-.001)*.2/DT))*(1+1e-9)/2
    assert near(c.normal_impulse,impulse) and c.friction_impulse==0
    for owner,normal in (("A",(-1.,0.,0.)),("B",(1.,0.,0.))):
        r=claim_record(owner_gate,owner,"POSITIVE_IMPULSE")
        own,=r.contacts
        g=owner_gate.current[owner]
        assert g.sequence==2 and r.source_tick==1 and r.returned_tick==2
        assert g.source_digest==d1 and g.returned_digest==d2
        assert own.outward_normal==normal and near(own.normal_impulse,impulse)
        assert own.friction_impulse_magnitude==0
    r=claim_record(owner_gate,"C","NO_POSITIVE_IMPULSE")
    assert owner_gate.current["C"].sequence==2 and r.contacts==()
    prior_return=physics.last_cut.returned
    # No replay or re-issuing even when same saved coordinate matches exactly.
    for target,d in ((1,d1),(2,d2),(1,d1)):
        assert owner_gate.rewind_or_edit("seek",target)==d
        assert t.world is not prior_return and t.head==root and physics.serial==2
        assert capture_contacts(physics.contacts)==(c,)
        for owner in OWNERS:
            claim_record(owner_gate,owner,"UNKNOWN")
    de=owner_gate.rewind_or_edit("edit")
    assert t.tick==1 and t.head!=root and de not in (d0,d1,d2)
    assert capture_contacts(physics.contacts)==(c,)
    expect_world(t.world,(-1,17/64,2),(1,0,0))
    for owner in OWNERS:
        claim_record(owner_gate,owner,"UNKNOWN")
    branch_head=t.head
    db=owner_gate.forward()
    assert t.head==branch_head and t.head!=root and t.tick==2 and physics.serial==3
    assert physics.last_cut.contacts==()
    expect_world(t.world,(-.96875,17/64,2),(1,0,0))
    for owner in OWNERS:
        r=claim_record(owner_gate,owner,"NO_POSITIVE_IMPULSE")
        g=owner_gate.current[owner]
        assert g.sequence==3 and g.source_digest==de and g.returned_digest==db and r.contacts==()
    assert owner_gate.counts=={"POSITIVE_IMPULSE":2,"NO_POSITIVE_IMPULSE":7,"UNKNOWN":15}
    assert owner_gate.serial==7 and len(owner_gate.delivered)==3
    emit("summary",result="E45_CONTACT_SOURCE_COMPLETE_PENDING_EXTERNAL_AUDIT",
         solver_calls=physics.serial,operations=owner_gate.serial,counts=dict(owner_gate.counts),
         root_head=root,branch_head=branch_head,initial_digest=d0,t1_digest=d1,t2_digest=d2,
         edited_digest=de,branch_t2_digest=db,solver_substeps=1,solver_iterations=1,
         comparison="CONSERVATIVE_DIRECT_STEP_ONLY_TIES",comparison_native_calls=0,
         no_actor_action=True,no_clearance_claim=True,no_learning_claim=True)
