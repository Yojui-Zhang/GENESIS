"""E114 bounded canonical data contract; no project/native imports."""
import json,math,re
from hashlib import sha256
from copy import deepcopy
CP_CAP=16384
VIEW_CAP=2048
COMMAND_CAP=2048
CHUNK=3072
IDS=("A","B","C","D","E")
CHANNELS=("N","E","S","W")
CMD={"N":(0.,2.,0.),"E":(2.,0.,0.),"S":(0.,-2.,0.),"W":(-2.,0.,0.)}
ZERO=(0.,0.,0.)
CP_FIELDS="schema freeze source_manifest phase tick world world_sha raw ledger ledger_sha own own_sha rays local initial_passive guard role_patches terminal_raw action_counts outcome_counts leases controller parent_checkpoint_sha256 accepted_command_sha256 anchor".split()
COMMAND_FIELDS="schema controller_session_id owner parent_checkpoint_sha256 source_tick phase source_world_sha256 source_ledger_sha256 source_own_sha256 view_sha256 opaque_binding_sha256 nonce action direction".split()
LEDGER_FIELDS="tick world_sha256 reserves stocks locked spent retired paid missed released resolved".split()
OWN_FIELDS="owner tick pv alive reserve cap channels previous maintenance grant".split()
LEASE_FIELDS="schema owner source_tick source_world_sha256 source_ledger_sha256 source_own_sha256 intent_sha256 action accepted_tick track track_sha256 return_world_sha256 return_ledger_sha256 return_own_sha256 phase".split()
CONTROLLER_FIELDS="session_id owner handoff_tick count consumed last_event".split()

def canon(v):return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode("ascii")
def h(v):return sha256(canon(v)).hexdigest()
def fields(v,keys):assert type(v) is dict and set(v)==set(keys)
def eq(a,b):assert canon(a)==canon(b)
def unique(pairs):
    d={}
    for k,v in pairs:
        assert k not in d
        d[k]=v
    return d
def parse(b):
    assert b.isascii()
    v=json.loads(b,object_pairs_hook=unique,parse_constant=lambda x:(_ for _ in ()).throw(ValueError(x)))
    assert canon(v)==b
    return v
def digest(v):return type(v) is str and re.fullmatch("[0-9a-f]{64}",v) is not None
def number(x):return type(x) in (int,float) and math.isfinite(x)
def f64(x):
    assert type(x) is str
    v=float.fromhex(x);assert math.isfinite(v) and v.hex()==x
    return v
def menu(p):
    assert p["alive"] is True and type(p["reserve"]) is int and 0<=p["reserve"]<=p["cap"]==2
    out=[dict(action="H",direction=None)]
    if p["reserve"]==0 and (p["tick"]+1)%4==0:return out
    v=tuple(f64(x) for x in p["pv"][3:])
    for c in p["channels"]:
        name=c["direction"];assert name in CHANNELS
        if (v==ZERO or v==CMD[name]) and all(x=="NO_RETURN" or 12/64<f64(x)<=1 for x in c["rays"]):
            out.append(dict(action=name,direction=name))
        if v==ZERO and p["reserve"]<2 and c["status"]=="AVAILABLE":
            assert c["material"] in IDS and type(c["stock"]) is int and c["stock"]>0
            out.append(dict(action="COLLECT_ONE",direction=name))
    return out

def view(p):
    return dict(schema="E114-B-view-v1",own=p,menu=menu(p) if p["alive"] else [])

def controller_root(freeze,source,world,ledger,own):
    return dict(session_id=h(["E114-controller-v1",freeze,source,world,ledger,own]),
                owner="B",handoff_tick=4,count=0,consumed=[],last_event=None)

def validate_lease(lease,i,c):
    if lease is None:return
    assert i==0
    fields(lease,["source","lease_id"]);s=lease["source"];fields(s,LEASE_FIELDS)
    assert lease["lease_id"]==h(s)
    eq([s["schema"],s["owner"],s["action"],s["phase"]],["E113-rest-lease-v1","A","H","COHERENT_H_RETURN"])
    assert type(s["source_tick"]) is int and s["accepted_tick"]==s["source_tick"]+1<=c["tick"]
    assert all(digest(s[k]) for k in LEASE_FIELDS if k.endswith("sha256"))
    o=c["world"]["objects"][i]
    eq(s["track"],[IDS[i],o["motion_start"],o["motion"]])
    assert s["track_sha256"]==h(s["track"]) and o["motion_start"]==s["source_tick"]/32
    eq(o["motion"],[dict(time=0.,targets={},velocity=[0.,0.,0.])])
    p=c["own"][i]
    assert p["alive"] and p["reserve"]==2 and p["previous"]=="H" and tuple(f64(x) for x in p["pv"][3:])==ZERO

def validate_checkpoint(raw,want,freeze,source):
    assert 0<len(raw)<=CP_CAP and sha256(raw).hexdigest()==want
    assert re.fullmatch("[0-9a-f]{40}",freeze) and digest(source)
    c=parse(raw);fields(c,CP_FIELDS)
    eq([c["schema"],c["freeze"],c["source_manifest"],c["phase"]],["E114-current-v1",freeze,source,"POSTCOMMIT_PREDECISION"])
    t=c["tick"];assert type(t) is int and 4<=t<=7
    w=c["world"];fields(w,"camera definitions dt environment lights objects version".split())
    assert h(w)==c["world_sha"] and type(w["objects"]) is list and len(w["objects"])==5
    eq([w["version"],w["dt"]],[2,1/32])
    eq(list(w["definitions"]),["box"])
    fields(w["definitions"]["box"],["description","emotion_motors","joints","parts"])
    assert len(w["definitions"]["box"]["parts"])==1
    fields(w["definitions"]["box"]["parts"][0],"collision half id joint mass material mesh offset primitive rotation sdf visible".split())
    fields(w["environment"],"ambient checker fog_color fog_density gravity ground ground_enabled hdri hdri_strength sky".split())
    fields(w["camera"],["eye","fov","target"])
    assert len(w["lights"])==1
    fields(w["lights"][0],["color","id","intensity","type","vector"])
    part=w["definitions"]["box"]["parts"][0]
    assert part["material"] is part["joint"] is part["mesh"] is part["sdf"] is None
    eq(w["definitions"]["box"]["joints"],[]);eq(w["definitions"]["box"]["emotion_motors"],{})
    eq(len(c["raw"]),5)
    for i,o in enumerate(w["objects"]):
        fields(o,"agent angular_velocity drive_acceleration dynamic emotion friction id kind mass material morph_weights motion motion_loop motion_start motors part_materials position restitution rotation scale velocity".split())
        eq(o["id"],IDS[i]);assert len(o["position"])==len(o["velocity"])==3 and all(number(v) for v in o["position"]+o["velocity"])
        eq(c["raw"][i],[float(v).hex() for v in o["position"]+o["velocity"]])
        fields(o["material"],"color color_lock metallic metallic_map normal_map prompt roughness roughness_map skin_scatter texture".split())
        fields(o["emotion"],"anger fear joy sadness stress surprise trust".split())
        for key in ("motors","part_materials","morph_weights"):eq(o[key],{})
        if i<2:
            fields(o["agent"],"arrival_radius decisions desired distance drain_per_meter energy index intent internal_fear interval memory memory_budget mode next_decision speed waypoints".split())
            eq(o["agent"]["memory"],[]);assert len(o["motion"])==1
            fields(o["motion"][0],["targets","time","velocity"]);eq(o["motion"][0]["targets"],{})
        else:
            assert o["agent"] is None;eq(o["motion"],[])
    eq(c["initial_passive"],c["raw"][2:]);eq(c["role_patches"],[]);eq(c["terminal_raw"],{})
    l=c["ledger"];fields(l,LEDGER_FIELDS)
    eq([l["tick"],l["world_sha256"],h(l)],[t,c["world_sha"],c["ledger_sha"]])
    eq(l["locked"],[1,1]);eq(l["retired"],[None,None]);eq(l["missed"],[]);eq(l["released"],[])
    assert len(l["reserves"])==2 and len(l["stocks"])==5 and all(type(x) is int and x>=0 for x in l["reserves"]+l["stocks"]+l["locked"]+[l["spent"]])
    assert all(r<=2 for r in l["reserves"]) and sum(l["reserves"]+l["stocks"]+l["locked"])+l["spent"]==14
    assert len(l["paid"])==l["spent"] and len(l["resolved"])<=2*t
    eq(l["paid"],[[o,d] for d in range(4,t+1,4) for o in IDS[:2]])
    assert len({r[0] for r in l["resolved"]})==len(l["resolved"])
    for r in l["resolved"]:
        assert len(r)==5 and digest(r[0]) and r[1] in IDS[:2] and r[2] in IDS and r[3] in ("GRANTED","CONTENDED","SOURCE_CHANGED_DURING_NATIVE","RESERVE_FULL","TERMINAL_DUE_SUPPRESSED") and 1<=r[4]<=t
    eq(l["reserves"],[2+sum(r[1]==o and r[3]=="GRANTED" for r in l["resolved"])-sum(p[0]==o for p in l["paid"]) for o in IDS[:2]])
    eq(l["stocks"],[initial-sum(r[2]==o and r[3]=="GRANTED" for r in l["resolved"]) for o,initial in zip(IDS,[0,0,1,3,4],strict=True)])
    eq([len(c["own"]),len(c["rays"]),len(c["local"]),len(c["leases"])],[2,2,2,2])
    eq(c["own_sha"],[h(p) for p in c["own"]])
    for i,p in enumerate(c["own"]):
        fields(p,OWN_FIELDS)
        eq([p["owner"],p["tick"],p["pv"],p["alive"],p["reserve"],p["cap"]],[IDS[i],t,c["raw"][i],True,l["reserves"][i],2])
        eq(len(p["channels"]),4);eq(len(c["rays"][i]),4);eq(len(c["local"][i]),4)
        for j,ch in enumerate(p["channels"]):
            fields(ch,["direction","rays","material","stock","status"])
            band=c["rays"][i][j];gate=c["local"][i][j]
            assert len(band)==3 and len(gate)==7
            for entry in band:
                assert len(entry)==2 and (entry[0]=="NO_RETURN" or 0<f64(entry[0])<=1) and all(x in IDS and x!=IDS[i] for x in entry[1])
            m=gate[0] if gate[-1] else None
            stock=None if m is None else l["stocks"][IDS.index(m)]
            eq(ch,dict(direction=CHANNELS[j],rays=[v[0] for v in band],material=m,stock=stock,
                       status="UNAVAILABLE" if m is None else "AVAILABLE" if stock else "EMPTY"))
        validate_lease(c["leases"][i],i,c)
    eq(c["leases"][1],None)
    ctrl=c["controller"];fields(ctrl,CONTROLLER_FIELDS)
    eq([ctrl["owner"],ctrl["handoff_tick"],ctrl["count"]],["B",4,t-4]);assert digest(ctrl["session_id"])
    consumed=ctrl["consumed"];assert len(consumed)==ctrl["count"]
    for cmd,nonce,event in consumed:
        assert digest(cmd) and digest(event) and re.fullmatch("[A-Za-z0-9_-]{1,32}",nonce)
    assert len({x[0] for x in consumed})==len(consumed)==len({x[1] for x in consumed})
    if t==4:
        eq(ctrl,controller_root(freeze,source,c["world_sha"],c["ledger_sha"],c["own_sha"][1]))
        eq([c["parent_checkpoint_sha256"],c["accepted_command_sha256"],c["leases"]],[None,None,[None,None]])
    else:
        assert digest(c["parent_checkpoint_sha256"]) and c["accepted_command_sha256"]==consumed[-1][0]
        event=ctrl["last_event"]
        fields(event,"schema session_id owner tick parent_checkpoint_sha256 command_sha256 source_own_sha256 return_world_sha256 return_ledger_sha256 return_own_sha256".split())
        eq([event["schema"],event["session_id"],event["owner"],event["tick"],event["parent_checkpoint_sha256"],event["command_sha256"],h(event)],
           ["E114-command-event-v1",ctrl["session_id"],"B",t,c["parent_checkpoint_sha256"],consumed[-1][0],consumed[-1][2]])
        eq([event["return_world_sha256"],event["return_ledger_sha256"],event["return_own_sha256"]],[c["world_sha"],c["ledger_sha"],c["own_sha"][1]])
        assert digest(event["source_own_sha256"])
    g=c["guard"];assert len(g)==10
    rest=g[9];assert len(rest)==7
    eq([g[0],g[1],g[3],g[4],g[5]],[t,t,2*t,24*(t+1),0])
    eq(g[6:9],[c["world_sha"],c["ledger_sha"],c["own_sha"]])
    eq(rest[0],[None if v is None else [v["lease_id"],h(v["source"])] for v in c["leases"]])
    assert all(type(v) is int and v>=0 for v in [g[2]]+rest[1:])
    assert g[2]==rest[2] and rest[1]==g[2]+ctrl["count"] and rest[3]==rest[6]
    assert g[3]==g[2]+rest[3]+ctrl["count"] and rest[4]-rest[5]==sum(v is not None for v in c["leases"])
    assert type(c["action_counts"]) is dict and sum(c["action_counts"].values())==rest[1]
    assert type(c["outcome_counts"]) is dict and sum(c["outcome_counts"].values())==len(l["resolved"])
    fields(c["anchor"],["pre_sha256","return_sha256"]);assert all(digest(v) for v in c["anchor"].values())
    return c

def binding(c,want,vh):
    return h(["E114-B-binding-v1",want,c["controller"]["session_id"],c["tick"],vh])
def validate_command(c,want,raw,chash):
    assert 0<len(raw)<=COMMAND_CAP and sha256(raw).hexdigest()==chash
    cmd=parse(raw);fields(cmd,COMMAND_FIELDS)
    v=view(c["own"][1]);vh=h(v);ctrl=c["controller"]
    eq({k:cmd[k] for k in COMMAND_FIELDS if k not in ("nonce","action","direction")},
       dict(schema="E114-B-command-v1",controller_session_id=ctrl["session_id"],owner="B",parent_checkpoint_sha256=want,
            source_tick=c["tick"],phase=c["phase"],source_world_sha256=c["world_sha"],source_ledger_sha256=c["ledger_sha"],
            source_own_sha256=c["own_sha"][1],view_sha256=vh,opaque_binding_sha256=binding(c,want,vh)))
    assert type(cmd["nonce"]) is str and re.fullmatch("[A-Za-z0-9_-]{1,32}",cmd["nonce"])
    assert all(chash!=x[0] and cmd["nonce"]!=x[1] for x in ctrl["consumed"])
    assert dict(action=cmd["action"],direction=cmd["direction"]) in v["menu"]
    return cmd

def build_command(c,want,action,direction,nonce):
    # Host authority only: wrap an already independently issued choice.
    # No default, automatic selection, external calls, file write or native.
    vh=h(view(c["own"][1]))
    cmd=dict(schema="E114-B-command-v1",controller_session_id=c["controller"]["session_id"],owner="B",
        parent_checkpoint_sha256=want,source_tick=c["tick"],phase=c["phase"],
        source_world_sha256=c["world_sha"],source_ledger_sha256=c["ledger_sha"],
        source_own_sha256=c["own_sha"][1],view_sha256=vh,opaque_binding_sha256=binding(c,want,vh),
        nonce=nonce,action=action,direction=direction)
    b=canon(cmd);validate_command(c,want,b,sha256(b).hexdigest())
    return b

def detached_checks(c,want,raw,chash):
    valid=validate_command(c,want,raw,chash);out=[]
    for key,val in (("parent_checkpoint_sha256","0"*64),("source_tick",c["tick"]-1),("phase","PRECOMMIT"),
                    ("controller_session_id","0"*64),("owner","A"),("nonce","!"),("action","EDIT"),
                    ("direction","INVALID"),("source_own_sha256","0"*64),("view_sha256","0"*64),("opaque_binding_sha256","0"*64)):
        bad=deepcopy(valid);bad[key]=val;b=canon(bad);z=sha256(b).hexdigest()
        try:validate_command(c,want,b,z)
        except AssertionError:out.append([key,z,"REJECT"])
        else:raise AssertionError("detached invalid accepted")
    # Detached duplicate controller list only; not a coherent CP or native state.
    duplicate=deepcopy(c);duplicate["controller"]["consumed"].append([chash,valid["nonce"],"0"*64])
    try:validate_command(duplicate,want,raw,chash)
    except AssertionError:out.append(["duplicate",chash,"REJECT"])
    else:raise AssertionError("detached duplicate accepted")
    return dict(kind="DETACHED_COMMAND_NEGATIVES",actual_effects=0,native_calls=0,checks=out)
