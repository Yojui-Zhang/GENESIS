"""E108 new role drivers only; exact native E107 source is imported after admission."""
from base64 import b64encode
from hashlib import sha256
from checkpoint_contract import canon,h,validate_checkpoint,negatives,CHUNK,SOURCE,P_KEYS,R_KEYS

def hook(n):
    anchors={}
    original=n.emit
    def actual(row,limit=n.ROW_CAP):
        original(row,limit)
        if row.get("tick")==9 and row.get("kind") in ("precommit","return"):
            k="p" if row["kind"]=="precommit" else "r"
            assert k not in anchors
            anchors[k]={f:row[f] for f in (P_KEYS if k=="p" else R_KEYS)}
            anchors[k+"_sha"]=h(row)
        if row.get("tick")==10 and row.get("kind") in ("precommit","return"):
            anchors[row["kind"]]=row
    n.emit=actual
    return anchors

def meta(n,row,start,cap):
    assert n.raw_bytes-start+len(canon(row))+1<=cap
    n.emit(row)

def run_producer():
    import e107_native as n
    anchors=hook(n)
    start=n.raw_bytes
    law(n)
    s=n.Session()
    used=n.raw_bytes-start
    assert used<=16384
    while s.tick<9 and all(n.alive(s.l,i) for i in range(2)):
        s.step()
    assert s.tick==9 and all(n.alive(s.l,i) for i in range(2))
    data=canon(dict(schema="E108-current-v1",source=SOURCE,tick=s.tick,phase="POSTCOMMIT_PREDECISION",
        owner_pending="NONE",env_pending=s.l.pending is not None,
        world=n.value(s.w),world_sha=n.whash(s.w),raw=n.raw(s.w),ledger=n.snapshot(s.l),ledger_sha=n.ledger_hash(s.l),
        own=[n.own_data(p) for p in s.own],own_sha=[n.h(n.own_data(p)) for p in s.own],
        rays=s.rays,local=s.local,initial_passive=s.initial_passive,counters=s.read_guard()[:6],
        role_patches=s.role_patches,terminal_raw=s.terminal_raw,action_counts=s.action_counts,outcome_counts=s.outcome_counts,
        anchors=anchors))
    want=sha256(data).hexdigest()
    c=validate_checkpoint(data,want)
    count=(len(data)+CHUNK-1)//CHUNK
    assert 1<=count<=6
    start=n.raw_bytes-used
    meta(n,dict(kind="checkpoint_meta",sha256=want,bytes=len(data),chunks=count),start,40960)
    for i in range(count):
        meta(n,dict(kind="checkpoint_chunk",index=i,chunks=count,sha256=want,data=b64encode(data[i*CHUNK:(i+1)*CHUNK]).decode("ascii")),start,40960)
    meta(n,dict(kind="checkpoint_end",sha256=want,bytes=len(data),chunks=count),start,40960)
    n.emit(dict(kind="summary",result="E108_PRODUCER_COMPLETE_PENDING_AUDIT",tick=s.tick,
                checkpoint_sha256=want,checkpoint_bytes=len(data),world_sha=c["world_sha"],ledger_sha=c["ledger_sha"],
                own_sha=c["own_sha"],future_precommits=0),8192)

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

def run_consumer(data,want):
    c=validate_checkpoint(data,want)
    neg=negatives(data,want)
    row=dict(kind="pure_negatives",results=neg,checkpoint_sha256=want,native_calls=0)
    line=canon(row);assert len(line)+1<=8192
    print(line.decode("ascii"),flush=True)
    import e107_native as n
    assert n.raw_bytes==0
    n.raw_bytes=len(line)+1
    anchors=hook(n)
    s=restore(n,c)
    n.emit(dict(kind="restore",checkpoint_sha256=want,guard=s.read_guard(),new_init=False,new_native_calls=0,new_actor_calls=0),8192)
    assert n.raw_bytes<=16384
    s.step()
    pre,ret=anchors["precommit"],anchors["return"]
    qualified=(pre["tick"]==10 and [v["action"] for v in pre["choices"]]==["H","H"]
        and [v["reason"] for v in pre["choices"]]==["BRAKE_DIRECTION_CHANGE"]*2
        and all(v[3:]==n.hexv(n.ZERO) for v in n.raw(s.w)[:2])
        and not ret["grant_events"] and not ret["due_events"] and len(ret["environment_events"])==1
        and ret["environment_events"][0][0]=="RELEASE" and s.l.pending is None and s.l.release is not None
        and s.l.release.source=="ea4f79e23fb8719bd5bb4faf6b637f67eb43d490b51aa6ebd8a64dc31898be7c"
        and s.l.available[2]==("A0","A1") and n.ledger_hash(s.l)=="a7f4ddad26a6178c8ea678e40df8b88238966000d898acd51918439f0ab47de0"
        and n.whash(s.w)=="87519da02dfea0fa5f5551fd58975de22e7d9758d277d2da7aabe75750e4aa7b")
    if not qualified:n.stop("C2_PHASE_MISMATCH",tick=s.tick)
    while s.tick<16 and all(n.alive(s.l,i) for i in range(2)):s.step()
    l=s.l
    crossed=[g for g in l.grants if g.owner=="B" and g.token in ("A0","A1")]
    repaid=[p for p in l.paid if p.payer=="B" and p.token=="A0"]
    complete=(s.tick==16 and all(n.alive(l,i) for i in range(2))
      and [(g.token,g.tick) for g in crossed]==[("A0",11),("A1",13)]
      and [(p.tick,p.location) for p in repaid]==[(16,"C")]
      and n.ledger_hash(l)=="a2441ddc461e7a5eb73d0711184fa180d4403a54b2301884c425d7d77f115884")
    n.emit(dict(kind="summary",result="E108_CONSUMER_COMPLETE_PENDING_AUDIT",qualified=complete,
        tick=s.tick,new_native_calls=s.native_calls-9,guard=s.read_guard(),checkpoint_sha256=want,
        C2=qualified,crossed=crossed,repaid=repaid,final_locations=n.locations(l),new_init=False),8192)

def law(n):
    BATCH_CAP=n.BATCH_CAP
    CADENCE=n.CADENCE
    CAP=n.CAP
    CHANNELS=n.CHANNELS
    DT=n.DT
    HORIZON=n.HORIZON
    IDS=n.IDS
    INITIAL_LOCKED=n.INITIAL_LOCKED
    INITIAL_RESERVES=n.INITIAL_RESERVES
    INITIAL_STOCK=n.INITIAL_STOCK
    MATERIALS=n.MATERIALS
    OFFSETS=n.OFFSETS
    OWNERS=n.OWNERS
    PAIR_ORDER=n.PAIR_ORDER
    Q=n.Q
    TOKENS=n.TOKENS
    emit_bounded=n.emit_bounded
    emit_bounded(dict(kind="law",q_hex=Q.hex(),dt_hex=DT.hex(),raw_order=IDS,
                      owner_pv_binding=dict(zip(OWNERS,range(2),strict=True)),material_order=MATERIALS,
                      ray_channel_order=CHANNELS,ray_offsets_q=OFFSETS,ray_range_q=64,
                      ray_entry=["distance_hex_or_NO_RETURN","nearest_ids"],reach_entry=[
                      "center_unique_candidate_or_null","owner_rest","material_role","material_rest",
                      "distance_ok","signed_gap_hex_or_null","eligible"],
                      initial_reserves=INITIAL_RESERVES,initial_stock=INITIAL_STOCK,initial_locked=INITIAL_LOCKED,
                      initial_tokens=TOKENS,cap=CAP,due_every=CADENCE,world_horizon=HORIZON,max_actual_batch_steps=BATCH_CAP,
                      swept_gap_order=[[name for j,name in enumerate(IDS) if j!=i] for i in range(2)],
                      geometry_pair_order=[(IDS[i],IDS[j]) for i,j in PAIR_ORDER],
                      source="prior committed own/world/ledger, actual native return and rest/reach, C passive station direct source",
                      order="old dues/capture or OFFSITE, old available token grant A-before-B, old waste process, old pending release after grants",
                      due_event_order=["owner","outcome","reserve_before","reserve_after","debit","paid_record_or_null","capture_channel_or_null"],
                      grant_event_order=["claim_source","owner","material","outcome","revalidated","stock_before","stock_after",
                                         "reserve_after_due_before_grant","reserve_after_grant","debit","credit","grant_record_or_null"],
                      paid_record=["source","payer","token","tick","location"],grant_record=["claim","source","owner","material","token","tick"],
                      process_record=["source","tick","entries","old_waste"],release_record=["source","process","tick","tokens"],
                      paid_id="h((PAID,t,owner,token,location,channel,oldworld,request,native,oldledger,ownhash,pre_reach_hash,post_reach_hash))",
                      grant_id="h((GRANT,claim_source,t,native,token))",
                      process_id="h((PROCESS2,t,oldworld,request,native,oldledger,(station_pre_hash,station_post_hash),entries))",
                      release_id="h((RELEASE,t,oldworld,request,native,oldledger,(station_pre_hash,station_post_hash),old_process_id,tokens))",
                      ledger_delta="mount full Ledger; due append Paid and move token, missed/retired; grant append resolved and Grant, move FIFO; process consume old waste; release old pending; locations snapshot and hash every return",
                      token_law="unique abstract locations Q11; cumulative paid separate; K2 finite exogenous abstract work; no historic spent relabel",
                      private="original E105 select/Own, no token/payer/environment fields; grants never inspect payer provenance"))
