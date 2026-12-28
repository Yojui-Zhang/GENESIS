"""E119 bounded canonical data contract; no project/native imports."""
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
CP_FIELDS="schema freeze source_manifest phase tick world world_sha raw ledger ledger_sha own own_sha rays local initial_passive guard role_patches terminal_raw action_counts outcome_counts controller parent_checkpoint_sha256 accepted_command_sha256 anchor owner_pending env_pending".split()
COMMAND_FIELDS="schema controller_session_id owner parent_checkpoint_sha256 source_tick phase source_world_sha256 source_ledger_sha256 source_own_sha256 view_sha256 opaque_binding_sha256 nonce action direction".split()
LEDGER_FIELDS="tick world_sha256 reserve_tokens locked_tokens available waste offsite pending k_remaining k_used retired paid missed resolved grants process release".split()
OWN_FIELDS="owner tick pv alive reserve cap channels previous maintenance grant".split()
CONTROLLER_FIELDS="session_id count consumed last_event mode".split()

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
    assert type(p["tick"]) is int and p["tick"] in (0,1)
    if p["tick"]==1:return [dict(action="END_CONTROL",direction=None)]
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
    return dict(schema="E119-A-view-v1",own=p,menu=menu(p) if p["alive"] else [])

def controller_root(freeze,source,world,ledger,own):
    return dict(session_id=h(["E119-controller-v1",freeze,source,world,ledger,own]),
                count=0,consumed=[],last_event=None,mode="EXTERNAL")

TOKENS="A0 A1 B0 B1 LA LB S_C D0 D1 D2 S_E".split()
PAID_LOC=("C","OFFSITE")
MATERIALS=("C","D","E")
def validate_ledger(l,t,world,sha):
    fields(l,LEDGER_FIELDS)
    eq([l["tick"],l["world_sha256"],h(l)],[t,world,sha])
    eq(l["locked_tokens"],[["LA"],["LB"]]);eq(l["retired"],[None,None]);eq(l["missed"],[])
    assert len(l["reserve_tokens"])==2 and all(len(x)<=2 for x in l["reserve_tokens"])
    assert len(l["available"])==5 and l["available"][:2]==[[],[]]
    paid=l["paid"];grants=l["grants"];resolved=l["resolved"]
    assert len(paid)<=4 and len(grants)<=4 and len(resolved)<=8
    for x in paid:
        assert len(x)==5 and digest(x[0]) and x[1] in IDS[:2] and x[2] in TOKENS and x[2] not in ("LA","LB") and x[4] in PAID_LOC and type(x[3]) is int
    eq([[p[1],p[3]] for p in paid],[[o,d] for d in range(4,t+1,4) for o in IDS[:2]])
    for x in grants:
        assert len(x)==6 and digest(x[0]) and digest(x[1]) and x[2] in IDS[:2] and x[3] in MATERIALS and x[4] in TOKENS and x[4] not in ("LA","LB") and type(x[5]) is int and 1<=x[5]<=t
    for x in resolved:
        assert len(x)==5 and digest(x[0]) and x[1] in IDS[:2] and x[2] in MATERIALS and x[3] in ("GRANTED","CONTENDED") and type(x[4]) is int and 1<=x[4]<=t
        if x[3]=="CONTENDED":
            assert any(y[2]==x[2] and y[3]=="GRANTED" and y[4]==x[4] for y in resolved[:resolved.index(x)])
    eq([[g[0],g[2],g[3],"GRANTED",g[5]] for g in grants],[x for x in resolved if x[3]=="GRANTED"])
    for i,o in enumerate(IDS[:2]):
        eq(len(l["reserve_tokens"][i]),2+sum(x[2]==o for x in grants)-sum(x[1]==o for x in paid))
        gs=[x[5] for x in grants if x[2]==o];eq(gs,sorted(set(gs)))
    if t==0:
        eq([l["reserve_tokens"],l["available"],paid,grants,resolved,l["waste"]],
           [[["A0","A1"],["B0","B1"]],[[],[],["S_C"],["D0","D1","D2"],["S_E"]],[],[],[],[]])
    eq(l["offsite"],[p for p in paid if p[4]=="OFFSITE"])
    waste=l["waste"];pending=l["pending"];proc=l["process"];release=l["release"]
    order=lambda x:(x[3],x[0])
    eq(waste,sorted(waste,key=order))
    assert all(x in paid and x[4]=="C" for x in waste)
    sources=[x[0] for x in paid+resolved]+[x[1] for x in grants]
    pe=[]
    if proc is None:
        eq([l["k_remaining"],l["k_used"],pending,release],[2,0,None,None])
    else:
        assert len(proc)==4 and digest(proc[0]) and type(proc[1]) is int and 1<=proc[1]<=t
        eq([l["k_remaining"],l["k_used"]],[0,2]);sources.append(proc[0])
        assert len(proc[2])==2 and len(proc[3])>=2 and len({p[0] for p in proc[3]})==len(proc[3])
        eq(proc[3],sorted(proc[3],key=order));eq(proc[2],proc[3][:2])
        assert all(x in paid and x[4]=="C" and x[3]<proc[1] for x in proc[3]) and all(x not in waste for x in proc[2])
        if pending is not None:
            eq([pending,release],[[proc[0],proc[1]+1,proc[2]],None]);assert pending[1]==t+1
            pe=pending[2]
        else:
            assert release is not None and len(release)==4 and digest(release[0]);sources.append(release[0])
            eq(release[1:],[proc[0],proc[1]+1,[x[2] for x in proc[2]]]);assert release[2]<=t
    assert len(set(sources))==len(sources)
    partition=[x for seq in l["reserve_tokens"]+l["locked_tokens"]+l["available"] for x in seq]+[x[2] for x in waste+l["offsite"]+pe]
    eq(sorted(partition),sorted(TOKENS))
    return [len(seq) for seq in l["available"]]

def validate_checkpoint(raw,want,freeze,source):
    assert 0<len(raw)<=CP_CAP and sha256(raw).hexdigest()==want
    assert re.fullmatch("[0-9a-f]{40}",freeze) and digest(source)
    c=parse(raw);fields(c,CP_FIELDS)
    eq([c["schema"],c["freeze"],c["source_manifest"],c["phase"]],["E119-current-v1",freeze,source,"POSTCOMMIT_PREDECISION"])
    t=c["tick"];assert type(t) is int and 0<=t<=1
    w=c["world"];fields(w,"camera definitions dt environment lights objects version".split())
    assert h(w)==c["world_sha"] and type(w["objects"]) is list and len(w["objects"])==5
    eq([w["version"],w["dt"]],[2,1/32])
    eq(list(w["definitions"]),["box"]);eq(w["environment"]["gravity"],list(ZERO));eq(w["environment"]["ground_enabled"],False)
    fields(w["definitions"]["box"],["description","emotion_motors","joints","parts"])
    assert len(w["definitions"]["box"]["parts"])==1
    fields(w["definitions"]["box"]["parts"][0],"collision half id joint mass material mesh offset primitive rotation sdf visible".split())
    fields(w["environment"],"ambient checker fog_color fog_density gravity ground ground_enabled hdri hdri_strength sky".split())
    fields(w["camera"],["eye","fov","target"])
    assert len(w["lights"])==1
    fields(w["lights"][0],["color","id","intensity","type","vector"])
    part=w["definitions"]["box"]["parts"][0]
    assert part["material"] is part["joint"] is part["mesh"] is part["sdf"] is None
    eq([part["id"],part["primitive"],part["half"],part["offset"],part["rotation"],part["visible"],part["collision"]],["body","box",[.125]*3,list(ZERO),list(ZERO),True,True])
    eq(w["definitions"]["box"]["joints"],[]);eq(w["definitions"]["box"]["emotion_motors"],{})
    eq(len(c["raw"]),5)
    for i,o in enumerate(w["objects"]):
        fields(o,"agent angular_velocity drive_acceleration dynamic emotion friction id kind mass material morph_weights motion motion_loop motion_start motors part_materials position restitution rotation scale velocity".split())
        eq(o["id"],IDS[i]);assert len(o["position"])==len(o["velocity"])==3 and all(number(v) for v in o["position"]+o["velocity"])
        eq(c["raw"][i],[float(v).hex() for v in o["position"]+o["velocity"]])
        eq([o["kind"],o["dynamic"],o["mass"],o["restitution"],o["drive_acceleration"],o["position"][2],o["velocity"][2],o["scale"],o["rotation"],o["angular_velocity"],o["motion_loop"]],
           ["box",True,1.,0.,64.,1.,0.,[1.]*3,list(ZERO),list(ZERO),False])
        fields(o["material"],"color color_lock metallic metallic_map normal_map prompt roughness roughness_map skin_scatter texture".split())
        fields(o["emotion"],"anger fear joy sadness stress surprise trust".split())
        for key in ("motors","part_materials","morph_weights"):eq(o[key],{})
        if i<2:
            fields(o["agent"],"arrival_radius decisions desired distance drain_per_meter energy index intent internal_fear interval memory memory_budget mode next_decision speed waypoints".split())
            eq([o["agent"]["memory"],o["agent"]["mode"],o["agent"]["decisions"],o["agent"]["distance"]],[[],"idle",0,0.]);assert len(o["motion"])==int(t>0)
            if t:
                fields(o["motion"][0],["targets","time","velocity"]);eq(o["motion"][0]["targets"],{})
                eq(o["motion"][0]["time"],0.);eq(o["motion_start"],(t-1)/32)
                assert tuple(o["motion"][0]["velocity"]) in (*CMD.values(),ZERO)
            else:
                eq(o["motion_start"],0.);eq(o["position"],[[0.,-20/64,1.],[-24/64,0.,1.]][i]);eq(o["velocity"],list(ZERO))
            assert tuple(o["velocity"]) in (*CMD.values(),ZERO)
            assert all(abs(v)<=2 and v*64==int(v*64) for v in o["position"][:2])
        else:
            assert o["agent"] is None;eq(o["motion"],[]);eq(o["motion_start"],0.)
            eq(o["position"],[[0.,0.,1.],[0.,-44/64,1.],[-44/64,0.,1.]][i-2]);eq(o["velocity"],list(ZERO))
    eq(c["initial_passive"],c["raw"][2:]);eq(c["role_patches"],[]);eq(c["terminal_raw"],{})
    l=c["ledger"];stocks=validate_ledger(l,t,c["world_sha"],c["ledger_sha"])
    eq([c["owner_pending"],c["env_pending"]],["NONE",l["pending"] is not None])
    eq([len(c["own"]),len(c["rays"]),len(c["local"])],[2,2,2])
    eq(c["own_sha"],[h(p) for p in c["own"]])
    for i,p in enumerate(c["own"]):
        fields(p,OWN_FIELDS)
        eq([p["owner"],p["tick"],p["pv"],p["alive"],p["reserve"],p["cap"]],[IDS[i],t,c["raw"][i],True,len(l["reserve_tokens"][i]),2])
        eq(len(p["channels"]),4);eq(len(c["rays"][i]),4);eq(len(c["local"][i]),4)
        for j,ch in enumerate(p["channels"]):
            fields(ch,["direction","rays","material","stock","status"])
            band=c["rays"][i][j];gate=c["local"][i][j]
            assert len(band)==3 and len(gate)==7
            for entry in band:
                assert len(entry)==2 and (entry[0]=="NO_RETURN" or 0<f64(entry[0])<=1) and all(x in IDS and x!=IDS[i] for x in entry[1])
                assert len(set(entry[1]))==len(entry[1])<=4 and (entry[0]=="NO_RETURN")== (not entry[1])
            reading,ids=band[1]
            candidate=ids[0] if len(ids)==1 else None
            rest=tuple(w["objects"][i]["velocity"])==ZERO
            mat=candidate in MATERIALS
            target=w["objects"][IDS.index(candidate)] if candidate is not None else None
            target_rest=target is not None and tuple(target["velocity"])==ZERO
            gap=None if target is None else max(abs(w["objects"][i]["position"][k]-target["position"][k])-.25 for k in (0,1))
            distance=reading!="NO_RETURN" and .125<f64(reading)<=.1875
            eligible=bool(rest and mat and target_rest and distance and gap is not None and gap>0)
            eq(gate,[candidate,rest,mat,target_rest,distance,None if gap is None else float(gap).hex(),eligible])
            m=gate[0] if gate[-1] else None
            stock=None if m is None else stocks[IDS.index(m)]
            eq(ch,dict(direction=CHANNELS[j],rays=[v[0] for v in band],material=m,stock=stock,
                       status="UNAVAILABLE" if m is None else "AVAILABLE" if stock else "EMPTY"))
        expected_prev="INIT" if t==0 else next((k for k,v in CMD.items() if list(v)==w["objects"][i]["motion"][0]["velocity"]),None)
        if t:
            if expected_prev is None:assert p["previous"] in ("H","COLLECT_ONE")
            else:eq(p["previous"],expected_prev)
        else:eq(p["previous"],"INIT")
        maintenance="NONE" if t==0 else "PAID" if t%4==0 else "NOT_DUE"
        grant="NONE" if t==0 else next((x[3] for x in l["resolved"] if x[1]==IDS[i] and x[4]==t),"NO_OWN_COLLECT")
        eq([p["maintenance"],p["grant"]],[maintenance,grant])
    ctrl=c["controller"];fields(ctrl,CONTROLLER_FIELDS)
    eq([ctrl["count"],ctrl["mode"]],[t,"EXTERNAL"]);assert digest(ctrl["session_id"])
    consumed=ctrl["consumed"];assert len(consumed)==t
    for cmd,nonce in consumed:
        assert digest(cmd) and re.fullmatch("[A-Za-z0-9_-]{1,32}",nonce)
    assert len({x[0] for x in consumed})==t==len({x[1] for x in consumed})
    fields(c["anchor"],["pre_sha256","return_sha256"])
    if t==0:
        eq(ctrl,controller_root(freeze,source,c["world_sha"],c["ledger_sha"],c["own_sha"][0]))
        eq([c["parent_checkpoint_sha256"],c["accepted_command_sha256"],c["anchor"]],
           [None,None,dict(pre_sha256=None,return_sha256=None)])
    else:
        assert digest(c["parent_checkpoint_sha256"]) and c["accepted_command_sha256"]==consumed[-1][0]
        assert all(digest(v) for v in c["anchor"].values()) and digest(ctrl["last_event"])
    g=c["guard"]
    eq(g,[t,t,t,2*t,24*(t+1),0,c["world_sha"],c["ledger_sha"],c["own_sha"]])
    assert type(c["action_counts"]) is dict and all(k in ("EXTERNAL_A","FULL","ZERO_AT_NEXT_DUE","LOCAL_AVAILABLE","NO_WIDTH_CLEAR","BRAKE_DIRECTION_CHANGE","FINITE_CLEAR_CENTER","BOUNDED_MISS_CLEAR") and type(v) is int and v>0 for k,v in c["action_counts"].items())
    assert sum(c["action_counts"].values())==2*t and c["action_counts"].get("EXTERNAL_A",0)==t
    assert type(c["outcome_counts"]) is dict and all(k in ("GRANTED","CONTENDED") and type(v) is int and v>0 for k,v in c["outcome_counts"].items())
    eq(c["outcome_counts"],{k:sum(x[3]==k for x in l["resolved"]) for k in ("GRANTED","CONTENDED") if any(x[3]==k for x in l["resolved"])})
    return c

def binding(c,want,vh):
    return h(["E119-A-binding-v1",want,c["controller"]["session_id"],c["tick"],vh])
def command_schema(c):
    assert type(c["tick"]) is int and c["tick"] in (0,1)
    assert c["controller"]["mode"]=="EXTERNAL" and c["controller"]["count"]==c["tick"]
    return "E119-A-command-v1" if c["tick"]==0 else "E119-A-end-v1"

def validate_command(c,want,raw,chash):
    assert 0<len(raw)<=COMMAND_CAP and sha256(raw).hexdigest()==chash
    cmd=parse(raw);fields(cmd,COMMAND_FIELDS)
    v=view(c["own"][0]);vh=h(v);ctrl=c["controller"]
    eq({k:cmd[k] for k in COMMAND_FIELDS if k not in ("nonce","action","direction")},
       dict(schema=command_schema(c),controller_session_id=ctrl["session_id"],owner="A",parent_checkpoint_sha256=want,
            source_tick=c["tick"],phase=c["phase"],source_world_sha256=c["world_sha"],source_ledger_sha256=c["ledger_sha"],
            source_own_sha256=c["own_sha"][0],view_sha256=vh,opaque_binding_sha256=binding(c,want,vh)))
    assert type(cmd["nonce"]) is str and re.fullmatch("[A-Za-z0-9_-]{1,32}",cmd["nonce"])
    assert all(chash!=x[0] and cmd["nonce"]!=x[1] for x in ctrl["consumed"])
    assert dict(action=cmd["action"],direction=cmd["direction"]) in v["menu"]
    assert (cmd["action"]=="END_CONTROL")== (c["tick"]==1)
    if c["tick"]==1:assert cmd["direction"] is None
    return cmd

def build_command(c,want,action,direction,nonce):
    # Host authority only: wrap an already independently issued choice.
    # No default, automatic selection, external calls, file write or native.
    vh=h(view(c["own"][0]))
    cmd=dict(schema=command_schema(c),controller_session_id=c["controller"]["session_id"],owner="A",
        parent_checkpoint_sha256=want,source_tick=c["tick"],phase=c["phase"],
        source_world_sha256=c["world_sha"],source_ledger_sha256=c["ledger_sha"],
        source_own_sha256=c["own_sha"][0],view_sha256=vh,opaque_binding_sha256=binding(c,want,vh),
        nonce=nonce,action=action,direction=direction)
    b=canon(cmd);validate_command(c,want,b,sha256(b).hexdigest())
    return b

def detached_checks(c,want,raw,chash):
    valid=validate_command(c,want,raw,chash);out=[]
    for key,val in (("parent_checkpoint_sha256","0"*64),("source_tick",c["tick"]-1),("phase","PRECOMMIT"),
                    ("controller_session_id","0"*64),("owner","B"),("nonce","!"),("action","EDIT"),
                    ("schema","E119-A-end-v1" if c["tick"]==0 else "E119-A-command-v1"),
                    ("action","END_CONTROL" if c["tick"]==0 else "H"),
                    ("source_world_sha256","0"*64),("source_ledger_sha256","0"*64),
                    ("direction","INVALID"),("source_own_sha256","0"*64),("view_sha256","0"*64),("opaque_binding_sha256","0"*64)):
        bad=deepcopy(valid);bad[key]=val;b=canon(bad);z=sha256(b).hexdigest()
        try:validate_command(c,want,b,z)
        except AssertionError:out.append(["cross_phase_action" if key=="action" and val!="EDIT" else key,z,"REJECT"])
        else:raise AssertionError("detached invalid accepted")
    # Detached duplicate controller list only; not a coherent CP or native state.
    duplicate=deepcopy(c);duplicate["controller"]["consumed"].append([chash,valid["nonce"]])
    try:validate_command(duplicate,want,raw,chash)
    except AssertionError:out.append(["duplicate",chash,"REJECT"])
    else:raise AssertionError("detached duplicate accepted")
    if c["tick"]==1:
        oldnonce=c["controller"]["consumed"][0][1]
        bad=deepcopy(valid);bad["nonce"]=oldnonce;b=canon(bad);z=sha256(b).hexdigest()
        try:validate_command(c,want,b,z)
        except AssertionError:out.append(["previous_nonce",z,"REJECT"])
        else:raise AssertionError("previous movement nonce accepted")
    variants=[("CONTROL_MODE",lambda x:x["controller"].update(mode="NATIVE")),
              ("K_STATE",lambda x:x["ledger"].update(k_remaining=1)),
              ("TOKEN_PARTITION",lambda x:x["ledger"]["available"][2].append("LA")),
              ("OWN_SOURCE",lambda x:x["own"][0]["pv"].__setitem__(0,"0x1.0p+1"))]
    if c["ledger"]["pending"] is not None:
        variants.append(("PENDING_DUE",lambda x:x["ledger"]["pending"].__setitem__(1,c["tick"]+2)))
    for label,mutate in variants:
        bad=deepcopy(c);mutate(bad);bad["ledger_sha"]=h(bad["ledger"]);bad["own_sha"]=[h(o) for o in bad["own"]]
        bad["guard"][7]=bad["ledger_sha"];bad["guard"][8]=bad["own_sha"]
        b=canon(bad);z=sha256(b).hexdigest()
        try:validate_checkpoint(b,z,c["freeze"],c["source_manifest"])
        except AssertionError:out.append([label,z,"REJECT"])
        else:raise AssertionError("detached invalid CP accepted")
    return dict(kind="DETACHED_COMMAND_NEGATIVES",actual_effects=0,native_calls=0,checks=out)
