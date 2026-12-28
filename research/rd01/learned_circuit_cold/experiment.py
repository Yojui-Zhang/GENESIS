"""E102 two separated roles; import is stdlib-only until current data admission."""
from checkpoint_contract import (CAP,CHUNK,SCHEMA,PHASE,NATIVE_ORIGINAL,canon,digest,h,b64,blob,validate_checkpoint,negative_checks)

def law(role):
    return ["LAW","E102",role,"E101 actor unchanged; evaluator history index relative to suffix base only",
            "M/P/R format identical E101; actual producer cuts1..28 only, fresh consumer29..50 max, no t29 preview",
            "explicit current World/track/raw/Circuit/Own/16B/geometry and two actual prior PRESS-OPEN witness joins; no prior log mounted",
            "CHECKPOINT_META/END [digest,size,chunks], CHECKPOINT_CHUNK [index,count,digest,b64] max3072 bytes"]

def payload(n,t,witnesses):
    assert len(t.history)==t.c.tick==t.p.tick==28 and t.c.first_complete==28
    assert len(t.c.accepted)==4 and len(t.c.services)==2 and len(t.c.cycles)==2 and len(witnesses)==2
    assert t.c.job==2 and t.c.phase==n.IDLE and not t.c.done and t.c.served==0
    assert n.both_closed(t.w) and n.at(t.p,0) and t.p==n.packet(t.w,t.c,t.bands,t.local,t.p.previous,t.p.ack)
    n.admit(t.w);n.ch(t.c)
    p=dict(schema=SCHEMA,tick=28,phase=PHASE,pending=None,case=t.case,root=t.root,retain=t.retain,source=NATIVE_ORIGINAL,
           world=n.wd(t.w),world_sha=n.wh(t.w),raw=n.raw(t.w),raw_sha=digest(blob(n.raw(t.w),240)),
           circuit=t.c,circuit_sha=n.ch(t.c),own=t.p,own_sha=n.h(t.p),
           state=n.b64(t.state),state_sha=n.bh(t.state),bands=t.bands,local=t.local,
           geometry_sha=h([t.bands,t.local]),witnesses=witnesses,witnesses_sha=h(witnesses))
    return p

def run_producer():
    import e101_native as n
    n.meta(law("PRODUCER"))
    t=n.Trial(0,0,True)
    n.meta(["WORLD_TEMPLATE",n.wd(t.w),n.wh(t.w)])
    witnesses=[];press=None
    while t.c.tick<28 and t.c.job==1 and not t.c.done:
        # Prior source hashes from actual state, without actor preview.
        pre_world,pre_circuit=t.c.world,n.ch(t.c)
        t.step()
        row=t.history[-1]
        if row.choice.action==n.PRESS:
            assert press is None and row.source is not None
            press=dict(tick=row.post.tick,button=row.choice.button,source=row.source,world_sha=pre_world,
                       circuit_sha=pre_circuit,own=row.p,own_sha=n.h(row.p),choice=row.choice)
        if any(e[0]=="OPEN" for e in row.events):
            assert press is not None and n.opened(row.post)
            op=dict(tick=row.post.tick,own=row.post,own_sha=n.h(row.post),raw=row.native_raw,
                    raw_sha=digest(blob(row.native_raw,240)),state=n.b64(row.poststate),state_sha=n.bh(row.poststate))
            witnesses.append(dict(press=press,open=op));press=None
    # No select/observe or native update after the actual last return.
    data=canon(payload(n,t,witnesses));sha=digest(data)
    cp=validate_checkpoint(data,sha)
    cnt=(len(data)+CHUNK-1)//CHUNK
    assert 1<=cnt<=4
    n.meta(["CHECKPOINT_META",sha,len(data),cnt])
    for i in range(cnt): n.meta(["CHECKPOINT_CHUNK",i,cnt,sha,b64(data[i*CHUNK:(i+1)*CHUNK])])
    n.meta(["CHECKPOINT_END",sha,len(data),cnt])
    n.meta(dict(kind="summary",result="E102_PRODUCER_COMPLETE_PENDING_AUDIT",tick=28,actual_steps=len(t.history),
                checkpoint_sha256=sha,checkpoint_bytes=len(data),checkpoint_chunks=cnt,
                final_world_sha=cp["world_sha"],final_own_sha=cp["own_sha"],final_state_sha=cp["state_sha"],
                future_precommits=0,pending=None))

def deep(v):
    if type(v) is list:return tuple(deep(x) for x in v)
    if type(v) is dict:return {k:deep(x) for k,x in v.items()}
    return v

def restore(n,cp):
    w=n.World.model_validate(cp["world"])
    assert n.canon(n.wd(w))==canon(cp["world"]) and n.wh(w)==cp["world_sha"]
    n.admit(w);assert n.raw(w)==cp["raw"]
    c=n.Circuit(*deep(cp["circuit"]));p=n.Own(*deep(cp["own"]))
    state=blob(cp["state"],16);bands=deep(cp["bands"]);local=deep(cp["local"])
    assert n.ch(c)==cp["circuit_sha"] and n.h(p)==cp["own_sha"] and n.bh(state)==cp["state_sha"]
    assert n.physical_phase(w,c) and n.both_closed(w) and n.at(p,0)
    # Evaluator equality only. The actor receives the exact stored Own and state,
    # not a newly projected packet. No Trial constructor, INIT, observe or replay.
    assert n.sense(w)==bands and n.reach(w,bands)==local
    assert n.packet(w,c,bands,local,p.previous,p.ack)==p
    t=n.Trial.__new__(n.Trial)
    t.case,t.root,t.retain=cp["case"],cp["root"],cp["retain"]
    t.w,t.c,t.p,t.state,t.bands,t.local=w,c,p,state,bands,local
    t.physics=n.ReferencePhysics();t.history=[]
    return t

def run_consumer(data,want):
    cp=validate_checkpoint(data,want)
    negatives=negative_checks(data,want)
    line=canon(["PURE_NEGATIVES",want,negatives])
    assert len(line)+1<=8192 and len(negatives)==3
    print(line.decode("ascii"),flush=True)
    import e101_native as n
    assert n.used==n.meta_used==0
    n.used=n.meta_used=len(line)+1
    n.meta(law("CONSUMER"))
    t=restore(n,cp)
    n.meta(["RESTORE",want,28,n.wh(t.w),n.raw(t.w),t.c,n.ch(t.c),t.p,n.h(t.p),n.b64(t.state),n.bh(t.state),
            t.bands,t.local,dict(native_steps=0,actor_calls=0,new_init=False,source_equal=True)])
    while t.c.tick<n.HORIZON and not t.c.done: t.step()
    first=t.history[0]
    current_source=(first.p==n.Own(*deep(cp["own"])) and first.state==blob(cp["state"],16))
    new_source_ids={a[0] for a in t.c.accepted[4:]}
    prior_ids={a[0] for a in cp["circuit"][11]}
    preserved=(canon(t.c.accepted[:4])==canon(cp["circuit"][11]) and canon(t.c.services[:2])==canon(cp["circuit"][12])
               and canon(t.c.cycles[:2])==canon(cp["circuit"][13]) and not new_source_ids&prior_ids)
    qualified=(current_source and preserved and first.choice==n.Choice(n.PRESS,n.E,"KNOWN_EFFECT")
               and t.c.done and t.c.tick==42 and len(t.history)==14 and n.both_closed(t.w) and n.at(t.p,0)
               and len(t.c.accepted)==6 and len(t.c.services)==3 and len(t.c.cycles)==3
               and t.c.services[-1][:4]==(2,n.S,35,32) and t.c.services[-1][-1]==first.source)
    n.meta(dict(kind="summary",result="E102_CONSUMER_COMPLETE_PENDING_AUDIT",tick=t.c.tick,
                actual_steps=len(t.history),checkpoint_sha256=want,final_world_sha=n.wh(t.w),final_own_sha=n.h(t.p),
                final_state_sha=n.bh(t.state),final_circuit=t.c,first_choice=first.choice,
                first_source=first.source,first_from_original=current_source,prior_accepted_preserved=preserved,
                learned_continuity_qualified=qualified,actual_done=t.c.done,prefix_replayed=False,new_init=False))
