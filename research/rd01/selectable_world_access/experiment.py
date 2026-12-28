"""E111 one actual fresh consumer from original exact E108 checkpoint."""
from checkpoint_contract import canon
from access_contract import validate_inputs,h,is_open

def deep(v):
    return tuple(deep(x) for x in v) if type(v) is list else v
def restore(n,c):
    w=n.World.model_validate(c["world"])
    assert canon(n.value(w))==canon(c["world"]) and n.whash(w)==c["world_sha"]
    assert canon(n.raw(w))==canon(c["raw"])
    n.admit(w,(True,True))
    l=dict(c["ledger"])
    for key in ("reserve_tokens","locked_tokens","available","retired","missed","resolved"):
        l[key]=deep(l[key])
    for key in ("paid","waste","offsite"):
        l[key]=tuple(n.Paid(*v) for v in l[key])
    l["grants"]=tuple(n.Grant(*v) for v in l["grants"])
    p=l["process"];l["process"]=n.Process(p[0],p[1],tuple(n.Paid(*v) for v in p[2]),tuple(n.Paid(*v) for v in p[3]))
    p=l["pending"];l["pending"]=n.Pending(p[0],p[1],tuple(n.Paid(*v) for v in p[2]))
    assert l["release"] is None
    l=n.Ledger(**l)
    assert n.ledger_hash(l)==c["ledger_sha"] and canon(n.snapshot(l))==canon(c["ledger"])
    own=[]
    for o in c["own"]:
        d=dict(o);d["pv"]=deep(d["pv"])
        d["channels"]=tuple(n.Channel(**{**x,"rays":deep(x["rays"])}) for x in d["channels"])
        own.append(n.Own(**d))
    s=n.Session.__new__(n.Session)
    s.w,s.l,s.own=w,l,tuple(own)
    s.physics=n.ReferencePhysics()
    s.rays,s.local=deep(c["rays"]),deep(c["local"])
    s.initial_passive=deep(c["initial_passive"])
    s.tick,s.native_calls,s.callbacks,s.receipts,s.ray_count,s.terminal_receipts=c["counters"]
    s.role_patches=list(c["role_patches"]);s.terminal_raw=dict(c["terminal_raw"])
    s.action_counts=dict(c["action_counts"]);s.outcome_counts=dict(c["outcome_counts"])
    assert canon(s.read_guard())==canon(c["counters"]+[c["world_sha"],c["ledger_sha"],c["own_sha"]])
    return s

def run_consumer(cp_raw,cp_want,command_raw,command_want):
    c,access,command=validate_inputs(cp_raw,cp_want,command_raw,command_want)
    import native_variant as n
    # Old exact read_guard equality is inside the unchanged restore function.
    s=restore(n,c)
    s.access,s.operation,s.consumed=access,command,None
    n.emit(dict(kind="restore",checkpoint_sha256=cp_want,guard=s.read_guard(),new_init=False,
                new_native_calls=0,new_actor_calls=0,access=access,access_guard=s.access_guard()),8192)
    n.emit(dict(kind="caller_staged",command=command,operation_sha256=command_want,
                access_guard=s.access_guard(),status="STAGED_AFTER_NEXT_SETTLEMENT"),8192)
    assert n.raw_bytes<=32768
    s.step()
    # Additional exact private projection check on actual committed return.
    assert s.tick==10 and s.operation is None and s.consumed is not None
    # Generic evaluator equality of the actual returned local projection;
    # no actor packet replacement, new sensing or expected future action.
    assert s.consumed["event"]["station"]==command["station"]
    assert [name for name in ("C","D","E") if not is_open(s.access,name)]==[command["station"]]
    for i,p in enumerate(s.own):
        assert p is not None
        for j,ch in enumerate(p.channels):
            gate=s.local[i][j]
            material=gate[0] if gate[-1] else None
            closed=material is not None and material==command["station"]
            stock=None if material is None or closed else s.l.stocks[n.IDS.index(material)]
            status="UNAVAILABLE" if material is None else "CLOSED" if closed else "AVAILABLE" if stock else "EMPTY"
            assert (ch.direction,ch.rays,ch.material,ch.stock,ch.status)==(
                n.CHANNELS[j],tuple(r[0] for r in s.rays[i][j]),material,stock,status)
    while s.tick<16 and all(n.alive(s.l,i) for i in range(2)):
        s.step()
    l=s.l
    n.emit(dict(kind="summary",result="E111_SELECTABLE_WORLD_ACCESS_RESULT_PENDING_EXTERNAL_AUDIT",
        tick=s.tick,new_native_calls=s.native_calls-9,guard=s.read_guard(),access_guard=s.access_guard(),
        active=[n.alive(l,i) for i in range(2)],checkpoint_sha256=cp_want,operation_sha256=command_want,
        actual_paid=l.paid,actual_grants=l.grants,missed=l.missed,final_locations=n.locations(l),
        action_counts=s.action_counts,outcome_counts=s.outcome_counts,new_init=False,
        scope="actual source-qualified selectable access intervention; no fictional closed claim or policy efficacy"),8192)
