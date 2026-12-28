"""E102 strict, bounded, stdlib-only current-source checkpoint admission."""
from base64 import b64decode,b64encode
from copy import deepcopy
from hashlib import sha256
import json
import math
import struct

CAP,CHUNK=12288,3072
SCHEMA="E102_CHECKPOINT_V1"
PHASE="POSTCOMMIT_PREDECISION"
NATIVE_ORIGINAL="e589443b7572fb3b3bbcd32299a121dad4e583f8db1d77967f4ad0e08485b44d"
FIELDS=set("schema tick phase pending case root retain source world world_sha raw raw_sha circuit circuit_sha own own_sha state state_sha bands local geometry_sha witnesses witnesses_sha".split())
WORLD_FIELDS=set("version definitions objects environment lights camera dt".split())
OBJECT_FIELDS=set("id kind position rotation scale velocity angular_velocity mass dynamic restitution friction material part_materials motors emotion motion motion_start motion_loop drive_acceleration agent morph_weights".split())
ZERO=[0.,0.,0.]
HOME=[0.,0.,1.,0.,0.,0.]
CLOSED_BANDS=[[16,16,16],[12,12,12],[16,16,16],[12,12,12]]

class ContractError(ValueError): pass

def require(ok,reason):
    if not ok: raise ContractError(reason)

def canon(v):
    return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode("ascii")

def digest(b): return sha256(b).hexdigest()
def h(v): return digest(canon(v))
def hs(v): return type(v) is str and len(v)==64 and all(c in "0123456789abcdef" for c in v)
def seq(v,n): return type(v) is list and len(v)==n
def fields(v,k): return type(v) is dict and set(v)==set(k)
def eq(a,b): return canon(a)==canon(b)

def unique(pairs):
    out={}
    for k,v in pairs:
        require(k not in out,"DUPLICATE_JSON_FIELD")
        out[k]=v
    return out

def bad(_): raise ContractError("NONFINITE_JSON")

def parse(raw):
    try:
        value=json.loads(raw.decode("ascii"),object_pairs_hook=unique,parse_constant=bad)
        require(canon(value)==raw,"NONCANONICAL_JSON")
        return value
    except ContractError: raise
    except (ValueError,TypeError,OverflowError,UnicodeError,RecursionError):
        raise ContractError("INVALID_CANONICAL_JSON") from None

def blob(v,n):
    try:
        require(type(v) is str,"EXPLICIT_BASE64")
        raw=b64decode(v,validate=True)
        require(len(raw)==n and b64encode(raw).decode("ascii")==v,"EXACT_BASE64")
        return raw
    except ContractError: raise
    except (ValueError,TypeError): raise ContractError("EXACT_BASE64") from None

def b64(v): return b64encode(v).decode("ascii")
def pv_bytes(v):
    require(seq(v,5) and all(seq(row,6) for row in v),"RAW_SHAPE")
    require(all(type(x) in (int,float) and math.isfinite(x) for row in v for x in row),"FINITE_PV")
    return struct.pack(">30d",*(x for row in v for x in row))

def unpack(raw):
    a=struct.unpack(">30d",blob(raw,240))
    require(all(math.isfinite(x) for x in a),"FINITE_PV")
    return [list(a[i:i+6]) for i in range(0,30,6)]

def geometry(raw):
    """Evaluator-only exact q rectangle check, never a new actor observation."""
    p=unpack(raw)
    q=[[round(x*64) for x in v[:2]] for v in p]
    require(all(x*64==round(x*64) for v in p for x in v[:3]),"DYADIC_PV")
    bands=[]
    for dx,dy in ((0,1),(1,0),(0,-1),(-1,0)):
        row=[]
        for offset in (-8,0,8):
            x,y=q[0][0]+(offset if dx==0 else 0),q[0][1]+(offset if dy==0 else 0)
            hits=[]
            for i,(cx,cy) in enumerate(q[1:],1):
                require(not (abs(x-cx)<=8 and abs(y-cy)<=8),"RAY_ORIGIN_OVERLAP")
                if dx and abs(y-cy)<=8: dist=dx*(cx-x)-8
                elif dy and abs(x-cx)<=8: dist=dy*(cy-y)-8
                else: continue
                if 0<dist<=64: hits.append((dist,i))
            d=min((v for v,i in hits),default=None)
            row.append([d,[i for v,i in hits if v==d]])
        bands.append(row)
    local=[]
    for i,d in ((1,3),(2,1)):
        dist,ids=bands[d][1]
        gap=max(abs(q[0][j]-q[i][j])-16 for j in range(2))
        rest=p[0][3:]==p[i][3:]==ZERO
        local.append([i,gap,rest,bool(ids==[i] and rest and 8<dist<=12 and gap>0 and p[0]==HOME)])
    return bands,local

def owner(c,raw,bands,local,previous,ack):
    return [c[0],c[6],3 if c[6]==1 else 2,unpack(raw)[0],[[x[0] for x in b] for b in bands],
            [g[3] for g in local],c[2],previous,ack,c[8]]

def observed(own):
    require(seq(own,10) and own[3]==HOME and own[6]==2,"WITNESS_OPEN_OWNER")
    n,s=own[4][0],own[4][2]
    if n==[None]*3 and s==[16]*3:return 1
    if s==[None]*3 and n==[16]*3:return 2
    raise ContractError("WITNESS_OPEN_RAYS")

def validate_checkpoint(data,want):
    require(type(data) is bytes and 0<len(data)<=CAP,"CHECKPOINT_BYTES_CAP")
    require(hs(want) and digest(data)==want,"CHECKPOINT_DIGEST")
    p=parse(data)
    require(fields(p,FIELDS),"EXACT_CHECKPOINT_FIELDS")
    require(p["schema"]==SCHEMA and type(p["tick"]) is int and p["tick"]==28 and p["phase"]==PHASE
            and p["pending"] is None and p["case"]==p["root"]==0 and p["retain"] is True
            and p["source"]==NATIVE_ORIGINAL,"POSTCOMMIT_PREDECISION_BOUNDARY")
    for k in ("world","circuit","own","witnesses"):
        require(hs(p[k+"_sha"]) and h(p[k])==p[k+"_sha"],k.upper()+"_DIGEST")
    require(h([p["bands"],p["local"]])==p["geometry_sha"],"GEOMETRY_DIGEST")
    raw=blob(p["raw"],240);state=blob(p["state"],16)
    require(digest(raw)==p["raw_sha"] and digest(state)==p["state_sha"],"RAW_STATE_DIGEST")
    w=p["world"]
    require(fields(w,WORLD_FIELDS) and w["version"]==2 and w["dt"]==1/32
            and fields(w["definitions"],{"box"}) and seq(w["objects"],5)
            and all(fields(o,OBJECT_FIELDS) for o in w["objects"]),"EXPLICIT_WORLD_FIELDS")
    obj=w["objects"]
    require([o["id"] for o in obj]==["A","W","E","N","S"] and all(o["kind"]=="box" for o in obj),"WORLD_IDENTITIES")
    pv=[o["position"]+o["velocity"] for o in obj]
    require(raw==pv_bytes(pv) and pv==[HOME,[-20/64,0.,1.,0.,0.,0.],[20/64,0.,1.,0.,0.,0.],
                                     [0.,24/64,1.,0.,0.,0.],[0.,-24/64,1.,0.,0.,0.]],"CURRENT_WORLD_RAW_HOME")
    for i,o in enumerate(obj):
        if i in (0,3,4):
            require(o["dynamic"] is True and o["motion_start"]==({0:27,3:13,4:27}[i])/32
                    and eq(o["motion"],[{"time":0.0,"targets":{},"velocity":ZERO}]),"ACTUAL_CURRENT_TRACK")
        else:
            require(o["dynamic"] is False and o["motion_start"]==0 and o["motion"]==[],"ACTUAL_STATIC_TRACK")
    bands,local=geometry(p["raw"])
    require(eq(p["bands"],bands) and eq(p["local"],local),"CURRENT_GEOMETRY_CROSS")
    c=p["circuit"];own=p["own"]
    require(seq(c,15) and eq(c[:11],[28,p["world_sha"],0,0,0,0,2,0,False,None,False])
            and c[14]==28 and seq(c[11],4) and seq(c[12],2) and seq(c[13],2),"CURRENT_CIRCUIT_BOUNDARY")
    require(eq(own,[28,2,2,HOME,CLOSED_BANDS,[True,True],0,4,0,False])
            and eq(own,owner(c,p["raw"],bands,local,4,0)),"CURRENT_OWN_CROSS")
    require(seq(p["witnesses"],2),"TWO_AUTHENTIC_WITNESSES")
    require(state[4:]==bytes([0,0,0,0,2]+[0]*7),"CURRENT_PRIVATE_STATE_PHASE")
    expected_map=[];accepted=c[11]
    for wi,a in enumerate(p["witnesses"]):
        require(fields(a,{"press","open"}),"WITNESS_FIELDS")
        pre,op=a["press"],a["open"]
        require(fields(pre,{"tick","button","source","world_sha","circuit_sha","own","own_sha","choice"})
                and fields(op,{"tick","own","own_sha","raw","raw_sha","state","state_sha"}),"WITNESS_FIELDS")
        b=wi+1;t=1+14*wi
        require(pre["button"]==b and pre["tick"]==t and op["tick"]==t+3,"ACTUAL_SOURCE_TIMING")
        require(hs(pre["world_sha"]) and hs(pre["circuit_sha"]) and h(pre["own"])==pre["own_sha"]
                and eq(pre["own"],[t-1,1,3,HOME,CLOSED_BANDS,[True,True],0,None if wi==0 else 4,0,False])
                and seq(pre["choice"],3) and pre["choice"][:2]==[5,b],"PRIOR_PRESS_OWNER")
        src=h(["A",5,b,t-1,pre["world_sha"],pre["circuit_sha"],pre["own_sha"]])
        require(src==pre["source"],"PRIOR_PRESS_SOURCE")
        os=blob(op["state"],16); opraw=blob(op["raw"],240)
        require(digest(os)==op["state_sha"] and digest(opraw)==op["raw_sha"] and h(op["own"])==op["own_sha"],"OPEN_WITNESS_DIGEST")
        d=observed(op["own"]);gate=d+2
        rr=unpack(op["raw"])
        expect=deepcopy(pv);expect[gate][0]=24/64
        require(eq(rr,expect),"ACTUAL_OPEN_NATIVE_REST")
        ob,ol=geometry(op["raw"])
        require(eq(op["own"],[t+3,1,3,HOME,[[r[0] for r in row] for row in ob],[g[3] for g in ol],2,4,0,False]),"OPEN_OWN_GEOMETRY")
        require(os[2*wi:2*wi+2]==bytes((d,t+3)) and os[4:6]==bytes((b,d)),"OPEN_PRIVATE_WITNESS")
        require(eq(accepted[2*wi],[src,5,b,gate,t]) and seq(accepted[2*wi+1],5)
                and hs(accepted[2*wi+1][0]) and eq(accepted[2*wi+1][1:],[6,b,gate,t+10]),"ACCEPTED_PRESS_ANCHOR")
        require(eq(c[12][wi],[1,d,t+6,t+3,src]) and eq(c[13][wi],[1,b,gate,True,t+13]),"ACTUAL_SERVICE_CYCLE_ANCHOR")
        expected_map.extend((d,t+3))
    require(len({e[0] for e in accepted})==4 and {expected_map[0],expected_map[2]}=={1,2},"UNIQUE_ACTUAL_SOURCES")
    require(state[:4]==bytes(expected_map),"LEARNED_MAP_ANCHOR")
    return p

def negative_checks(data,want):
    original=validate_checkpoint(data,want);out=[]
    for name,reason in (("erase_old_E_map","LEARNED_MAP_ANCHOR"),("wrong_old_E_date","LEARNED_MAP_ANCHOR"),("replace_accepted_E_press","ACCEPTED_PRESS_ANCHOR")):
        d=deepcopy(original)
        if name=="replace_accepted_E_press":
            d["circuit"][11][2][0]="0"*64
            d["circuit_sha"]=h(d["circuit"])
        else:
            b=bytearray(blob(d["state"],16))
            if name=="erase_old_E_map": b[2:4]=bytes(2)
            else: b[3]+=1
            d["state"]=b64(b);d["state_sha"]=digest(bytes(b))
        changed=canon(d);sha=digest(changed);require(sha!=want,"NEGATIVE_NOT_DETACHED")
        try: validate_checkpoint(changed,sha)
        except ContractError as e:
            require(str(e)==reason,"NEGATIVE_WRONG_PREDICATE")
            out.append({"name":name,"sha256":sha,"reason":str(e),"rejected":True})
        else: raise ContractError("NEGATIVE_UNEXPECTEDLY_ADMITTED")
    require(canon(original)==data and validate_checkpoint(data,want)==original,"ORIGINAL_MUTATED")
    return out
