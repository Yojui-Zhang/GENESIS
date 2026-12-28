"""E108 exact current-cut, stdlib-only data admission (not hostile security)."""
import json, math
from hashlib import sha256
from copy import deepcopy
CAP=16384
CHUNK=3072
SOURCE="cf2ea4bd1bc89ec728de364b3ab5f944f23ac77c2c9a1705f6c6a65a697cc906"
WORLD="e7fd1e45765be56cb2b75407869c89c5de0557cba7f0455422020898e1ba8b8c"
LEDGER="cbff15219d3058ac8033de38147e854fc0936d76b6de70fe67ba010b7496fae5"
OWN=["f993d2743f86191b483ab52e9979b339854c1c438f95e850a65114539a24259d","6c97729149b5ff25a6cc32a19827dbd4de36596bb09fb20a2aff0d12e00e7f43"]
PROCESS="2537bda22eab1e32af98e9a715df644dd0692911d0cb08f37c637f16df25119d"
KEYS="schema source tick phase owner_pending env_pending world world_sha raw ledger ledger_sha own own_sha rays local initial_passive counters role_patches terminal_raw action_counts outcome_counts anchors".split()
P_KEYS="kind tick source_sha256 request_sha256 old_ledger_sha256 active time_hex own_sha256 choices claims accepted_tracks".split()
R_KEYS="kind tick committed_world_sha256 ledger_sha256 role_patch own_sha256 due_events grant_events environment_events".split()

def canon(v):
    return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode("ascii")
def h(v): return sha256(canon(v)).hexdigest()
def unique(pairs):
    d={}
    for k,v in pairs:
        assert k not in d
        d[k]=v
    return d
def parse(raw):
    assert raw.isascii()
    v=json.loads(raw,object_pairs_hook=unique,parse_constant=lambda x: (_ for _ in ()).throw(ValueError(x)))
    assert canon(v)==raw
    return v
def fields(v,keys):
    assert type(v) is dict and set(v)==set(keys)
def eq(a,b):
    assert canon(a)==canon(b)
def require(condition,reason):
    if not condition: raise ValueError(reason)

def validate_checkpoint(raw,want):
    assert 0<len(raw)<=CAP and sha256(raw).hexdigest()==want
    c=parse(raw);fields(c,KEYS)
    eq([c["schema"],c["source"],c["tick"],c["phase"],c["owner_pending"],c["env_pending"]],
       ["E108-current-v1",SOURCE,9,"POSTCOMMIT_PREDECISION","NONE",True])
    l=c["ledger"];fields(l,"tick world_sha256 reserve_tokens locked_tokens available waste offsite pending k_remaining k_used retired paid missed resolved grants process release".split())
    require([l["k_remaining"],l["k_used"]]==[0,2] and l["process"] is not None and l["pending"] is not None,"K_STATE")
    p=l["process"];pend=l["pending"]
    require(pend[1]==p[1]+1==c["tick"]+1,"PENDING_DUE")
    require(pend[0]==p[0] and pend[2]==p[2]==p[3][:2] and all(e in l["paid"] and e[4]=="C" and e[3]<p[1] for e in p[2]),"PENDING_LINEAGE")
    eq(p[:2],[PROCESS,9]);eq(l["tick"],9)
    partition=[t for seq in l["reserve_tokens"]+l["locked_tokens"]+l["available"] for t in seq]+[e[2] for e in l["waste"]+l["offsite"]+pend[2]]
    eq(sorted(partition),sorted("A0 A1 B0 B1 LA LB S_C D0 D1 D2 S_E".split()))
    eq(l["reserve_tokens"],[["S_C"],["S_E"]]);eq(l["locked_tokens"],[["LA"],["LB"]])
    eq(l["available"],[[],[],[],["D0","D1","D2"],[]]);eq(l["retired"],[None,None])
    eq([l["waste"],l["missed"],l["release"]],[[],[],None])
    eq(len(l["paid"]),4);eq(len(l["grants"]),2);eq(len(l["resolved"]),2)
    eq(l["offsite"],[e for e in l["paid"] if e[4]=="OFFSITE"])
    eq([(e[1],e[2],e[3],e[4]) for e in l["paid"]],[["A","A0",4,"C"],["B","B0",4,"OFFSITE"],["A","A1",8,"C"],["B","B1",8,"OFFSITE"]])
    a=c["anchors"];fields(a,["p","r","p_sha","r_sha"])
    pre=a["p"];ret=a["r"];fields(pre,P_KEYS);fields(ret,R_KEYS)
    eq([pre["kind"],ret["kind"],pre["tick"],ret["tick"]],["precommit","return",9,9])
    eq(pre["active"],[True,True]);eq(pre["claims"],[None,None])
    eq(ret["due_events"],[]);eq(ret["grant_events"],[]);eq(ret["role_patch"],[])
    eq(ret["environment_events"],[["PROCESS2",p,10,0,2]])
    own=c["own"];eq(len(own),2)
    for i,o in enumerate(own):
        fields(o,"owner tick pv alive reserve cap channels previous maintenance grant".split())
        require(o["previous"]==pre["choices"][i]["action"],"OWN_PREVIOUS")
        eq([o["owner"],o["tick"],o["alive"],o["reserve"],o["cap"],o["previous"],o["maintenance"],o["grant"]],
           ["AB"[i],9,True,1,2,"SE"[i],"NOT_DUE","NO_OWN_COLLECT"])
        eq(o["pv"],c["raw"][i]);eq(len(o["channels"]),4)
        for j,ch in enumerate(o["channels"]):
            fields(ch,"direction rays material stock status".split())
            eq([ch["direction"],ch["material"],ch["stock"],ch["status"]],["NESW"[j],None,None,"UNAVAILABLE"])
            eq(ch["rays"],[r[0] for r in c["rays"][i][j]])
            eq(c["local"][i][j][-1],False)
    eq(c["counters"],[9,9,18,18,240,0]);eq(c["role_patches"],[]);eq(c["terminal_raw"],{})
    eq(c["action_counts"],dict(FULL=14,LOCAL_AVAILABLE=2,FINITE_CLEAR_CENTER=2))
    eq(c["outcome_counts"],dict(GRANTED=2))
    eq(c["initial_passive"],c["raw"][2:])
    eq(len(c["raw"]),5)
    for i,o in enumerate(c["world"]["objects"]):
        eq(o["id"],"ABCDE"[i]);eq(c["raw"][i],[float(v).hex() for v in o["position"]+o["velocity"]])
    eq(c["world_sha"],WORLD);eq(h(c["world"]),WORLD);eq(l["world_sha256"],WORLD)
    eq(c["ledger_sha"],LEDGER);eq(h(l),LEDGER)
    eq(c["own_sha"],OWN);eq([h(o) for o in own],OWN)
    eq([ret["committed_world_sha256"],ret["ledger_sha256"],ret["own_sha256"]],[WORLD,LEDGER,OWN])
    # Exact read-only historical anchors are evaluator admission only.
    eq([a["p_sha"],a["r_sha"],h(pre),h(ret),h(c["rays"]),h(c["local"])],ANCHOR_PINS)
    return c

def negatives(raw,want):
    original=validate_checkpoint(raw,want); results=[]
    for i,reason in enumerate(["K_STATE","PENDING_DUE","PENDING_LINEAGE","OWN_PREVIOUS"]):
        c=deepcopy(original);l=c["ledger"]
        if i==0:l["k_remaining"],l["k_used"]=2,0
        if i==1:l["pending"][1]=11
        if i==2:l["pending"][2][1][0]=l["offsite"][1][0]
        if i==3:c["own"][1]["previous"]="H"
        c["ledger_sha"]=h(l);c["own_sha"]=[h(o) for o in c["own"]]
        b=canon(c);d=sha256(b).hexdigest()
        try: validate_checkpoint(b,d)
        except ValueError as e:
            assert str(e)==reason
            results.append([reason,d])
        else: raise AssertionError("negative admitted")
    return results

ANCHOR_PINS=['ccd6f9a4bd21ca140183cdc56812719955d51927c059a61287d08bd8c936d0bd', '36751349086dcd007cf392a80061bb95eb5911da9a8ee54c4f80deb8f931a78d', 'ccd6f9a4bd21ca140183cdc56812719955d51927c059a61287d08bd8c936d0bd', '0b1026e18a82e13c2c323a064b0db9f273b78d1edb13efb824289034a633fa91', '12059416eb52fa82c21cab6680c37f43e82128973b1e4035a0f3498b6388c6e0', 'fdd49c498002d71ea0819fda7e90eb806c944b79afcea308e6717a3a785b1ee3']
