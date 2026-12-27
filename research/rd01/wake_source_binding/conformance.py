"""One archived-custody conformance; no world, old physics, or actual actions."""
import hashlib
import json
from pathlib import Path
import sys
from collections import Counter

import policy as old_policy
from joint_world import Session, GapOwn
from wake_binding import BoundSession

HERE = Path(__file__).resolve().parent
EXPECTED = "42710f6654b8535d380b5219414224559309d69a0b7b4b7a834e9e4a337bc997"

def emit(kind, **kw):
    row = json.dumps(dict(kind=kind, **kw), sort_keys=True, separators=(",",":"), allow_nan=False)
    assert len(row) <= 8192
    print(row, flush=True)

def conformance():
    raw = (HERE/"archived_cut.jsonl").read_bytes()
    assert len(raw)==2547 and hashlib.sha256(raw).hexdigest()==EXPECTED
    mount, ack, pause, commit, projected, wake = map(json.loads, raw.splitlines())
    assert [(r["kind"],r["global_tick"]) for r in (mount,ack,pause,commit,projected,wake)] == [
        ("e25_mount",0),("e25_ordinary_ack",1),("e25_pause",1),("e25_world_commit",3),
        ("e25_gap_projection",3),("e25_wake",3)]
    assert ack["command"]=="C" and ack["support"]==pause["support"]==["transient","persistent"]
    assert pause["prior"]==ack["packet"] and pause["pending_clear"] is True
    assert commit["passive_live_gap"] is True and commit["collection"] is None
    l = commit["ledger"]
    assert l["total"]==sum((l["reserve"],l["body"],*l["stock"],l["spent"],l["corpse"]))==13
    assert commit["returned_state"]==[0,0,64,0,0,0]
    assert projected["actual_current"] is True and projected["packet_type"]=="GapOwn"
    assert projected["previous_command_absent"] and projected["collection_outcome_absent"]
    actual = projected["packet"]
    assert actual==wake["packet"]==dict(tick=3,reserve=l["reserve"],alive=True,x_q=0,vx_q=0,local_stock=l["stock"][0])
    assert wake["prior_retained"]==ack["packet"] and wake["current_support"] is None
    c = Counter()
    def reconstruct(cls, label):
        s = cls(old_policy,old_policy.Own(**mount["packet"]))
        c["archive_mount"]+=1
        intent = s.propose(s.actor.current)
        assert intent.command=="C"
        c["archive_prefix_select"]+=1
        s.bind(intent)
        c["archive_prefix_bind"]+=1
        s.ack(old_policy.Own(**ack["packet"]))
        c["archive_prefix_ack"]+=1
        assert list(s.actor.support)==ack["support"]
        s.pause()
        c["archive_pause"]+=1
        emit("archive_prefix",label=label,command=intent.command,own=s.actor.current._asdict(),
             support=s.actor.support,local_index=s.index,actual_reconstructed=True,new_world_steps=0)
        return s
    old = reconstruct(Session,"old_counterexample")
    wrong = GapOwn(**dict(actual,local_stock=0))
    old.resume(wrong)
    assert old.actor.current is wrong and old.actor.support is None
    b = old.propose(wrong)
    assert b.command=="H"
    c["old_wrong_accepted"]+=1
    c["copy_only_postwake_select"]+=1
    emit("old_wrong_accepted",synthetic=True,packet=wrong._asdict(),next_copy_only_command=b.command,
         actual_action=False,new_world_steps=0)
    s = reconstruct(BoundSession,"bound_candidate")
    p = GapOwn(**actual)
    # New opaque token represents the archived evaluator cut, not old runtime identity.
    cut = object()
    foreign_cut = object()
    equal_copy = GapOwn(*p)
    assert p==equal_copy and p is not equal_copy
    stale = p._replace(tick=2)
    ordinary = old_policy.Own(p.tick,p.reserve,p.alive,p.x_q,p.vx_q,p.local_stock,"H","NONE")
    def reject(label, fn):
        before=s.state()
        rejected=False
        try:
            fn()
        except AssertionError:
            rejected=True
        after=s.state()
        unchanged=before==after and all(x is y for x,y in zip(before,after,strict=True))
        emit("negative",case=label,synthetic=True,rejected=rejected,unchanged=unchanged,
             phase=s.phase,local_index=s.index,stage_present=s._wake_stage is not None)
        assert rejected and unchanged
        c["candidate_negative"]+=1
    reject("before_stage",lambda:s.resume(p,cut))
    reject("stale_stage",lambda:s.stage_wake(stale,cut))
    reject("ordinary_stage",lambda:s.stage_wake(ordinary,cut))
    s.stage_wake(p,cut)
    c["candidate_stage"]+=1
    assert s._wake_stage[0] is p and s._wake_stage[1] is cut and s.actor.current.tick==1
    emit("staged",packet=p._asdict(),local_index=s.index,phase=s.phase,archive_cut=3)
    reject("duplicate_stage",lambda:s.stage_wake(p,cut))
    reject("wrong_stock",lambda:s.resume(wrong,cut))
    reject("equal_copy",lambda:s.resume(equal_copy,cut))
    reject("wrong_cut",lambda:s.resume(p,foreign_cut))
    reject("stale_resume",lambda:s.resume(stale,cut))
    reject("ordinary_resume",lambda:s.resume(ordinary,cut))
    prior=s.history
    s.resume(p,cut)
    c["candidate_accept"]+=1
    assert s.actor.current is p and s.history is prior and s.actor.support is None
    assert s._wake_stage is None and s.wakes==1 and s.index==2 and s.phase=="ACTIVE"
    emit("accepted",packet=p._asdict(),current_alias=True,stage_consumed=True,
         prior_retained=True,ordinary_ack=False,local_index=s.index)
    reject("duplicate_wake",lambda:s.resume(p,cut))
    b=s.propose(p)
    assert b.command=="C"
    c["copy_only_postwake_select"]+=1
    emit("next_copy_only",command=b.command,forecast=b.forecast,actual_action=False,new_world_steps=0)
    assert c==Counter(archive_mount=2,archive_prefix_select=2,archive_prefix_bind=2,archive_prefix_ack=2,
                      archive_pause=2,old_wrong_accepted=1,copy_only_postwake_select=2,
                      candidate_negative=10,candidate_stage=1,candidate_accept=1)
    assert "genesis_lite" not in sys.modules and "torch" not in sys.modules
    emit("summary",result="E29_ARCHIVED_WAKE_BINDING_COMPLETE_PENDING_EXTERNAL_AUDIT",counts=c,
         actual_old_world_steps=0,actual_new_world_steps=0,actual_new_projection=0,actual_new_action=0,
         source_sha256=EXPECTED,archive_cut=3,old_wrong_copy_only="H",bound_correct_copy_only="C")
