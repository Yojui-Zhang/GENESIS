"""E25 one live-owner pause/gap wake on the actual fixed RSC source; no old run."""
from collections import Counter
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import sys
import time
from typing import NamedTuple

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
LINEAGE=HERE/"lineage"
GUARD="research/i1_cloud_integration_review/run_passive_check.py"
OLD="research/i1_resource_self_correction/"
HASHES={
    "experiment.py":"6a005aaf8082ec08d7cb0784bfa58b87ecb82e0d181925800449f08c680aa126",
    "ledger.py":"5bee12fb1ff0ea1038b63658e1b345c2f7018c19f4abfc2c73abc0423f0b1e9c",
    "policy.py":"8422039a9682e78da0fcc0032145c340f255277104dd1fe7c4a86ea1b6ce5b75",
    "FREEZE.md":"e716e26e095145dfe5f5f516c3c81ae66a40edeaa1458338b94e5fdf6fd9f72b",
}
now=time.perf_counter_ns


def manifest(raw):
    rows={}
    for line in raw.decode("ascii").splitlines():
        h,name=line.split("  ")
        assert len(h)==64 and all(c in "0123456789abcdef" for c in h)
        assert not Path(name).is_absolute() and ".." not in Path(name).parts and name not in rows
        rows[name]=h
    return rows


def sources():
    new=manifest((HERE/"SOURCE_SHA256").read_bytes())
    for name,h in new.items():
        assert sha256((ROOT/name).read_bytes()).hexdigest()==h
    assert sum(n.startswith("genesis_lite/") and n.endswith(".py") for n in new)==115
    blob=(LINEAGE/"SOURCE_SHA256.txt").read_bytes()
    assert sha256(blob).hexdigest()=="55158125aa429b57189bc24a5d6900752bc92a331eccbb3e13c9d33115b22b01"
    old=manifest(blob)
    assert len(old)==23
    for n,h in HASHES.items():
        assert sha256((LINEAGE/n).read_bytes()).hexdigest()==h==old[OLD+n]
    for n,h in old.items():
        if n.startswith("genesis_lite/") or n==GUARD:
            assert new[n]==h
    assert new[GUARD]=="6a8d8a6bf6a42c7deb9d69deaea82438409aac2152654c51bcdf6b15374c82e1"
    assert all(n not in sys.modules for n in ("experiment","policy","ledger"))
    sys.path.insert(0,str(LINEAGE))
    import experiment as e
    import policy as p
    import ledger as l
    for module in (e,p,l):
        assert Path(module.__file__).resolve()==LINEAGE/(module.__name__+".py")
    assert e.Actor is p.Actor and e.Own is p.Own and e.Ledger is l.Ledger
    return e,p,l


def emitter():
    lines,used=0,0
    def emit(kind,**fields):
        nonlocal lines,used
        line=json.dumps(dict(kind=kind,**fields),sort_keys=True,separators=(",",":"),allow_nan=False)
        size=len(line.encode("ascii"))+1
        assert size<=8192 and used+size<=131072-256 and lines+1<=100
        print(line,flush=True)
        lines+=1
        used+=size
    return emit


class GapOwn(NamedTuple):
    # Current-only actual gap view; deliberately no previous-command or collection fields.
    tick: int
    reserve: int
    alive: bool
    x_q: int
    vx_q: int
    local_stock: int


class Intent(NamedTuple):
    source: object
    source_index: int
    command: str
    forecast: dict


class Session:
    """One unchanged RSC Actor, with explicit pause and non-ACK re-entry envelope."""
    __slots__=("actor","Own","phase","index","selection","bound","history","decisions","binds","acks","wakes")
    def __init__(self,policy,mount):
        assert type(mount) is policy.Own and mount.tick==0
        self.Own=policy.Own
        self.actor=policy.Actor("candidate",mount)
        self.phase="ACTIVE"
        self.index=0
        self.selection=self.bound=self.history=None
        self.decisions=self.binds=self.acks=self.wakes=0

    def state(self):
        a=self.actor
        return (self.phase,self.index,self.selection,self.bound,self.history,self.decisions,self.binds,
                self.acks,self.wakes,a,a.current,a.pending,a.support,a.grants,a.goal,a.mode,a.finished)

    def propose(self,source):
        assert self.phase=="ACTIVE" and self.selection is self.bound is None
        assert self.actor.current is source and self.actor.pending is None
        assert self.decisions==self.binds==self.acks and self.index==self.acks+self.wakes
        cmd,f=self.actor.propose()  # original normal()/forecast() on current Own or gap-compatible fields
        assert self.actor.pending[0]==cmd and self.actor.pending[1] is f
        self.selection=Intent(source,self.index,cmd,f)
        self.decisions+=1
        return self.selection

    def bind(self,intent):
        assert self.phase=="ACTIVE" and self.selection is intent and self.bound is None
        assert intent.source is self.actor.current and intent.source_index==self.index
        assert self.actor.pending==(intent.command,intent.forecast)
        assert self.actor.pending[1] is intent.forecast and self.decisions==self.binds+1==self.acks+1
        self.selection,self.bound=None,intent
        self.binds+=1

    def ack(self,p):
        assert self.phase=="ACTIVE" and self.selection is None and self.bound is not None
        assert type(p) is self.Own and self.bound.source is self.actor.current
        assert self.bound.command==p.previous and p.tick==self.actor.current.tick+1
        assert self.decisions==self.binds==self.acks+1
        self.actor.consume(p)  # original own-ACK law; gap packet was never consumed as an ACK
        assert self.actor.current is p and self.actor.pending is None
        self.bound=None
        self.acks+=1
        self.index+=1

    def pause(self):
        a=self.actor
        assert self.phase=="ACTIVE" and self.selection is self.bound is a.pending is self.history is None
        assert type(a.current) is self.Own and a.current.tick==1 and a.current.alive and a.current.vx_q==0
        assert a.support==("transient","persistent") and a.grants==0 and not a.finished
        assert self.index==self.decisions==self.binds==self.acks==1 and self.wakes==0
        self.history=(a.current,a.support)  # single actual old receipt and prior support, not unobserved facts
        self.phase="PAUSED"

    def resume(self,p):
        # Fail before any mutation, including for duplicate and stale/fabricated Own.
        a=self.actor
        assert self.phase=="PAUSED" and type(p) is GapOwn and self.history is not None
        prev,support=self.history
        assert prev is a.current and support is a.support and a.pending is self.selection is self.bound is None
        assert prev.alive and prev.tick==1 and prev.vx_q==0 and type(p.tick) is int and p.tick==3
        assert type(p.reserve) is int and p.reserve==prev.reserve-(p.tick-prev.tick) and p.reserve>0
        assert p.alive is True and type(p.x_q) is type(p.vx_q) is int and (p.x_q,p.vx_q)==(prev.x_q,prev.vx_q)
        assert type(p.local_stock) is int and 0<=p.local_stock<=4-a.grants
        assert a.grants==0 and not a.finished and self.wakes==0 and self.index==self.acks==1
        # Actual present own projection replaces old current. Historical support is no longer a current claim.
        a.current,a.support=p,None
        self.index+=1
        self.wakes+=1
        self.phase="ACTIVE"


def raw_meta(w):
    o=w.objects[0]
    return dict(id=o.id,kind=o.kind,type=type(o).__name__,dynamic=o.dynamic,
                agent=o.agent.model_dump(),motion_start=float(o.motion_start).hex(),
                motion=o.model_dump()["motion"])


def marker(w):
    o=w.objects[0]
    return (o.id,o.kind,type(o),o.dynamic,type(o.agent),o.agent.model_dump_json())


def passive_debit(l,t,source,returned,session):
    """Narrow admitted alive/rest/no-intent cut: no fictional H, collection, or expiry."""
    assert session.phase=="PAUSED" and session.selection is session.bound is session.actor.pending is None
    assert t in (2,3) and l.alive and l.reserve>=2 and source==returned and source[3:]==(0,0,0)
    before=l.snapshot()
    after=deepcopy(l)
    assert after is not l and after.snapshot()==before
    after.reserve-=1
    after.spent+=1
    assert l.snapshot()==before and after.alive
    event=dict(event="passive_rest_debit",cost=1,dx_q=0,after=after.snapshot(),no_intent=True)
    return after,[event]


def reject(session,packet,case,w,l,c,emit,t):
    before=(session.state(),w.model_dump_json(),l.snapshot(),c.copy())
    rejected=False
    try:
        session.resume(packet)
    except AssertionError:
        rejected=True
    after=(session.state(),w.model_dump_json(),l.snapshot(),c)
    unchanged=before==after
    # Prove same retained objects as well as values on the only tested idle ingress.
    ident=all(a is b for a,b in zip(before[0],after[0],strict=True))
    emit("e25_negative",case=case,synthetic_ingress=True,packet_type=type(packet).__name__,packet=packet._asdict(),
         rejected=rejected,unchanged=unchanged,identities_unchanged=ident,global_tick=t,
         local_index=session.index,solver_calls=c["solver_call"],projection_count=c["projection"])
    assert rejected and unchanged and ident
    c["negative_ingress"]+=1


def project_gap(e,w,l,t):
    assert t==3 and l.alive
    state=e.physical(w)
    assert state[3:]==(0,0,0)
    return GapOwn(t,l.reserve,l.alive,state[0],state[3],l.stock[int(state[0]==e.B)])


def run():
    emit=emitter()
    c=Counter({k:0 for k in ("owner_constructor","mount","decision","bind","ordinary_ack","projection",
                             "pause","wake","solver_call","solver_return","world_commit","passive","upkeep",
                             "motion_write","relocation","relocated_units","grant","denial","move","expiry","negative_ingress")})
    tm=Counter()
    wall=now()
    phase="source"
    try:
        e,p,L=sources()
        w,l=e.world_for(),L.Ledger(7)
        physics=e.ReferencePhysics()
        mk=marker(w)
        actual_ledgers=[l.snapshot()]
        initial=e.own(w,l,0,"INIT","NONE")
        c["projection"]+=1
        session=Session(p,initial)
        brain=session.actor
        c["owner_constructor"]+=1
        c["mount"]+=1
        emit("e25_mount",global_tick=0,local_index=0,packet=initial._asdict(),
             ledger=l.snapshot(),state=e.physical(w),raw=e.raw(w),metadata=raw_meta(w),goal=brain.goal)
        commands=[]
        passive_ticks=[]
        forecasts=[]
        actual_outcomes=[]
        obs=[]
        for t in range(1,9):
            phase="proposal"
            passive=t in (2,3)
            original_actor=brain
            assert session.actor is brain
            intent=None
            if passive:
                assert session.phase=="PAUSED" and brain.current is session.history[0]
                assert brain.pending is session.selection is session.bound is None
                assert session.index==1 and brain.current.tick==1
                passive_ticks.append(t)
            else:
                source=brain.current
                assert source.tick==t-1 and source.alive
                intent=session.propose(source)
                c["decision"]+=1
                commands.append(intent.command)
                forecasts.append(intent.forecast)
                emit("e25_proposal",global_source=t-1,target_tick=t,local_index=session.index,
                     source_type=type(source).__name__,source=source._asdict(),command=intent.command,
                     forecast=intent.forecast,phase=session.phase)
                session.bind(intent)
                c["bind"]+=1
                emit("e25_bind",global_source=t-1,target_tick=t,local_index=session.index,
                     command=intent.command,exact_source_alias=intent.source is brain.current,
                     exact_pending=intent.forecast is brain.pending[1])
            if t in (1,2):
                phase="external_relocation"
                before=l.snapshot()
                new,event=l.relocate(e.B if t==1 else e.A)
                assert l.snapshot()==before and new.snapshot()==event["after"]
                l=new
                c["relocation"]+=1
                c["relocated_units"]+=event["moved"]
                emit("e25_external_relocation",global_tick=t,before=before,**event,
                     external_schedule_not_owner_action=True,phase=session.phase)
            phase="solver"
            owner_before=session.state()
            source=e.physical(w)
            source_raw=e.raw(w)
            source_dump=w.model_dump_json()
            source_meta=raw_meta(w)
            ledger_before=l.snapshot()
            assert marker(w)==mk
            c["solver_call"]+=1
            if not passive:
                c["motion_write"]+=1  # old step writes exactly one own keyframe for actual selected command
            time_s=(t-1)*e.DT
            emit("e25_solver_start",global_source=t-1,global_return=t,time=time_s,time_hex=float(time_s).hex(),
                 command=None if intent is None else intent.command,passive_live_gap=passive,
                 source_state=source,source_raw=source_raw,source_meta=source_meta,
                 requested_motion_write=not passive,local_index=session.index,ledger_before=ledger_before,
                 counters=c)
            begin=now()
            if passive:
                assert w.objects[0].motion_start==0 and len(w.objects[0].motion)==1
                assert w.objects[0].motion[0].time==0 and w.objects[0].motion[0].velocity==e.ZERO
                target=w.model_copy(deep=True)
                target_dump=target.model_dump_json()
                assert target_dump==source_dump and target is not w
                returned=physics.step(target,time_s)  # never old step(None), which clears the retained track
                assert target.model_dump_json()==target_dump
                expect=None
            else:
                returned,expect=e.step(physics,w,t,intent.command)
            elapsed=now()-begin
            tm["solver_ns"]+=elapsed
            c["solver_return"]+=1
            # Preserve actual raw consequence before subsequent ledger/actor checks.
            emit("e25_solver_return",global_tick=t,returned_raw=e.raw(returned),returned_meta=raw_meta(returned),
                 elapsed_ns=elapsed,passive_live_gap=passive)
            rs=e.physical(returned)
            assert w.model_dump_json()==source_dump and marker(returned)==marker(w)==mk
            assert session.actor is original_actor and session.state()==owner_before
            if passive:
                assert rs==source and returned.model_dump_json()==source_dump
            else:
                assert rs==expect and returned.objects[0].motion_start==time_s
                assert len(returned.objects[0].motion)==1 and returned.objects[0].motion[0].velocity==e.CMDS[intent.command]
            phase="ledger"
            if passive:
                new_l,events=passive_debit(l,t,source,rs,session)
                collection=None
                c["passive"]+=1
            else:
                new_l,events,collection=l.tick(t,intent.command,source,rs)
                c["grant"]+=int(collection=="GRANTED")
                c["denial"]+=int(intent.command=="C" and collection!="GRANTED")
                c["move"]+=int(rs[0]!=source[0])
                c["expiry"]+=int(not new_l.alive)
                actual_outcomes.append(collection)
            assert l.snapshot()==ledger_before
            c["upkeep"]+=1
            w,l=returned,new_l
            c["world_commit"]+=1
            actual_ledgers.append(l.snapshot())
            emit("e25_world_commit",global_tick=t,passive_live_gap=passive,returned_state=rs,
                 ledger_before=ledger_before,events=events,ledger=l.snapshot(),collection=collection,
                 local_index_before_projection=session.index,source_immutable=True,owner_unchanged_during_world=True)
            phase="observe"
            if t==2:
                assert session.phase=="PAUSED" and session.index==1 and brain.current.tick==1
                emit("e25_gap_no_observation",global_tick=t,local_index=session.index,
                     projection=False,action_echo=False,phase=session.phase)
                continue
            durable=w.model_dump_json()
            if t==3:
                packet=project_gap(e,w,l,t)
                c["projection"]+=1
                assert w.model_dump_json()==durable and not hasattr(packet,"previous") and not hasattr(packet,"collection")
                emit("e25_gap_projection",global_tick=t,prospective_local_index=2,packet_type="GapOwn",packet=packet._asdict(),
                     previous_command_absent=True,collection_outcome_absent=True,actual_current=True)
                fake=e.Own(packet.tick,packet.reserve,packet.alive,packet.x_q,packet.vx_q,packet.local_stock,"H","NONE")
                reject(session,fake,"ordinary_Own_not_gap",w,l,c,emit,t)
                reject(session,packet._replace(tick=2),"stale_gap",w,l,c,emit,t)
                prior=session.history
                session.resume(packet)
                assert session.history is prior and prior[0].tick==1 and prior[1]==("transient","persistent")
                assert brain.current is packet and brain.support is None and brain.grants==0 and brain.goal==p.GOAL
                assert session.index==2 and session.actor is original_actor
                c["wake"]+=1
                obs.append((t,session.index,"gap"))
                emit("e25_wake",global_tick=t,local_index=session.index,packet=packet._asdict(),
                     exact_current_alias=True,same_owner=True,prior_retained=prior[0]._asdict(),
                     prior_support=prior[1],current_support=brain.support,ordinary_ack=False)
                reject(session,packet,"duplicate_gap",w,l,c,emit,t)
            else:
                fresh=e.own(w,l,t,intent.command,collection)
                c["projection"]+=1
                assert w.model_dump_json()==durable
                session.ack(fresh)
                c["ordinary_ack"]+=1
                assert brain.current is fresh and brain.pending is None and session.bound is session.selection is None
                obs.append((t,session.index,"ordinary"))
                emit("e25_ordinary_ack",global_tick=t,local_index=session.index,packet=fresh._asdict(),
                     exact_new_alias=True,command=intent.command,support=brain.support,grants=brain.grants)
                if t==1:
                    session.pause()
                    c["pause"]+=1
                    emit("e25_pause",global_tick=t,local_index=session.index,phase=session.phase,
                         prior=session.history[0]._asdict(),support=session.history[1],
                         same_owner=True,pending_clear=True,explicit_external_schedule=True)
        assert session.actor is brain and brain.finished and brain.current.tick==8 and brain.current.alive
        assert session.decisions==session.binds==session.acks==6 and session.wakes==1 and session.index==7
        assert session.history[0].tick==1 and session.history[1]==("transient","persistent")
        expected_counts=Counter(owner_constructor=1,mount=1,decision=6,bind=6,ordinary_ack=6,projection=8,
                                 pause=1,wake=1,solver_call=8,solver_return=8,world_commit=8,passive=2,upkeep=8,
                                 motion_write=6,relocation=2,relocated_units=8,grant=2,denial=1,move=0,expiry=0,negative_ingress=3)
        ledger6=lambda x:(x["reserve"],x["body"],*x["stock"],x["spent"],x["corpse"])
        actual6=[ledger6(x) for x in actual_ledgers]
        expected6=[(7,2,4,0,0,0),(6,2,0,4,1,0),(5,2,4,0,2,0),(4,2,4,0,3,0),
                   (4,2,3,0,4,0),(4,2,2,0,5,0),(3,2,2,0,6,0),(2,2,2,0,7,0),(1,2,2,0,8,0)]
        witness=(actual6==expected6 and commands==["C","C","C","H","H","H"]
                 and passive_ticks==[2,3] and actual_outcomes==["NO_STOCK","GRANTED","GRANTED","NONE","NONE","NONE"]
                 and c==expected_counts)
        tm["wall_ns"]=now()-wall
        emit("e25_summary",result="E25_LIVE_OWNER_GAP_COMPLETE_PENDING_EXTERNAL_AUDIT",
             witness="MATCH" if witness else "MISMATCH",counts=c,timing=tm,ledgers=actual6,
             passive_ticks=passive_ticks,commands=commands,outcomes=actual_outcomes,observation_sequence=obs,
             prior_t1_retained=True,same_owner=True,old_panel_run=False,original_actor_methods_used=True,one_new_gap_current=True,
             final_global_tick=8,final_local_index=7,beyond_horizon="UNKNOWN")
    except Exception as error:
        try:
            emit("e25_incomplete",phase=phase,error_type=type(error).__name__,counts=c,next="UNKNOWN")
        except Exception:
            pass
        raise
