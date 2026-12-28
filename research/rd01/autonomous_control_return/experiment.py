"""E119 fresh INIT, one movement child, voluntary END and terminal native suffix."""
from base64 import b64encode
from hashlib import sha256
from contract import canon,h,parse,view,validate_checkpoint,controller_root,binding,CHUNK

def hook(n):
    anchors={}
    original=n.emit
    def actual(row,limit=n.ROW_CAP):
        original(row,limit)
        if row.get("kind") in ("precommit","return"):
            assert row["kind"] not in anchors
            anchors[row["kind"]]=h(row)
    n.emit=actual
    return anchors

def deep(v):return tuple(deep(x) for x in v) if type(v) is list else v

def restore(n,c):
    w=n.World.model_validate(c["world"])
    assert canon(n.value(w))==canon(c["world"]) and n.whash(w)==c["world_sha"] and canon(n.raw(w))==canon(c["raw"])
    n.admit(w,(True,True))
    l=dict(c["ledger"])
    for k in ("reserve_tokens","locked_tokens","available","retired","missed","resolved"):l[k]=deep(l[k])
    for k in ("paid","waste","offsite"):l[k]=tuple(n.Paid(*v) for v in l[k])
    l["grants"]=tuple(n.Grant(*v) for v in l["grants"])
    p=l["process"];l["process"]=None if p is None else n.Process(p[0],p[1],tuple(n.Paid(*v) for v in p[2]),tuple(n.Paid(*v) for v in p[3]))
    p=l["pending"];l["pending"]=None if p is None else n.Pending(p[0],p[1],tuple(n.Paid(*v) for v in p[2]))
    p=l["release"];l["release"]=None if p is None else n.Release(p[0],p[1],p[2],deep(p[3]))
    l=n.Ledger(**l)
    assert n.ledger_hash(l)==c["ledger_sha"] and canon(n.snapshot(l))==canon(c["ledger"])
    own=[]
    for o in c["own"]:
        d=dict(o);d["pv"]=deep(d["pv"])
        d["channels"]=tuple(n.Channel(**{**v,"rays":deep(v["rays"])}) for v in d["channels"])
        own.append(n.Own(**d))
    s=n.Session.__new__(n.Session)
    s.w,s.l,s.own=w,l,tuple(own)
    s.physics=n.ReferencePhysics()
    assert c["controller"]["mode"]=="EXTERNAL"
    s.control_mode="EXTERNAL";s.end_command_sha=None
    s.rays,s.local=deep(c["rays"]),deep(c["local"])
    s.initial_passive=deep(c["initial_passive"])
    s.tick,s.native_calls,s.callbacks,s.receipts,s.ray_count,s.terminal_receipts=c["guard"][:6]
    s.role_patches=list(c["role_patches"]);s.terminal_raw=dict(c["terminal_raw"])
    s.action_counts=dict(c["action_counts"]);s.outcome_counts=dict(c["outcome_counts"])
    assert canon(s.read_guard())==canon(c["guard"])
    assert s.local==n.reach(w,s.rays,(True,True))
    for i,p in enumerate(s.own):assert p==n.packet(w,l,s.rays,s.local,i,p.previous,p.maintenance,p.grant)
    return s

def export(n,s,freeze,source,ctrl,anchor,parent,accepted,continuing):
    assert s.control_mode==ctrl["mode"]=="EXTERNAL" and s.tick in (0,1)
    v=view(n.own_data(s.own[0]))
    if not continuing:v["menu"]=[]
    assert len(canon(v))<=2048
    cp=None;want=None
    if continuing:
        data=canon(dict(schema="E119-current-v1",freeze=freeze,source_manifest=source,
            phase="POSTCOMMIT_PREDECISION",tick=s.tick,owner_pending="NONE",env_pending=s.l.pending is not None,
            world=n.value(s.w),world_sha=n.whash(s.w),raw=n.raw(s.w),ledger=n.snapshot(s.l),ledger_sha=n.ledger_hash(s.l),
            own=[n.own_data(p) for p in s.own],own_sha=[n.h(n.own_data(p)) for p in s.own],
            rays=s.rays,local=s.local,initial_passive=s.initial_passive,guard=s.read_guard(),
            role_patches=s.role_patches,terminal_raw=s.terminal_raw,action_counts=s.action_counts,outcome_counts=s.outcome_counts,
            controller=ctrl,parent_checkpoint_sha256=parent,accepted_command_sha256=accepted,
            anchor=dict(pre_sha256=anchor.get("precommit"),return_sha256=anchor.get("return"))))
        if len(data)>16384:
            n.stop("RESOURCE_CENSOR",reason="CHECKPOINT_BYTES",checkpoint_bytes=len(data),checkpoint_cap=16384,
                   tick=s.tick,world_sha256=n.whash(s.w),ledger_sha256=n.ledger_hash(s.l),
                   anchor=dict(pre_sha256=anchor.get("precommit"),return_sha256=anchor.get("return")))
        want=sha256(data).hexdigest()
        cp=validate_checkpoint(data,want,freeze,source)
        count=(len(data)+CHUNK-1)//CHUNK
        assert 1<=count<=6
        n.emit(dict(kind="checkpoint_meta",sha256=want,bytes=len(data),chunks=count))
        for i in range(count):
            n.emit(dict(kind="checkpoint_chunk",index=i,chunks=count,sha256=want,
                        data=b64encode(data[i*CHUNK:(i+1)*CHUNK]).decode("ascii")))
        n.emit(dict(kind="checkpoint_end",sha256=want,bytes=len(data),chunks=count))
    n.emit(dict(kind="public_A_view",view=v,view_sha256=h(v),
                checkpoint_sha256=want,opaque_binding_sha256=None if cp is None else binding(cp,want,h(v))))
    return want

def run_init(freeze,source):
    import native_variant as n
    n.law();s=n.Session()
    assert s.tick==s.native_calls==s.callbacks==0
    ctrl=controller_root(freeze,source,n.whash(s.w),n.ledger_hash(s.l),n.h(n.own_data(s.own[0])))
    want=export(n,s,freeze,source,ctrl,{},None,None,True)
    n.emit(dict(kind="summary",result="E119_INIT_COMPLETE_PENDING_AUDIT",tick=0,checkpoint_sha256=want,new_native_calls=0),8192)

def run_child(c,want,command,chash,freeze,source):
    assert c["tick"]==0 and command["schema"]=="E119-A-command-v1"
    import native_variant as n
    from copy import deepcopy
    anchor=hook(n);s=restore(n,c)
    n.emit(dict(kind="restore",checkpoint_sha256=want,guard=s.read_guard(),new_init=False,new_native_calls=0,new_actor_calls=0))
    n.emit(dict(kind="external_staged",command_sha256=chash,owner="A",source_tick=s.tick))
    s.step(command,chash)
    ctrl=deepcopy(c["controller"])
    event=dict(kind="external_event",schema="E119-command-event-v1",session_id=ctrl["session_id"],owner="A",tick=s.tick,
               parent_checkpoint_sha256=want,command_sha256=chash,source_own_sha256=c["own_sha"][0],
               return_world_sha256=n.whash(s.w),return_ledger_sha256=n.ledger_hash(s.l),
               return_own_sha256=[n.h(n.own_data(p)) for p in s.own],
               pre_sha256=anchor["precommit"],return_sha256=anchor["return"])
    ctrl["count"]+=1;ctrl["consumed"].append([chash,command["nonce"]]);ctrl["last_event"]=h(event)
    n.emit(event)
    assert s.tick==1
    continuing=all(n.alive(s.l,i) for i in range(2))
    out=export(n,s,freeze,source,ctrl,anchor,want,chash,continuing)
    n.emit(dict(kind="summary",result="E119_CHILD_COMPLETE_PENDING_AUDIT",tick=s.tick,checkpoint_sha256=out,
                new_native_calls=1,active=[n.alive(s.l,i) for i in range(2)],event_sha256=h(event)),8192)

def control_state(n,s):
    # All persisted non-authority state, including actual private projections.
    # Serialized before and after the pure handback, no new sensing/calls.
    return dict(world=n.value(s.w),ledger=n.snapshot(s.l),own=[n.own_data(p) for p in s.own],
                raw=n.raw(s.w),rays=s.rays,local=s.local,guard=s.read_guard(),
                initial_passive=s.initial_passive,role_patches=s.role_patches,terminal_raw=s.terminal_raw,
                action_counts=s.action_counts,outcome_counts=s.outcome_counts)

def run_end(c,want,command,chash,freeze,source):
    assert c["tick"]==1 and command["schema"]=="E119-A-end-v1" and command["action"]=="END_CONTROL"
    import native_variant as n
    s=restore(n,c)
    n.emit(dict(kind="restore",checkpoint_sha256=want,guard=s.read_guard(),new_init=False,new_native_calls=0,new_actor_calls=0))
    before=canon(control_state(n,s));state=parse(before)
    assert canon({k:c[k] for k in state})==before
    assert s.control_mode=="EXTERNAL" and s.end_command_sha is None
    s.end_control(command,chash)
    assert s.control_mode=="NATIVE" and s.end_command_sha==chash
    after=canon(control_state(n,s));assert before==after
    event=dict(kind="control_return",schema="E119-control-return-v1",session_id=c["controller"]["session_id"],
               owner="A",tick=s.tick,parent_checkpoint_sha256=want,command_sha256=chash,
               source_own_sha256=c["own_sha"][0],old_mode="EXTERNAL",new_mode="NATIVE",
               before_guard=state["guard"],after_guard=s.read_guard(),before_raw=state["raw"],after_raw=n.raw(s.w),
               before_state_sha256=sha256(before).hexdigest(),after_state_sha256=sha256(after).hexdigest(),
               new_native_calls=0,new_actor_calls=0,new_receipts=0,new_rays=0)
    n.emit(event)
    # No movement command, external menu, checkpoint, or reinitialization here.
    while s.tick<5 and all(n.alive(s.l,i) for i in range(2)):
        s.step(None,None)
    assert s.tick<=5 and s.native_calls==s.tick
    n.emit(dict(kind="summary",result="E119_END_COMPLETE_PENDING_AUDIT",tick=s.tick,
                checkpoint_sha256=None,event_sha256=h(event),guard=s.read_guard(),
                new_native_calls=s.tick-1,new_actor_calls=2*(s.tick-1),
                active=[n.alive(s.l,i) for i in range(2)]),8192)
