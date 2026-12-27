"""E83 actual E81 producer cut and separate-process continuation, no source replay.

Importing this driver is stdlib-only. Consumer performs pure validation and
detached negative checks before importing the byte-exact E81 native engine.
"""
from base64 import b64encode
from hashlib import sha256

from checkpoint_contract import (CAP,CHUNK,SCHEMA,PHASE,canon,digest,h,validate_checkpoint,negative_checks)

NATIVE_SHA="7b20ffa30de6c40e7ba735fc71a106f3e1a806d0d0b4c6cb4cfbc38a35453746"


def law(role):
    return ["LAW","E83",role,"exact E81 native engine SHA256 "+NATIVE_SHA,
            "same E81 MOUNT/P/R arrays; producer native cuts1..4 only; consumer only5..6; no actor selection on producer cut4",
            "canonical explicit current World/raw/motor/track/ledger/own/geometry and prior PICK receipt, phase POSTCOMMIT_PREDECISION, pending null",
            "CHECKPOINT_META and END [digest,total_bytes,chunk_count]; CHUNK [zero_based_index,chunk_count,digest,b64] max3072 raw bytes",
            "consumer restores only current original source; pure rehashed negatives before project/native import; geometry recomputation evaluator only",
            "no old trace, prior INIT/reset or prefix replay; actual suffix source from original stored own4 then native returned own5"]


def payload(native,t):
    assert t.steps==t.l.tick==t.p.tick==4
    assert len(t.history)==5 and len(t.choices)==4 and len(t.acks)==1
    assert tuple(c.action for c in t.choices)==("TARGET","TARGET","PICK","TARGET")
    assert tuple(c.target for c in t.choices)==(.5.hex(),)*3+((-.5).hex(),)
    prior=t.acks[0]
    assert prior[:2]==(3,"PICKED") and t.l.accepted==((prior[2],"PICK",3),)
    assert t.history[3][0].receipt=="PICKED" and t.history[3][0].held==1 and not t.history[3][0].done
    assert t.p==native.packet(t.w,t.l,t.g,t.p.previous,t.p.receipt)
    assert t.p.previous=="TARGET" and t.p.receipt=="NONE" and t.p.held==1 and not t.p.done
    native.admit(t.w);native.admit_ledger(t.l)
    core=dict(schema=SCHEMA,tick=4,phase=PHASE,pending=None,
              world=native.val(t.w),world_sha=native.wh(t.w),
              raw=native.raw(t.w),motor=native.motor(t.w),track=native.track(t.w),
              ledger=t.l,own=t.p,geometry=t.g,pick_ack=prior)
    for key in ("raw","motor","track","ledger","own","geometry","pick_ack"):
        core[key+"_sha"]=h(core[key])
    return core


def run_producer():
    import e81_native as native
    native.meta(law("PRODUCER"))
    t=native.Trial()
    for _ in range(4):
        t.step()
    # Critically, there is no select(t.p) and no next precommit here.
    data=canon(payload(native,t))
    sha=digest(data)
    assert len(data)<=CAP
    cp=validate_checkpoint(data,sha)
    chunks=(len(data)+CHUNK-1)//CHUNK
    assert 1<=chunks<=6
    native.meta(["CHECKPOINT_META",sha,len(data),chunks])
    for i in range(chunks):
        b=data[i*CHUNK:(i+1)*CHUNK]
        native.meta(["CHECKPOINT_CHUNK",i,chunks,sha,b64encode(b).decode("ascii")])
    native.meta(["CHECKPOINT_END",sha,len(data),chunks])
    native.meta(dict(kind="summary",result="E83_PRODUCER_COMPLETE_PENDING_AUDIT",tick=4,
                     checkpoint_sha256=sha,checkpoint_bytes=len(data),checkpoint_chunks=chunks,
                     actual_steps=t.steps,final_world_sha=cp["world_sha"],final_own_sha=cp["own_sha"],
                     pick_ack=cp["pick_ack"],future_precommits=0,pending=None))


def deep_tuple(x):
    if type(x) is list:return tuple(deep_tuple(v) for v in x)
    if type(x) is dict:return {k:deep_tuple(v) for k,v in x.items()}
    return x


def restore(native,cp):
    w=native.World.model_validate(cp["world"])
    # Full explicit-model roundtrip after the pure contract. No silent
    # defaulting or mutation of an imported current source.
    assert native.canon(native.val(w))==canon(cp["world"])
    assert native.wh(w)==cp["world_sha"]
    native.admit(w)
    assert canon(native.raw(w))==canon(cp["raw"])
    assert canon(native.motor(w))==canon(cp["motor"]) and canon(native.track(w))==canon(cp["track"])
    assert h(native.raw(w))==cp["raw_sha"] and h(native.motor(w))==cp["motor_sha"] and h(native.track(w))==cp["track_sha"]
    l=native.Ledger(*deep_tuple(cp["ledger"]))
    g=native.GeometryReceipt(*deep_tuple(cp["geometry"]))
    p=native.Own(*deep_tuple(cp["own"]))
    native.admit_ledger(l)
    assert native.h(l)==cp["ledger_sha"] and native.h(g)==cp["geometry_sha"] and native.h(p)==cp["own_sha"]
    assert l.tick==p.tick==4 and l.world_sha==native.wh(w)
    assert l.accepted==((cp["pick_ack"][2],"PICK",3),)
    # Evaluator-only geometry reconstruction proves the stored current
    # evidence; it does NOT create a new actor source, callback or receipt.
    eval_geometry=native.geometry(w)
    assert eval_geometry==g and native.h(eval_geometry)==cp["geometry_sha"]
    assert native.packet(w,l,g,p.previous,p.receipt)==p
    # Direct field restoration. No Trial constructor, no make_world, no
    # native reset, no old log/history and no actor callback before step().
    t=native.Trial.__new__(native.Trial)
    t.w,t.l,t.g,t.p=w,l,g,p
    t.physics=native.ReferencePhysics()
    t.steps=4
    t.history=[]
    t.choices=[]
    t.acks=[]
    return t


def run_consumer(data,expected_sha):
    cp=validate_checkpoint(data,expected_sha)
    results=negative_checks(data,expected_sha)
    assert len(results)==3 and all(r["rejected"] for r in results)
    # Pure diagnostic line written before any native module import.
    raw=canon(["PURE_NEGATIVES",expected_sha,results])
    assert len(raw)+1<=8192
    print(raw.decode("ascii"),flush=True)
    import e81_native as native
    # Include the pre-native row in the E81 per-role byte accounting.
    assert native.used==0 and native.meta_used==0
    native.used=native.meta_used=len(raw)+1
    native.meta(law("CONSUMER"))
    t=restore(native,cp)
    original_own,original_geometry=t.p,t.g
    native.meta(["RESTORE",expected_sha,4,native.wh(t.w),native.raw(t.w),native.motor(t.w),
                 native.track(t.w),native.h(native.track(t.w)),t.l,native.h(t.l),t.p,native.h(t.p),
                 native.h(t.g),cp["pick_ack"],dict(native_steps=0,actor_calls=0,new_init=False,evaluator_geometry_match=True)])
    # First consumer actor selection occurs exactly once inside original
    # E81 Trial.step, directly on the restored current original own4.
    t.step()
    same_geometry=(t.g==original_geometry and t.p.tip==original_own.tip and t.p.ray==original_own.ray
                   and t.p.tag==original_own.tag and t.p.local==original_own.local==1
                   and t.p.pv==original_own.pv and t.p.motor[0]==original_own.motor[0]
                   and t.p.motor[2]==original_own.motor[2])
    settle_ok=(t.steps==t.p.tick==t.l.tick==5 and len(t.choices)==len(t.history)==1 and not t.acks
               and t.choices[0]==native.Choice("TARGET",(-.5).hex(),"GEOMETRIC_NEAR_BUT_OWN_MOVING_WITHHOLD")
               and t.l.accepted==((cp["pick_ack"][2],"PICK",3),) and (t.l.source,t.l.held,t.l.sink)==(0,1,0)
               and same_geometry and not native.own_rest(original_own) and native.own_rest(t.p)
               and t.p.held==1 and not t.p.done and t.p.receipt=="NONE")
    native.meta(["ACTUAL_SETTLE_GATE",5,settle_ok,native.h(original_own),native.h(t.p),same_geometry,
                 original_own.motor,t.p.motor,t.l,native.h(t.l)])
    if not settle_ok:
        native.stop("INVALID_ACTUAL_CONSUMER_SETTLE",5)
    # The second actual choice may use only fresh actual own5, not stored
    # own4 or producer history. The original source checks enforce distinct,
    # rested, local actual PLACE and single conserved token.
    t.step()
    placed_ok=(t.steps==t.p.tick==t.l.tick==6 and len(t.choices)==len(t.history)==2 and len(t.acks)==1
               and t.choices[1]==native.Choice("PLACE",(-.5).hex(),"CURRENT_LOCAL_AND_OWN_ROOT_JOINT_REST")
               and t.acks[0][:2]==(6,"PLACED") and t.acks[0][2]!=cp["pick_ack"][2]
               and t.l.accepted==((cp["pick_ack"][2],"PICK",3),(t.acks[0][2],"PLACE",6))
               and (t.l.source,t.l.held,t.l.sink)==(0,0,1)
               and t.p.done and t.p.held==0 and t.p.receipt=="PLACED" and native.own_rest(t.p))
    if not placed_ok:
        native.stop("INVALID_ACTUAL_CONSUMER_PLACE",6)
    native.meta(dict(kind="summary",result="E83_CONSUMER_COMPLETE_PENDING_AUDIT",tick=6,
                     actual_steps=2,checkpoint_sha256=expected_sha,final_world_sha=native.wh(t.w),
                     final_own_sha=native.h(t.p),final_ledger=t.l,prior_pick_ack=cp["pick_ack"],
                     suffix_acks=t.acks,suffix_actions=t.choices,
                     actual_settle=True,actual_place=True,original_source_reused_for_first_decision=True,
                     same_geometry_distinct_speed=True,prefix_replayed=False,new_init=False,
                     formal_authority_or_arbitrary_crash_claim=False))
