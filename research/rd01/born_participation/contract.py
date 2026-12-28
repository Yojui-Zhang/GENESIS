"""E127 lossless compact current-cut checkpoint and external command contract.

No project/native imports. Fixed schemas, no persistence/platform.
"""
import json
from hashlib import sha256
import math
import re

CP_CAP=16384
VIEW_CAP=2048
COMMAND_CAP=2048
CHUNK=3072
CHANNELS=("N","E","S","W")
ZERO=(0.,0.,0.)
CMD={"N":(0.,2.,0.),"E":(2.,0.,0.),"S":(0.,-2.,0.),"W":(-2.,0.,0.)}
OWN="owner tick pv alive reserve cap channels previous maintenance grant continuation due_in".split()
CURRENT=[x for x in OWN if x!="pv"]
CHANNEL="direction rays material stock status peer".split()
FIELDS="schema freeze source_manifest phase tick world world_sha ledger ledger_sha current current_sha previous previous_sha rays local latches initial_passive terminal_raw counters action_counts consent_counts anchors raw_bytes meta_bytes control".split()
CONTROL="session_id owner birth_source count mode parent_checkpoint_sha256 accepted_command_sha256 accepted_nonce last_event_sha256".split()
COMMAND="schema session_id owner birth_source parent_checkpoint_sha256 source_tick phase source_world_sha256 source_ledger_sha256 source_own_sha256 view_sha256 opaque_binding_sha256 nonce action direction".split()
LEDGER="tick world_sha256 roster reserve_tokens locked_tokens available waste offsite pending k_remaining k_used paid missed resolved grants process release births original_locked retirements body_releases".split()
TOKENS="A0 A1 A2 B0 B1 LA0 LA1 LB0 LB1 L0 L1 L2 L3 L4 L5 R0 R1 R2".split()


def canon(v):return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode("ascii")
def h(v):return sha256(canon(v)).hexdigest()
def fields(v,keys):assert type(v) is dict and set(v)==set(keys)
def eq(a,b):assert canon(a)==canon(b)
def digest(v):return type(v) is str and re.fullmatch("[0-9a-f]{64}",v) is not None
def integer(v,lo,hi):return type(v) is int and lo<=v<=hi
def unique(pairs):
    out={}
    for k,v in pairs:
        assert k not in out
        out[k]=v
    return out
def parse(raw):
    assert type(raw) is bytes and raw.isascii()
    out=json.loads(raw,object_pairs_hook=unique,parse_constant=lambda x:(_ for _ in ()).throw(ValueError(x)))
    assert canon(out)==raw
    return out
def f64(x):
    assert type(x) is str
    v=float.fromhex(x);assert math.isfinite(v) and v.hex()==x
    return v
def pv(world,owner):
    obj,=tuple(x for x in world["objects"] if x["id"]==owner)
    return [float(v).hex() for v in obj["position"]+obj["velocity"]]

def pack_own(own,current):
    if own is None:return None
    fields(own,OWN)
    out=dict(own)
    out["channels"]=[list(c[k] for k in CHANNEL) for c in own["channels"]]
    for c in own["channels"]:fields(c,CHANNEL)
    return [out[k] for k in (CURRENT if current else OWN)]

def unpack_own(packed,current,world=None):
    if packed is None:return None
    keys=CURRENT if current else OWN
    assert type(packed) is list and len(packed)==len(keys)
    out=dict(zip(keys,packed,strict=True))
    assert type(out["channels"]) is list and len(out["channels"])==4
    ch=[]
    for c in out["channels"]:
        assert type(c) is list and len(c)==len(CHANNEL)
        ch.append(dict(zip(CHANNEL,c,strict=True)))
    out["channels"]=ch
    if current:out["pv"]=pv(world,out["owner"])
    eq(pack_own(out,current),packed)
    return out

def valid_own(p,owner,tick):
    fields(p,OWN)
    eq([p["owner"],p["tick"],p["cap"]],[owner,tick,4])
    assert type(p["alive"]) is bool and integer(p["reserve"],0,4) and integer(p["due_in"],1,4)
    assert len(p["pv"])==6 and tuple(f64(x) for x in p["pv"][3:]) in (ZERO,*CMD.values())
    assert all((f64(x)*64).is_integer() for x in p["pv"])
    assert tuple(c["direction"] for c in p["channels"])==CHANNELS
    for c in p["channels"]:
        fields(c,CHANNEL);assert len(c["rays"])==3 and type(c["peer"]) is bool
        assert all(r=="NO_RETURN" or 0<f64(r)<=1 for r in c["rays"])
        if c["status"]=="UNAVAILABLE":assert c["material"] is c["stock"] is None
        else:
            assert c["material"] in ("L","R","A","B","C") and integer(c["stock"],0,18)
            assert c["status"]==("AVAILABLE" if c["stock"] else "EMPTY") and not c["peer"]
        if c["peer"] or c["material"] is not None:assert tuple(f64(x) for x in p["pv"][3:])==ZERO
    assert all(type(p[k]) is str and len(p[k])<=32 for k in ("previous","maintenance","grant","continuation"))

def menu(p):
    valid_own(p,p["owner"],p["tick"])
    assert p["alive"] and p["reserve"]<p["cap"]
    out=[dict(action="H",direction=None)]
    if p["reserve"]==0 and p["due_in"]==1:return out
    v=tuple(f64(x) for x in p["pv"][3:])
    for c in p["channels"]:
        d=c["direction"]
        if (v==ZERO or v==CMD[d]) and all(r=="NO_RETURN" or 12/64<f64(r)<=1 for r in c["rays"]):
            out.append(dict(action=d,direction=d))
        if v==ZERO and c["status"]=="AVAILABLE":
            out.append(dict(action="COLLECT_ONE",direction=d))
    return out

def view(c):
    p=unpack_own(c["current"][owner_index(c)],True,c["world"])
    assert p is not None and p["alive"]
    if c["control"]["count"]==0:
        options=menu(p);assert len(options)>=2
    else:options=[dict(action="END_CONTROL",direction=None)]
    return dict(schema="E127-private-view-v1",own=p,menu=options)

def owner_index(c):
    return [r[0] for r in c["ledger"]["roster"]].index(c["control"]["owner"])

def session_id(freeze,source,owner,birth,tick,w,l,own):
    return h(["E127-session-v1",freeze,source,owner,birth,tick,w,l,own])

def validate_checkpoint(raw,expected,freeze,source):
    assert 0<len(raw)<=CP_CAP and digest(expected) and sha256(raw).hexdigest()==expected
    assert type(freeze) is str and re.fullmatch("[0-9a-f]{40}",freeze) and digest(source)
    c=parse(raw);fields(c,FIELDS)
    eq([c["schema"],c["freeze"],c["source_manifest"],c["phase"]],["E127-packed-current-v1",freeze,source,"POSTCOMMIT_PREDECISION"])
    t=c["tick"];assert integer(t,1,15) and digest(c["world_sha"]) and digest(c["ledger_sha"])
    w,l=c["world"],c["ledger"];assert h(w)==c["world_sha"] and h(l)==c["ledger_sha"]
    fields(w,"camera definitions dt environment lights objects version".split());fields(l,LEDGER)
    eq([l["tick"],l["world_sha256"]],[t,c["world_sha"]])
    roster=l["roster"];assert len(roster)==3 and [r[0] for r in roster]==["A","B","C"]
    assert all(len(r)==4 and integer(r[1],0,t) and r[1]==r[2] and (r[3] is None or integer(r[3],r[1]+1,t)) for r in roster)
    assert len(l["births"])==1 and len(l["births"][0])==9
    b=l["births"][0];assert digest(b[0]) and b[4]==roster[2][0] and b[1]==roster[2][1]>0
    assert [o["id"] for o in w["objects"]]==["A","B","L","R","C"]
    assert len(l["reserve_tokens"])==len(l["locked_tokens"])==len(l["original_locked"])==3 and len(l["available"])==5
    part=[v for seq in l["reserve_tokens"]+l["locked_tokens"]+l["available"] for v in seq]
    part += [v[2] for v in l["waste"]+l["offsite"]+(l["pending"][2] if l["pending"] else [])]
    assert sorted(part)==sorted(TOKENS) and len(set(part))==18
    assert l["k_remaining"] in (0,2) and l["k_used"] in (0,2) and l["k_remaining"]+l["k_used"]==2
    assert len(l["grants"])<=17 and len(l["paid"])<=11 and len(l["resolved"])<=48
    for key in ("current","current_sha","previous","previous_sha","rays","local","latches"):
        assert type(c[key]) is list and len(c[key])==3
    for i,(owner,born,phase,retired) in enumerate(roster):
        now=unpack_own(c["current"][i],True,w);prev=unpack_own(c["previous"][i],False)
        if retired is not None and retired<t:
            assert now is prev is c["current_sha"][i] is c["previous_sha"][i] is c["rays"][i] is c["local"][i] is c["latches"][i] is None
        else:
            assert now is not None;valid_own(now,owner,t);assert h(now)==c["current_sha"][i]
            assert now["alive"]==(retired is None) and now["reserve"]==len(l["reserve_tokens"][i])
            assert now["due_in"]==4-(t-phase)%4
            assert len(c["rays"][i])==len(c["local"][i])==4
            for channel,ray,reach in zip(now["channels"],c["rays"][i],c["local"][i],strict=True):
                assert len(ray)==3 and len(reach)==9
                eq(channel["rays"],[v[0] for v in ray])
                if channel["material"] is not None:
                    assert reach[-2] and reach[0]==channel["material"]
                    k=["L","R"]+[r[0] for r in roster]
                    assert channel["stock"]==len(l["available"][k.index(channel["material"])])
                else:assert not reach[-2]
                assert channel["peer"]==reach[-1]
            if retired is not None:
                assert prev is c["previous_sha"][i] is c["latches"][i] is None
            else:
                assert len(c["latches"][i])==4 and all(type(x) is bool for x in c["latches"][i])
                if t==born:
                    assert prev is c["previous_sha"][i] is None
                    assert c["latches"][i]==[False]*4 and now["previous"]=="INIT"
                else:
                    assert prev is not None;valid_own(prev,owner,t-1)
                    assert prev["alive"] and h(prev)==c["previous_sha"][i]
    assert len(c["initial_passive"])==2
    eq(c["initial_passive"],[pv(w,m) for m in ("L","R")])
    expected_retired={r[0]:pv(w,r[0]) for r in roster if r[3] is not None}
    eq(c["terminal_raw"],expected_retired)
    counters=c["counters"];assert len(counters)==7 and all(integer(v,0,1000) for v in counters)
    assert counters[0]==counters[1]==t and counters[3]==2+counters[2]+counters[6]
    assert counters[5]==len(expected_retired) and counters[6]==1
    assert all(type(k) is str and integer(v,1,48) for key in ("action_counts","consent_counts") for k,v in c[key].items())
    assert sum(c["action_counts"].values())==counters[2]
    assert integer(c["raw_bytes"],0,448976) and integer(c["meta_bytes"],0,32768)
    fields(c["anchors"],("pre_sha256","return_sha256"))
    assert all(digest(v) for v in c["anchors"].values())
    ctrl=c["control"];fields(ctrl,CONTROL)
    assert ctrl["owner"]==b[4] and ctrl["birth_source"]==b[0] and ctrl["mode"]=="EXTERNAL"
    assert digest(ctrl["session_id"]) and integer(ctrl["count"],0,1)
    i=owner_index(c);assert roster[i][3] is None and t>roster[i][1]
    if ctrl["count"]==0:
        assert t<=14 and t-roster[i][1]>=1
        assert ctrl["parent_checkpoint_sha256"] is ctrl["accepted_command_sha256"] is ctrl["accepted_nonce"] is ctrl["last_event_sha256"] is None
        assert ctrl["session_id"]==session_id(freeze,source,ctrl["owner"],ctrl["birth_source"],t,c["world_sha"],c["ledger_sha"],c["current_sha"][i])
    else:
        assert all(digest(ctrl[k]) for k in ("parent_checkpoint_sha256","accepted_command_sha256","accepted_nonce","last_event_sha256"))
    assert len(canon(view(c)))<=VIEW_CAP
    return c

def binding(c,want,vsha):
    ctrl=c["control"];i=owner_index(c)
    return h(["E127-opaque-v1",ctrl["session_id"],ctrl["owner"],ctrl["birth_source"],ctrl["count"],want,
              c["tick"],c["world_sha"],c["ledger_sha"],c["current_sha"][i],vsha])

def validate_command(raw,expected,c,want,phase):
    assert 0<len(raw)<=COMMAND_CAP and digest(expected) and sha256(raw).hexdigest()==expected
    cmd=parse(raw);fields(cmd,COMMAND);ctrl=c["control"];i=owner_index(c)
    assert phase in ("MOVE","END") and ctrl["count"]==int(phase=="END")
    v=view(c);vsha=h(v)
    eq([cmd[k] for k in ("schema","session_id","owner","birth_source","parent_checkpoint_sha256","source_tick","phase","source_world_sha256","source_ledger_sha256","source_own_sha256","view_sha256","opaque_binding_sha256")],
       ["E127-"+phase.lower()+"-v1",ctrl["session_id"],ctrl["owner"],ctrl["birth_source"],want,c["tick"],phase,c["world_sha"],c["ledger_sha"],c["current_sha"][i],vsha,binding(c,want,vsha)])
    assert digest(cmd["nonce"]) and cmd["nonce"]!=ctrl["accepted_nonce"]
    assert dict(action=cmd["action"],direction=cmd["direction"]) in v["menu"]
    return cmd
