"""E22: start world before first private session; one genuine three-cut trajectory."""
from collections import Counter
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import sys
import time
from typing import NamedTuple

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
ENCOUNTER_SHA = "ee6db08b3e0ec29da8bed5d8ec2bb2326756ba6ea1e7a0972c1ba5d785df76c8"
PASSIVE_SHA = "4148d00bb183cb200fa8a02309df886314d555b6592475665bcfae61583a0220"
GUARD_SHA = "6a8d8a6bf6a42c7deb9d69deaea82438409aac2152654c51bcdf6b15374c82e1"
GUARD = "research/i1_cloud_integration_review/run_passive_check.py"
PASSIVE = "research/i1_cloud_integration_review/passive_range.py"
now = time.perf_counter_ns


def verify_sources():
    rows = {}
    for line in (HERE/"SOURCE_SHA256").read_text(encoding="ascii").splitlines():
        h,name = line.split("  ")
        assert len(h)==64 and all(c in "0123456789abcdef" for c in h)
        assert not Path(name).is_absolute() and ".." not in Path(name).parts and name not in rows
        assert sha256((ROOT/name).read_bytes()).hexdigest()==h
        rows[name]=h
    assert sum(n.startswith("genesis_lite/") and n.endswith(".py") for n in rows)==115
    rel = str(HERE.relative_to(ROOT))+"/"
    assert rows[rel+"lineage/encounter.py"]==ENCOUNTER_SHA
    assert rows[PASSIVE]==PASSIVE_SHA and rows[GUARD]==GUARD_SHA
    assert all(rel+n in rows for n in ("PREREG.md","joint_world.py","run.py","run_batch.sh"))
    spec = spec_from_file_location("_rd01_e22_exact_encounter_functions", HERE/"lineage/encounter.py")
    assert spec and spec.loader and spec.name not in sys.modules
    e = module_from_spec(spec)
    sys.modules[spec.name]=e
    spec.loader.exec_module(e)  # definitions only: no old LocalEncounter/run/EXPECTED invocation
    assert e.WIRE.size==9 and e.DT==1/32
    return e


def emit_sink():
    lines,used = 0,0
    def emit(kind,**fields):
        nonlocal lines,used
        line = json.dumps(dict(kind=kind,**fields),sort_keys=True,separators=(",",":"),allow_nan=False)
        size = len(line.encode("ascii"))+1
        assert size<=8192 and used+size<=131072-256 and lines+1<=50
        print(line,flush=True)
        used+=size
        lines+=1
    return emit


def coord(packet,decode):
    """W10 global byte + exact W9; decode checks INIT previous and bit fields."""
    assert type(packet) is bytes and len(packet)==10
    local = decode(packet[1:])
    assert packet[0]==local[0]+1
    return packet[0],local


class Intent(NamedTuple):
    source: bytes
    action: int
    forecast: str


class Owner:
    # Private observation/session state only; no world, evaluator, route labels or history before mount.
    __slots__ = ("decode","choose","current","prior","selection","pending","decisions","binds","echoes")
    def __init__(self,packet,decode,choose):
        g,l = coord(packet,decode)
        assert g==1 and l[0]==0 and l[-1]==-1
        self.decode,self.choose=decode,choose
        self.current,self.prior=packet,None
        self.selection=self.pending=None
        self.decisions=self.binds=self.echoes=0

    def state(self):
        return (self.current,self.prior,self.selection,self.pending,self.decisions,self.binds,self.echoes)

    def select(self,source):
        g,l=coord(source,self.decode)
        assert self.current is source and self.selection is self.pending is None
        assert l[0] in (0,1) and self.decisions==self.binds==self.echoes==l[0]
        assert (self.prior is None)==(l[0]==0)
        if self.prior is not None:
            assert coord(self.prior,self.decode)[0]==g-1
        action,forecast=self.choose("C",None if self.prior is None else self.prior[1:],source[1:])
        assert type(action) is int and action in (0,2) and forecast=="UNKNOWN"
        self.selection=Intent(source,action,forecast)
        self.decisions+=1
        return self.selection

    def bind(self,intent):
        assert type(intent) is Intent and intent is self.selection and self.pending is None
        assert intent.source is self.current and self.decisions==self.binds+1==self.echoes+1
        self.pending,self.selection=intent,None
        self.binds+=1

    def echo(self,fresh):
        # Full coordinate/phase/previous-action admission precedes every state write.
        g,l=coord(fresh,self.decode)
        sg,sl=coord(self.current,self.decode)
        assert fresh is not self.current and self.pending is not None and self.selection is None
        assert self.pending.source is self.current and self.pending.action==l[-1]
        assert g==sg+1 and l[0]==sl[0]+1 and self.decisions==self.binds==self.echoes+1
        self.prior,self.current,self.pending=self.current,fresh,None
        self.echoes+=1


class AttachGate:
    __slots__ = ("owner","constructed","mounted")
    def __init__(self):
        self.owner=None
        self.constructed=self.mounted=0

    def attach(self,packet,world_tick,decode,choose):
        # Invalid first ingress and duplicate attach cannot reach construction.
        assert self.owner is None and self.constructed==self.mounted==0 and world_tick==1
        g,l=coord(packet,decode)
        assert g==world_tick and l[0]==0 and l[-1]==-1
        self.owner=Owner(packet,decode,choose)
        self.constructed+=1
        self.mounted+=1
        return self.owner

    def state(self):
        return (self.owner,self.constructed,self.mounted,None if self.owner is None else self.owner.state())


def identity(world):
    return tuple((o.id,o.kind,type(o),o.dynamic,None if o.agent is None else (type(o.agent),o.agent.model_dump_json()))
                 for o in world.objects)


def raw_state(world):
    a,b=world.objects
    return dict(objects=[dict(id=o.id,kind=o.kind,type=type(o).__name__,dynamic=o.dynamic,
                              agent=None if o.agent is None else o.agent.model_dump(),
                              position_hex=[float(v).hex() for v in o.position],
                              velocity_hex=[float(v).hex() for v in o.velocity],
                              motion_start_hex=float(o.motion_start).hex(),
                              motion=o.model_dump()["motion"]) for o in world.objects],
                raw_x_v_hex=[float(v).hex() for v in (a.position[0],b.position[0],a.velocity[0],b.velocity[0])],
                gap_hex=float(b.position[0]-a.position[0]-1/4).hex())


def qstate(e,w):
    a,b=w.objects
    return tuple(e.q64(v) for v in (a.position[0],b.position[0],a.velocity[0],b.velocity[0],
                                     b.position[0]-a.position[0]-1/4))


def reject(operation,reason,packet,world,gate,c,emit):
    pre=(world.model_dump_json(),gate.state(),c.copy())
    rejected=False
    try:
        operation()
    except AssertionError:
        rejected=True
    unchanged=(world.model_dump_json(),gate.state(),c)==pre
    emit("e22_negative",case=reason,synthetic_ingress=True,mutated_or_duplicate_wire=packet.hex(),
         rejected=rejected,unchanged=unchanged,solver_calls=c["solver_call"],projections=c["projection"],
         constructors=gate.constructed,mounts=gate.mounted)
    assert rejected and unchanged
    c["negative_ingress"]+=1


def run():
    e=verify_sources()
    from genesis_lite.world.physics import ReferencePhysics
    from genesis_lite.world.contracts import Keyframe
    emit=emit_sink()
    c=Counter({k:0 for k in ("solver_call","solver_return","world_commit","owner_constructor","mount",
                            "projection","decision","bind","echo","motion_write","negative_ingress")})
    tm=Counter()
    wall=now()
    gate=AttachGate()
    phase="initial"
    try:
        w=e.make_world(e.ROOTS["R"])
        e.admit_initial(w)
        ident=identity(w)
        assert len(ident)==2 and gate.owner is None
        peer_motion=w.objects[1].model_dump()["motion"]
        initial_state=qstate(e,w)
        states=[initial_state]
        wires=[]
        actions=[]
        measured_times=[]
        physics=ReferencePhysics()
        emit("e22_initial",global_tick=0,local_tick=None,source_state=initial_state,raw=raw_state(w),
             owner=None,own_projection=False,history=None,counters=c)
        for tick in (0,1,2):
            phase="prepare"
            source=w
            source_dump=source.model_dump_json()
            request=source.model_copy(deep=True)
            assert request is not source and all(x is not y for x,y in zip(source.objects,request.objects,strict=True))
            assert source.model_dump_json()==request.model_dump_json()
            e.admit(source)
            assert identity(source)==identity(request)==ident
            owner=gate.owner
            intent=None
            if tick==0:
                # Clock moves while there is no session. All preattach counts remain zero.
                assert owner is None and gate.constructed==gate.mounted==0
                assert not any(c[k] for k in ("owner_constructor","mount","projection","decision","bind","echo","motion_write"))
                assert not source.objects[0].motion and source.objects[0].motion_start==0
            else:
                assert owner is not None and coord(owner.current,e.decode)[0]==tick
                action_source=owner.current
                intent=owner.select(action_source)
                assert intent.source is action_source is owner.current and intent is owner.selection
                c["decision"]+=1
                emit("e22_decision",global_source=tick,local_source=tick-1,wire=action_source.hex(),
                     prior_wire=None if owner.prior is None else owner.prior.hex(),
                     action=intent.action,forecast=intent.forecast)
                owner.bind(intent)
                assert owner.pending is intent and intent.source is owner.current
                c["bind"]+=1
                emit("e22_bind",global_source=tick,local_source=tick-1,wire=intent.source.hex(),
                     exact_source_alias=True,action=intent.action,forecast=intent.forecast)
                request.objects[0].motion_start=tick*e.DT
                request.objects[0].motion=[Keyframe(time=0,velocity=(intent.action,0.,0.))]
                actual_req=request.model_dump()
                exp_req=source.model_dump()
                exp_req["objects"][0]["motion_start"]=actual_req["objects"][0]["motion_start"]
                exp_req["objects"][0]["motion"]=actual_req["objects"][0]["motion"]
                assert exp_req==actual_req
                c["motion_write"]+=1
                actions.append(intent.action)
            assert source.model_dump_json()==source_dump and identity(request)==ident
            assert request.objects[1].model_dump()["motion"]==peer_motion
            request_dump=request.model_dump_json()
            phase="solver"
            solver_time=tick*e.DT
            measured_times.append(solver_time)
            c["solver_call"]+=1
            emit("e22_solver_start",global_source=tick,global_return=tick+1,call=c["solver_call"],
                 time=solver_time,time_hex=float(solver_time).hex(),
                 action=None if intent is None else intent.action,source_q64=qstate(e,source),
                 source_raw=raw_state(source),request_motion_start_hex=[float(o.motion_start).hex() for o in request.objects],
                 request_motion=[o.model_dump()["motion"] for o in request.objects],owner_attached=owner is not None)
            begin=now()
            returned=physics.step(request,solver_time)
            elapsed=now()-begin
            tm["solver_ns"]+=elapsed
            c["solver_return"]+=1
            # Preserve returned raw geometry before admission, even on unsupported result.
            emit("e22_solver_return",global_return=tick+1,call=c["solver_call"],elapsed_ns=elapsed,
                 returned_raw=raw_state(returned))
            assert source.model_dump_json()==source_dump and request.model_dump_json()==request_dump
            assert returned is not request and len(returned.objects)==len(source.objects)
            assert identity(source)==identity(request)==identity(returned)==ident
            assert all(x is not y for x,y in zip(request.objects,returned.objects,strict=True))
            assert returned.objects[1].model_dump()["motion"]==peer_motion
            assert all(a.motion_start==b.motion_start and a.motion==b.motion for a,b in zip(request.objects,returned.objects,strict=True))
            e.admit(returned)
            w=returned
            c["world_commit"]+=1
            states.append(qstate(e,w))
            emit("e22_world_commit",global_tick=tick+1,state_q64=states[-1],source_immutable=True,
                 request_immutable=True,identity_marker_unchanged=True,peer_keys_unchanged=True,
                 own_projection=False,counters=c)
            phase="projection"
            if tick==0:
                assert gate.owner is None and not w.objects[0].motion and w.objects[0].motion_start==0
                assert not any(c[k] for k in ("owner_constructor","mount","projection","decision","bind","echo","motion_write"))
            begin=now()
            w9=e.project(w,tick,-1 if intent is None else intent.action)
            elapsed=now()-begin
            tm["project_ns"]+=elapsed
            wire=bytes((tick+1,))+w9
            g,l=coord(wire,e.decode)
            assert g==tick+1 and l[0]==tick
            c["projection"]+=1
            wires.append(wire.hex())
            emit("e22_projection",global_tick=g,local_tick=l[0],wire=wire.hex(),local_wire=w9.hex(),
                 status=l[1],distance_q64=l[2],previous=l[-1],elapsed_ns=elapsed,new_actual_observation=True)

            if tick==0:
                phase="attach"
                wrong=wire[:-1]+bytes((0,)) # synthetic invalid local0 previous H
                reject(lambda:gate.attach(wrong,1,e.decode,e.choose),"first_previous_H",wrong,w,gate,c,emit)
                owner=gate.attach(wire,1,e.decode,e.choose)
                assert gate.constructed==gate.mounted==1 and owner.current is wire and owner.prior is None
                c["owner_constructor"],c["mount"]=gate.constructed,gate.mounted
                emit("e22_mount",global_tick=1,local_tick=0,wire=wire.hex(),history=None,
                     exact_source_alias=True,constructor_count=gate.constructed,mount_count=gate.mounted)
                reject(lambda:gate.attach(wire,1,e.decode,e.choose),"duplicate_attach",wire,w,gate,c,emit)
            else:
                phase="echo"
                owner=gate.owner
                assert owner.pending is intent and owner.current is intent.source
                if tick==1:
                    wrong=bytes((1,))+wire[1:] # synthetic wrong global byte on actual t2 fresh otherwise identical
                    reject(lambda:owner.echo(wrong),"wrong_global_fresh",wrong,w,gate,c,emit)
                owner.echo(wire)
                assert owner.current is wire and owner.prior is intent.source and owner.pending is owner.selection is None
                c["echo"]+=1
                emit("e22_echo",global_tick=g,local_tick=l[0],wire=wire.hex(),previous=l[-1],
                     source=intent.source.hex(),action=intent.action,exact_new_alias=True,
                     decision_count=owner.decisions,bind_count=owner.binds,echo_count=owner.echoes)
        assert gate.constructed==gate.mounted==1 and gate.owner.decisions==gate.owner.binds==gate.owner.echoes==2
        assert c==Counter(solver_call=3,solver_return=3,world_commit=3,owner_constructor=1,mount=1,
                           projection=3,decision=2,bind=2,echo=2,motion_write=2,negative_ingress=3)
        # Paper comparisons ONLY after all actual solver calls/receives.
        witness=(states==[(0,18,0,64,2),(0,20,0,64,4),(0,22,0,64,6),(4,24,128,64,4)]
                 and wires==["010001000c00000000ff","020101000e0000000000","030201000c0004008002"]
                 and actions==[0,2] and measured_times==[0,1/32,2/32])
        tm["wall_ns"]=now()-wall
        emit("e22_summary",result="E22_LATE_FIRST_MOUNT_COMPLETE_PENDING_EXTERNAL_AUDIT",
             witness="MATCH" if witness else "MISMATCH",counts=c,timing=tm,states_q64=states,
             actual_wires=wires,actual_actions=actions,solver_times=measured_times,
             preattach=dict(constructor=0,mount=0,projection=0,decision=0,bind=0,echo=0,motion_write=0),
             cut=3,local_index=2,next="HORIZON",clearance="UNKNOWN",beyond_horizon="UNKNOWN",
             physical_cost_tokens=None,agent_marker_only=True)
    except Exception as error:
        try:
            emit("e22_incomplete",phase=phase,error_type=type(error).__name__,counts=c,next="UNKNOWN")
        except Exception:
            pass
        raise
