"""E44 actual stopped live cut and fresh continuation; no worker rerun."""
from hashlib import sha256
from pathlib import Path
import base64
import os
import resource
import stat
import sys
import time

ROOT=Path("/src")
STAGE="research/rd01/cold_retask"
EXACT={
    "research/rd01/live_target_retask/retask_session.py":"9738232ee8d9a87d5e00ae82f59de2e82cda82f3c397b0a07f90f55ab72d6210",
    "research/rd01/segmented_headless_session/session_segments.py":"3d92ad08a4419f923e18b0aa57fdc0b2b0af086726a0830df60d82abb56570e4",
    "research/i1_headless_session/session.py":"b1296bc8d4ef66fd5bc9344e13de6b8dd54e8cd5f317e7dda14b0735dcf33147",
    "research/i1_shared_individual_loop/shared_loop.py":"2c8556f267798f63b17273f74ff329654045c66b33005d5f8c9c09a7edd64388",
    "research/i1_local_encounter_loop/encounter.py":"ee6db08b3e0ec29da8bed5d8ec2bb2326756ba6ea1e7a0972c1ba5d785df76c8",
    "research/i1_cloud_integration_review/passive_range.py":"4148d00bb183cb200fa8a02309df886314d555b6592475665bcfae61583a0220",
    "research/i1_cloud_integration_review/run_passive_check.py":"6a8d8a6bf6a42c7deb9d69deaea82438409aac2152654c51bcdf6b15374c82e1",
}


def source_check():
    rows={}
    for line in (ROOT/STAGE/"SOURCE_SHA256").read_text(encoding="ascii").splitlines():
        h,name=line.split("  ")
        assert len(h)==64 and all(c in "0123456789abcdef" for c in h)
        assert not Path(name).is_absolute() and ".." not in Path(name).parts and name not in rows
        assert sha256((ROOT/name).read_bytes()).hexdigest()==h
        rows[name]=h
    assert sum(n.startswith("genesis_lite/") and n.endswith(".py") for n in rows)==115
    assert all(rows[name]==digest for name,digest in EXACT.items())
    assert all(STAGE+"/"+f in rows for f in ("PREREG.md","run.py","checkpoint.py","extract.py","run_batch.sh"))


def no_project():
    assert not any(n=="genesis_lite" or n.startswith("genesis_lite.") for n in sys.modules)
    assert all(n not in sys.modules for n in ("session","shared_loop","encounter","passive_range","session_segments",
                                            "retask_session","numpy","torch","pydantic"))


def read_checkpoint(cap):
    assert os.listdir("/input")==["checkpoint.json"]
    path="/input/checkpoint.json"
    assert os.statvfs(path).f_flag & os.ST_RDONLY
    with os.fdopen(os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK),"rb") as f:
        s=os.fstat(f.fileno())
        assert stat.S_ISREG(s.st_mode) and stat.S_IMODE(s.st_mode)==0o400 and 0<s.st_size<=cap
        raw=f.read(cap+1)
        assert len(raw)==s.st_size
        return raw


def private(s):
    return [dict(port=port,kind=a.kind,goals=list(a.goals),cursor=a.cursor,
                 last=a.last.hex(),last_action=a.last_action)
            for port,a in zip(("A","B"),s.actors,strict=True)]


def record(s,event,schema):
    return dict(schema=schema,phase=s.phase,total=s.total,tick=s.loop.tick,
                world_json=s.loop.world.model_dump_json(),
                queued=[p.hex() for p in s.loop.packets],private=private(s),
                counts=dict(s.counts),solver_and_projection_ns=s.solver_and_projection_ns,
                retask=event)


def produce():
    from checkpoint import SCHEMA,canonical,decode
    from retask_session import RetaskSession
    from session_segments import snapshot,identical,emit,raw4
    from shared_loop import state
    s=RetaskSession(0,8,5)
    assert s.advance_budget(2)==("PAUSED",2,3)
    assert state(s.loop.world)==(0,22,0,64) and s.actors[1].cursor==1
    queue=s.loop.packets
    old=s.actors[1].goals
    assert old==(2,8)
    next_goals=s.retask_b_final(0,2)
    assert next_goals==(2,0) and s.loop.packets is queue and s.actors[1].goals is next_goals
    event=dict(tick=s.loop.tick,prior=list(old),next=list(next_goals),cursor=s.actors[1].cursor)
    before=snapshot(s)
    data=canonical(record(s,event,SCHEMA))
    digest=sha256(data).hexdigest()
    assert canonical(decode(data,digest))==data and identical(s,before)
    emit("e44_save",phase=s.phase,tick=s.loop.tick,remaining=3,state_q64=state(s.loop.world),
         raw_x_v_hex=raw4(s.loop.world),world_sha256=sha256(s.loop.world.model_dump_json().encode("ascii")).hexdigest(),
         queued=[p.hex() for p in queue],private=private(s),counts=dict(s.counts),
         retask=event,digest=digest,bytes=len(data),no_new_observation=True,no_new_step=True)
    chunks=(len(data)+3071)//3072
    assert 1<=chunks<=6
    for j in range(chunks):
        part=data[j*3072:(j+1)*3072]
        emit("checkpoint_chunk",index=j+1,count=chunks,bytes=len(data),sha256=digest,
             data=base64.b64encode(part).decode("ascii"))
    assert identical(s,before)
    emit("producer_complete",result="E44_PREFIX_CUT2_ONLY",tick=2,sha256=digest,
         bytes=len(data),count=chunks,next="UNEXECUTED_SUFFIX")


def restore(obj):
    from collections import Counter
    from genesis_lite.world.contracts import World
    from genesis_lite.world.physics import ReferencePhysics
    from retask_session import RetaskSession
    from session import SessionIndividual
    from shared_loop import SharedLoop,admit,decode,state
    from checkpoint import canonical
    encoded=obj["world_json"]
    world=World.model_validate_json(encoded)
    assert world.model_dump_json()==encoded
    admit(world,initial=False)
    # No Session / SharedLoop initializers: both would generate fresh t0
    # packets. Allocate exact admitted shape, rebind saved private state only.
    loop=SharedLoop.__new__(SharedLoop)
    loop.world=world
    loop.solver=ReferencePhysics()
    loop.tick=obj["tick"]
    loop.packets=tuple(bytes.fromhex(p) for p in obj["queued"])
    actors=[]
    for p in obj["private"]:
        a=SessionIndividual.__new__(SessionIndividual)
        a.kind=p["kind"]
        a.goals=tuple(p["goals"])
        a.cursor=p["cursor"]
        a.last=bytes.fromhex(p["last"])
        a.last_action=p["last_action"]
        actors.append(a)
    s=RetaskSession.__new__(RetaskSession)
    s.loop=loop
    s.actors=tuple(actors)
    s.total=obj["total"]
    s.phase=obj["phase"]
    s.counts=Counter(obj["counts"])
    s.solver_and_projection_ns=obj["solver_and_projection_ns"]
    assert s.actors[0] is not s.actors[1] and state(world)==(0,22,0,64)
    for a,p in zip(s.actors,loop.packets,strict=True):
        assert a.last is not p and decode(a.last)[0]==1 and decode(p)[0]==2
        assert decode(p)[-1]==a.last_action
    assert canonical(record(s,obj["retask"],obj["schema"]))==canonical(obj)
    return s


def consume(obj,raw,digest):
    from checkpoint import canonical,FINAL,PREFIX
    from session_segments import emit,raw4
    from shared_loop import state,decode
    s=restore(obj)
    cut=s.loop.packets
    actors=s.actors
    solver=s.loop.solver
    prior=tuple(a.last for a in actors)
    emit("e44_restore",phase=s.phase,tick=s.loop.tick,state_q64=state(s.loop.world),
         raw_x_v_hex=raw4(s.loop.world),world_sha256=sha256(s.loop.world.model_dump_json().encode("ascii")).hexdigest(),
         queued=[p.hex() for p in cut],private=private(s),counts=dict(s.counts),retask=obj["retask"],
         digest=digest,exact_checkpoint_roundtrip=True,queued_unconsumed=True,
         no_mount=True,no_projection=True,no_action=True,no_step=True)
    # Same exact live Session method consumes the two restored queued bytes at t2.
    # The evaluator's paper stale goal comparison is logged only after actual work.
    assert s.advance_budget(3)==("READY_FINISH",5,0)
    assert s.actors is actors and s.loop.solver is solver
    assert all(a.last is not c and a.last is not p for a,c,p in zip(actors,cut,prior,strict=True))
    assert state(s.loop.world)==(0,18,0,0) and [decode(p)[0] for p in s.loop.packets]==[5,5]
    done=s.finish()
    assert s.phase=="CLOSED" and s.counts==FINAL
    assert all(a.last is p for a,p in zip(actors,s.loop.packets,strict=True))
    assert s.actors[0].goals==(0,) and s.actors[1].goals==(2,0) and s.actors[1].cursor==1
    assert [r["goal_at_rest"] for r in done]==[True,True]
    assert canonical(obj)==raw and sha256(raw).hexdigest()==digest
    emit("consumer_complete",result="E44_NEW_SUFFIX_PENDING_EXTERNAL_AUDIT",tick=5,
         digest=digest,cumulative_counts=dict(s.counts),
         new_counts={k:s.counts[k]-PREFIX[k] for k in FINAL},retask=obj["retask"],
         final_state_q64=state(s.loop.world),raw_x_v_hex=raw4(s.loop.world),
         final_packets=[p.hex() for p in s.loop.packets],final_private=private(s),
         goal_at_rest=[r["goal_at_rest"] for r in done],same_restored_solver_actors=True,
         same_checkpoint=True,source_t2_B=cut[1].hex(),
         stale_goal8_paper_action=1,updated_goal0_paper_action=-1,
         actual_unselected="NOT_RUN",beyond_horizon="UNKNOWN",clearance="UNKNOWN")


if __name__=="__main__":
    start=time.monotonic()
    sys.path.insert(0,"/src/research/i1_cloud_integration_review")
    from run_passive_check import boundary
    boundary()
    assert __debug__ and sys.version_info[:3]==(3,12,16) and os.sched_getaffinity(0)=={0}
    no_project()
    for root,dirs,files in os.walk("/src/research"):
        assert "originals" not in dirs
        assert not {"producer.log","consumer.log","actual.log","checkpoint.json","RESULT.md"}.intersection(files)
    args=sys.argv[1:]
    assert args in (["--preflight"],["--produce"]) or len(args)==2 and args[0]=="--consume"
    if args[0]!="--consume":
        assert not os.path.exists("/input")
    source_check()
    if args==["--preflight"]:
        print("PREFLIGHT ONLY; no project imports",flush=True)
        sys.exit(0)
    sys.path.insert(0,"/src/"+STAGE)
    if args[0]=="--consume":
        from checkpoint import CAP,decode,rejected_copies,canonical
        raw=read_checkpoint(CAP)
        obj=decode(raw,args[1])
        for negative in rejected_copies(raw,args[1]):
            print(canonical(dict(kind="preprojection_rejection",**negative)).decode("ascii"),flush=True)
        assert raw==read_checkpoint(CAP) and canonical(obj)==raw
        no_project()
    sys.path[:0]=["/src","/src/research/rd01/live_target_retask","/src/research/rd01/segmented_headless_session",
                  "/src/research/i1_headless_session","/src/research/i1_shared_individual_loop","/src/research/i1_local_encounter_loop"]
    import numpy
    import pydantic
    assert numpy.__version__=="2.3.5" and pydantic.__version__=="2.13.4"
    import retask_session
    for name in ("retask_session","session_segments","session","shared_loop","encounter","passive_range"):
        path=next(p for p in EXACT if p.endswith("/"+name+".py"))
        assert Path(sys.modules[name].__file__)==ROOT/path
    if args==["--produce"]:
        produce()
    else:
        consume(obj,raw,args[1])
    assert "torch" not in sys.modules
    metrics=f"peak_rss_kib={resource.getrusage(resource.RUSAGE_SELF).ru_maxrss} elapsed_s={time.monotonic()-start:.9f}"
    assert len(metrics.encode("ascii"))+1<=128
    print(metrics,flush=True)
