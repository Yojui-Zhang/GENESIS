"""E83 bounded canonical data contract: stdlib only, no project/native imports."""
from copy import deepcopy
from hashlib import sha256
import json
import math

CAP=16384
CHUNK=3072
SCHEMA="E83_CHECKPOINT_V1"
PHASE="POSTCOMMIT_PREDECISION"
FIELDS={"schema","tick","phase","pending","world","world_sha","raw","raw_sha","motor","motor_sha",
        "track","track_sha","ledger","ledger_sha","own","own_sha","geometry","geometry_sha","pick_ack","pick_ack_sha"}
WORLD_FIELDS={"version","definitions","objects","environment","lights","camera","dt"}
OBJECT_FIELDS={"id","kind","position","rotation","scale","velocity","angular_velocity","mass","dynamic",
               "restitution","friction","material","part_materials","motors","emotion","motion","motion_start",
               "motion_loop","drive_acceleration","agent","morph_weights"}


class ContractError(ValueError):
    """A typed data-admission rejection, not a native error."""


def require(ok,reason):
    if not ok:
        raise ContractError(reason)


def canon(value):
    return json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode("ascii")


def digest(raw):
    return sha256(raw).hexdigest()


def h(value):
    return digest(canon(value))


def world_hash(value):
    # Match the exact native timeline.digest encoding independently.
    return digest(json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode("utf-8"))


def hash_shape(v):
    return type(v) is str and len(v)==64 and all(ch in "0123456789abcdef" for ch in v)


def seq(v,n):
    return type(v) is list and len(v)==n


def fields(v,keys):
    return type(v) is dict and set(v)==set(keys)


def explicit_float(v):
    require(type(v) in (float,int),"EXPLICIT_NUMERIC_VALUE")
    try:
        f=float(v)
    except (ValueError,TypeError,OverflowError):
        raise ContractError("FINITE_NUMERIC_VALUE") from None
    require(math.isfinite(f),"FINITE_NUMERIC_VALUE")
    return f


def fhex(v):
    return explicit_float(v).hex()


def hex_float(v,infinite=False):
    require(type(v) is str,"FLOAT_HEX")
    try:
        f=float.fromhex(v)
    except (ValueError,OverflowError,TypeError):
        raise ContractError("FLOAT_HEX") from None
    require(f.hex()==v and (math.isfinite(f) or infinite and f==math.inf),"FLOAT_HEX")
    return f


def hx_list(v,n):
    require(seq(v,n),"EXPLICIT_FLOAT_HEX_VECTOR")
    return tuple(hex_float(x) for x in v)


def number_vec(v,n):
    require(seq(v,n),"EXPLICIT_NUMERIC_VECTOR")
    return [fhex(x) for x in v]


def unique_pairs(pairs):
    out={}
    for k,v in pairs:
        require(k not in out,"DUPLICATE_JSON_FIELD")
        out[k]=v
    return out


def bad_constant(_):
    raise ContractError("NONFINITE_JSON")


def decode(raw,expected_sha):
    require(type(raw) is bytes and 0<len(raw)<=CAP,"CHECKPOINT_BYTES_CAP")
    require(hash_shape(expected_sha) and digest(raw)==expected_sha,"CHECKPOINT_DIGEST")
    try:
        obj=json.loads(raw.decode("ascii"),object_pairs_hook=unique_pairs,parse_constant=bad_constant)
        require(canon(obj)==raw,"NONCANONICAL_CHECKPOINT")
    except ContractError:
        raise
    except (ValueError,TypeError,UnicodeError,OverflowError,RecursionError):
        raise ContractError("INVALID_CANONICAL_JSON") from None
    return obj


def validate_checkpoint(data,expected_sha):
    p=decode(data,expected_sha)
    require(fields(p,FIELDS),"EXACT_CHECKPOINT_FIELDS")
    require(p["schema"]==SCHEMA and type(p["tick"]) is int and p["tick"]==4
            and p["phase"]==PHASE and p["pending"] is None,"POSTCOMMIT_PREDECISION_BOUNDARY")
    w=p["world"]
    require(fields(w,WORLD_FIELDS),"EXPLICIT_WORLD_FIELDS")
    require(type(w["version"]) is int and w["version"]==2 and explicit_float(w["dt"])==1/32,
            "WORLD_VERSION_DT")
    require(fields(w["definitions"],{"body","station"}),"EXPLICIT_WORLD_DEFINITIONS")
    require(seq(w["objects"],3) and all(fields(o,OBJECT_FIELDS) for o in w["objects"]),
            "EXPLICIT_OBJECT_FIELDS")
    b,pick,dest=w["objects"]
    require([o["id"] for o in w["objects"]]==["B","P","D"] and [o["kind"] for o in w["objects"]]==["body","station","station"],
            "WORLD_OBJECT_IDENTITIES")
    require(fields(b["motors"],{"hinge"}) and fields(b["motors"]["hinge"],{"angle","speed","target"}),
            "EXPLICIT_MOTOR_FIELDS")
    require(pick["motors"]==dest["motors"]=={},"EXPLICIT_STATION_MOTORS")
    wm=b["motors"]["hinge"]
    mw=[fhex(wm[k]) for k in ("angle","speed","target")]
    require(hash_shape(p["world_sha"]) and world_hash(w)==p["world_sha"],"WORLD_DIGEST")
    for v in ("raw","motor","track","ledger","own","geometry","pick_ack"):
        require(hash_shape(p[v+"_sha"]) and h(p[v])==p[v+"_sha"],v.upper()+"_DIGEST")
    require(seq(p["raw"],3),"RAW_OBJECT_COUNT")
    reconstructed=[]
    for o,source in zip(w["objects"],p["raw"],strict=True):
        reconstructed.append(number_vec(o["position"],3)+number_vec(o["velocity"],3))
        hx_list(source,6)
    require(reconstructed==p["raw"],"WORLD_RAW_CROSS")
    require(hx_list(p["raw"][0],6)==(0.,0.,1.,0.,0.,0.)
            and all(hx_list(v,6)[3:]==(0.,0.,0.) for v in p["raw"]),"ROOT_STATION_REST")
    require(seq(p["motor"],3),"CURRENT_MOTOR_FIELDS")
    hx_list(p["motor"],3)
    own=p["own"]
    require(seq(own,13),"EXPLICIT_OWN_FIELDS")
    # A rehashed speed=0 world must fail this cross-state consistency check,
    # not a stale digest or late Pydantic default/assertion.
    require(mw==p["motor"]==own[2],"MOTOR_RAW_OWN_CROSS")
    require(hx_list(p["motor"],3)==(-.5,-32.,0.),"ACTUAL_MOVING_DESTINATION_MOTOR")
    require(seq(b["motion"],1) and fields(b["motion"][0],{"time","targets","velocity"}),
            "EXPLICIT_TRACK_FIELDS")
    k=b["motion"][0]
    require(fields(k["targets"],{"hinge"}) and pick["motion"]==dest["motion"]==[],
            "EXPLICIT_EFFECTIVE_TARGET_TRACK")
    tr=[fhex(b["motion_start"]),fhex(k["time"]),number_vec(k["velocity"],3),fhex(k["targets"]["hinge"])]
    require(seq(p["track"],4) and p["track"]==tr and own[3]==tr[3],"WORLD_TRACK_OWN_CROSS")
    require(hex_float(tr[0])==3/32 and hex_float(tr[1])==0.
            and hx_list(tr[2],3)==(0.,0.,0.) and hex_float(tr[3])==-.5,"ACTUAL_REVERSE_TRACK")
    l=p["ledger"];ack=p["pick_ack"]
    require(seq(l,6) and type(l[0]) is int and l[0]==4 and l[1]==p["world_sha"],"LEDGER_WORLD_CROSS")
    require(all(type(x) is int for x in l[2:5]) and l[2:5]==[0,1,0] and sum(l[2:5])==1,"HELD_Q1_CUT")
    require(seq(ack,3) and type(ack[0]) is int and ack[:2]==[3,"PICKED"] and hash_shape(ack[2]),
            "PRIOR_PICK_ACK")
    # Holder alone is insufficient. Exactly the actual accepted PICK source
    # must remain in the ledger. No synthetic prior source reconstruction.
    require(l[5]==[[ack[2],"PICK",3]],"PICK_LEDGER_ANCHOR")
    require(type(own[0]) is int and own[0]==4 and own[1]==p["raw"][0]
            and type(own[9]) is int and own[9]==l[3] and own[10] is False
            and own[11:]==["TARGET","NONE"],"OWN_WORLD_LEDGER_RECEIPT_CROSS")
    g=p["geometry"]
    require(seq(g,9) and seq(g[0],3) and seq(g[1],2) and seq(g[2],2)
            and seq(g[3],2) and seq(g[4],3) and seq(g[6],1) and seq(g[7],2),"EXPLICIT_GEOMETRY_FIELDS")
    for part,name in zip(g[0],("core","shaft","tip"),strict=True):
        require(seq(part,5) and part[0]==name,"GEOMETRY_PART_IDENTITY")
        hx_list(part[1],3);hx_list(part[2],9);hx_list(part[3],3);hx_list(part[4],3)
    for i,(station,name) in enumerate(zip(g[1],("P","D"),strict=True)):
        require(seq(station,4) and station[0]==name and station[1]==p["raw"][i+1][:3],"GEOMETRY_STATION_CROSS")
        hx_list(station[1],3);hx_list(station[2],3);hx_list(station[3],3)
    rig_max=max(hex_float(part[4][0]) for part in g[0])
    gaps=tuple(hex_float(s[2][0])-rig_max for s in g[1])
    require(hx_list(g[2],2)==gaps and min(gaps)>0.5/64,"ACTUAL_GEOMETRY_GAP_CROSS")
    require(g[3]==[g[0][2][1],g[0][2][2]],"TIP_PART_CROSS")
    hx_list(g[3][0],3);hx_list(g[3][1],9);hx_list(g[4],3)
    # Renderer used actual tip local +x. Its binary64 matrix multiplication
    # can canonicalize signed zeros; check numeric equality here, full
    # stored geometry bit-exactly cross-checked by fresh evaluator later.
    require(hx_list(g[4],3)==tuple(hex_float(g[3][1][i]) for i in (0,3,6)),
            "TIP_FORWARD_CROSS")
    ds=[]
    for station,name in zip(g[7],("P","D"),strict=True):
        require(seq(station,2) and station[0]==name,"RAY_STATION_IDENTITY")
        distance=hex_float(station[1],infinite=True)
        require(distance>0.,"RAY_DISTANCE")
        ds.append(distance)
    d=hex_float(g[5])
    require(g[6]==["D"] and g[8]=="DESTINATION" and ds[1]==d<ds[0] and 0.<d<=6.5/64,
            "TRUE_DESTINATION_LOCAL_SOURCE")
    require(own[4:8]==[g[3],g[4],g[5],g[8]] and type(own[8]) is int and own[8]==1-l[4],
            "OWN_GEOMETRY_LOCAL_CROSS")
    return p


def negative_checks(data,expected_sha):
    original=validate_checkpoint(data,expected_sha)
    cases=(("missing_explicit_motor_speed","EXPLICIT_MOTOR_FIELDS"),
           ("zero_world_speed_inconsistent_own","MOTOR_RAW_OWN_CROSS"),
           ("held_without_accepted_pick","PICK_LEDGER_ANCHOR"))
    results=[]
    for name,reason in cases:
        detached=deepcopy(original)
        if name=="missing_explicit_motor_speed":
            del detached["world"]["objects"][0]["motors"]["hinge"]["speed"]
        elif name=="zero_world_speed_inconsistent_own":
            detached["world"]["objects"][0]["motors"]["hinge"]["speed"]=0.0
        else:
            detached["ledger"][5]=[]
        if name!="held_without_accepted_pick":
            # Rehash affected world AND joined ledger world reference, so
            # rejection must reach the intended semantic motor predicate.
            detached["world_sha"]=world_hash(detached["world"])
            detached["ledger"][1]=detached["world_sha"]
        detached["ledger_sha"]=h(detached["ledger"])
        modified=canon(detached)
        changed_sha=digest(modified)
        require(changed_sha!=expected_sha,"NEGATIVE_NOT_DETACHED")
        try:
            validate_checkpoint(modified,changed_sha)
        except ContractError as error:
            require(str(error)==reason,"NEGATIVE_WRONG_PREDICATE")
            results.append(dict(name=name,sha256=changed_sha,reason=str(error),rejected=True))
        else:
            raise ContractError("NEGATIVE_UNEXPECTEDLY_ADMITTED")
    require(canon(original)==data and digest(data)==expected_sha,"ORIGINAL_CHECKPOINT_MUTATED")
    require(validate_checkpoint(data,expected_sha)==original,"ORIGINAL_REVALIDATION_FAILED")
    return results
