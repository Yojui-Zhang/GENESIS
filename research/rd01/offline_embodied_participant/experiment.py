"""E114 bounded actual producer or one accepted external child."""
from base64 import b64encode
from hashlib import sha256
from contract import canon,h,view,validate_checkpoint,validate_command,controller_root,binding,CHUNK

def anchor_hook(n):
    rows={}
    original=n.emit
    def actual(row,limit=n.ROW_CAP):
        original(row,limit)
        if row.get("kind") in ("precommit","return"):
            rows[row["kind"]]=h(row)
    n.emit=actual
    return rows

def export(n,s,freeze,source,anchor,parent,accepted,continuing):
    v=view(n.own_data(s.own[1]))
    assert len(canon(v))<=2048
    cp=None;want=None
    if continuing:
        data=canon(dict(schema="E114-current-v1",freeze=freeze,source_manifest=source,
            phase="POSTCOMMIT_PREDECISION",tick=s.tick,world=n.value(s.w),world_sha=n.whash(s.w),
            raw=n.raw(s.w),ledger=n.snapshot(s.l),ledger_sha=n.ledger_hash(s.l),
            own=[n.own_data(p) for p in s.own],own_sha=[n.h(n.own_data(p)) for p in s.own],
            rays=s.rays,local=s.local,initial_passive=s.initial_passive,guard=s.read_guard(),
            role_patches=s.role_patches,terminal_raw=s.terminal_raw,action_counts=s.action_counts,
            outcome_counts=s.outcome_counts,leases=s.leases,controller=s.controller,
            parent_checkpoint_sha256=parent,accepted_command_sha256=accepted,
            anchor=dict(pre_sha256=anchor["precommit"],return_sha256=anchor["return"])))
        want=sha256(data).hexdigest()
        cp=validate_checkpoint(data,want,freeze,source)
        count=(len(data)+CHUNK-1)//CHUNK
        assert 1<=count<=6
        n.emit(dict(kind="checkpoint_meta",sha256=want,bytes=len(data),chunks=count))
        for i in range(count):
            n.emit(dict(kind="checkpoint_chunk",index=i,chunks=count,sha256=want,
                        data=b64encode(data[i*CHUNK:(i+1)*CHUNK]).decode("ascii")))
        n.emit(dict(kind="checkpoint_end",sha256=want,bytes=len(data),chunks=count))
    n.emit(dict(kind="public_B_view",view=v,view_sha256=h(v),
                checkpoint_sha256=want,opaque_binding_sha256=None if cp is None else binding(cp,want,h(v))))
    return want

def deep(v):return tuple(deep(x) for x in v) if type(v) is list else v

def restore(n,c,want):
    w=n.World.model_validate(c["world"])
    assert canon(n.value(w))==canon(c["world"]) and n.whash(w)==c["world_sha"]
    assert canon(n.raw(w))==canon(c["raw"])
    n.admit(w,(True,True))
    l=n.Ledger(**{k:deep(v) for k,v in c["ledger"].items()})
    assert canon(n.snapshot(l))==canon(c["ledger"]) and n.ledger_hash(l)==c["ledger_sha"]
    own=[]
    for o in c["own"]:
        d=dict(o);d["pv"]=deep(d["pv"])
        d["channels"]=tuple(n.Channel(**{**ch,"rays":deep(ch["rays"])}) for ch in d["channels"])
        own.append(n.Own(**d))
    s=n.Session.__new__(n.Session)
    s.w,s.l,s.own=w,l,tuple(own)
    s.physics=n.ReferencePhysics()
    s.rays,s.local=deep(c["rays"]),deep(c["local"])
    s.initial_passive=deep(c["initial_passive"])
    s.tick,s.native_calls,s.callbacks,s.receipts,s.ray_count,s.terminal_receipts=c["guard"][:6]
    s.leases=tuple(c["leases"])
    (s.track_writes,s.ordinary_acks,s.passive_observations,s.rest_entries,s.rest_wakes,s.retained_slots)=c["guard"][9][1:]
    s.role_patches=list(c["role_patches"]);s.terminal_raw=dict(c["terminal_raw"])
    s.action_counts=dict(c["action_counts"]);s.outcome_counts=dict(c["outcome_counts"])
    s.controller=c["controller"];s.parent_cp_sha=want
    assert canon(s.read_guard())==canon(c["guard"])
    assert s.local==n.reach(w,s.rays,(True,True))
    for i,p in enumerate(s.own):
        assert p==n.packet(w,l,s.rays,s.local,i,p.previous,p.maintenance,p.grant)
        if s.leases[i] is not None:n.monitor_rest(p,s.leases[i],n.track_for(w,i))
    return s

def run_producer(freeze,source):
    import native_variant as n
    anchor=anchor_hook(n)
    n.law();s=n.Session();s.advance(4)
    assert s.tick==4 and all(n.alive(s.l,i) for i in range(2))
    assert s.leases==(None,None) and s.l.reserves==(1,1) and all(p.maintenance=="PAID" for p in s.own)
    s.controller=controller_root(freeze,source,n.whash(s.w),n.ledger_hash(s.l),n.h(n.own_data(s.own[1])))
    want=export(n,s,freeze,source,anchor,None,None,True)
    n.emit(dict(kind="summary",result="E114_PRODUCER_COMPLETE_PENDING_AUDIT",tick=s.tick,
                checkpoint_sha256=want,guard=s.read_guard(),controller=s.controller,new_native_calls=4),8192)

def run_child(c,want,command,chash,freeze,source):
    import native_variant as n
    anchor=anchor_hook(n)
    s=restore(n,c,want)
    n.emit(dict(kind="restore",checkpoint_sha256=want,guard=s.read_guard(),controller=s.controller,
                new_init=False,new_native_calls=0,new_actor_calls=0),8192)
    n.emit(dict(kind="external_staged",command_sha256=chash,owner="B",source_tick=s.tick),8192)
    s.step(external=command)
    continuing=s.tick<8 and all(n.alive(s.l,i) for i in range(2))
    out=export(n,s,freeze,source,anchor,want,chash,continuing)
    n.emit(dict(kind="summary",result="E114_CHILD_COMPLETE_PENDING_AUDIT",tick=s.tick,checkpoint_sha256=out,
                parent_checkpoint_sha256=want,command_sha256=chash,guard=s.read_guard(),controller=s.controller,
                active=[n.alive(s.l,i) for i in range(2)],new_native_calls=1),8192)
