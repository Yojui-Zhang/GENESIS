"""Strict, data-only cut reader shared by the host and both workers. No world imports."""
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path

CAP = 16384
SCHEMA = "RD01-E11-cut-v1"
CODEC_SHA = "6e007df03bf9f8eecaf7361ea2f418d9b85b7ba6eccaadb58a960d324faf8208"
path = Path(__file__).resolve().parent/"world_source"/"W02-M"/"codec.py"
if sha256(path.read_bytes()).hexdigest() != CODEC_SHA:
    raise ValueError("codec_digest")
spec = spec_from_file_location("_e11_pure_m_cut_codec", path)
assert spec is not None and spec.loader is not None
wc = module_from_spec(spec)
spec.loader.exec_module(wc)  # pinned json/math only; NOT the world provider
canonical, need, keys, exact = wc.canonical, wc.need, wc.keys, wc.exact


def unique(pairs):
    out = {}
    for k,v in pairs:
        need(k not in out, "duplicate_key")
        out[k] = v
    return out


def nonfinite(s):
    raise ValueError("nonfinite")


def integer(v, lo, hi):
    return type(v) is int and lo <= v <= hi


def packet(f, i, t):
    keys(f, "id tick reserve alive pose velocity local_stock ray previous outcome amount", "private_packet")
    need(f["id"] == i and exact(f["tick"],t) and integer(f["reserve"],0,8)
         and f["alive"] is (f["reserve"] > 0) and f["ray"] is None, "private_identity")
    need(all(type(f[k]) is list and len(f[k])==3 and all(type(v)is int for v in f[k]) for k in ("pose","velocity")), "private_vector")
    pos,vel,stock = f["pose"],f["velocity"],f["local_stock"]
    need(type(stock)is list and len(stock)==2 and all(v is None or integer(v,0,2) for v in stock), "private_stock")
    need(type(f["previous"])is str and type(f["outcome"])is str and integer(f["amount"],0,3), "private_report")
    if i in ("A","B"):
        need(pos==([0,0,64] if i=="A" else [22,0,64]) and vel==[0,0,0], "private_parent_pose")
    else:
        need(pos[0] in (11,13) and pos[1:]==[0,84] and vel in ([0,0,0],[64,0,0]), "private_child_pose")
    if not f["alive"] or vel!=[0,0,0]:
        need(stock==[None,None], "private_unmeasured")
    else:
        k = int(i=="B" or (i=="C" and pos[0]==13))
        need(stock[1-k] is None and integer(stock[k],0,2), "private_measured")


def menu(s):
    if s["id"] in ("A","B"):
        return ["H","BIRTH"] if s["tick"]==0 else ["H"]
    m=["H"]
    if s["velocity"]==[0,0,0]:
        if s["pose"][0]==11 and s["reserve"]>=4 and 5-s["tick"]>=3:
            m.append("MOVE+")
        if s["reserve"]>1 and any(v is not None and v>0 for v in s["local_stock"]):
            m.append("COLLECT")
    return m


def private_part(saved, i, snap):
    keys(saved, "initial rows counts pending selected closed", "private_schema")
    start = 1 if i=="C" else 0
    stop = snap["last_ack"][i]
    need(saved["pending"] is saved["selected"] is None and saved["closed"] is (i=="B")
         and exact(saved["counts"],[stop-start]*3) and type(saved["rows"])is list
         and len(saved["rows"])==stop-start, "private_phase")
    f=saved["initial"]
    packet(f,i,start)
    need((f["previous"],f["outcome"],f["amount"])==("INIT","NONE",0) and f["alive"]
         and f["reserve"]=={"A":8,"B":5,"C":4}[i] and f["velocity"]==[0,0,0]
         and f["local_stock"]==([None,0] if i=="B" else [1,None]), "private_init")
    if i=="C": need(f["pose"][0]==11, "private_init")
    for n,row in enumerate(saved["rows"],start):
        keys(row, "tick command menu fresh", "private_row")
        s, f = f, row["fresh"]
        packet(f,i,n+1)
        cmd=row["command"]
        need(exact(row["tick"],n) and s["alive"] and exact(row["menu"],menu(s)) and
             type(cmd)is str and cmd in row["menu"] and f["previous"]==cmd, "private_chain")
        delta=0
        if cmd=="BIRTH":
            need(f["outcome"]=="CREATED" and f["amount"]==3 and f["pose"]==s["pose"], "private_birth")
            delta=-3
        elif cmd=="COLLECT":
            k, = [j for j,v in enumerate(s["local_stock"]) if v is not None and v>0]
            need(f["outcome"]=="COLLECT_GRANTED" and f["amount"]==1 and f["local_stock"][k]==s["local_stock"][k]-1
                 and f["pose"]==s["pose"] and f["velocity"]==[0,0,0], "private_grant")
            delta=1
        elif cmd=="MOVE+":
            need(f["outcome"]=="MOVED" and f["amount"]==0 and f["pose"]==[13,0,84]
                 and f["velocity"]==[64,0,0], "private_move")
        else:
            outcome="EXPIRED" if not f["alive"] else "HELD" if s["velocity"]==[0,0,0] else "BRAKED"
            need(cmd=="H" and f["outcome"]==outcome and f["amount"]==0 and f["pose"]==s["pose"]
                 and f["velocity"]==[0,0,0], "private_hold")
        need(f["reserve"] == s["reserve"]-1+delta, "private_balance")
    actual = snap["retired"]["B"] if i=="B" else snap["current"][i]
    need(exact(f,actual), "private_world_join")


def decode(raw, digest):
    need(type(raw)is bytes and 0<len(raw)<=CAP and type(digest)is str and sha256(raw).hexdigest()==digest, "digest_size")
    try:
        obj=json.loads(raw.decode("ascii"), object_pairs_hook=unique, parse_constant=nonfinite)
        wc.safe_tree(obj)
    except (UnicodeError, RecursionError) as ex:
        raise ValueError("decode") from ex
    need(canonical(obj)==raw,"noncanonical")
    keys(obj,"schema snapshot private","envelope_schema")
    need(obj["schema"]==SCHEMA,"schema")
    snapshot=wc.validate_snapshot(obj["snapshot"])
    own=obj["private"]
    keys(own,"A B C","private_roster")
    for i in ("A","B","C"):
        private_part(own[i],i,snapshot)
    return obj


def rejected_copies(raw, digest):
    """Actual transferred bytes only. No mutation of original, no physics/project import."""
    out = []
    for tag,reason in (("wrong_child_birth","registry"),("missing_B_tombstone","registry"),
                       ("wrong_pending_due","pending_release"),("body_own_mismatch","body_own_mismatch")):
        mutant=decode(raw,digest)
        snap=mutant["snapshot"]
        if tag=="wrong_child_birth": snap["ledger"]["registry"][2][1]=0
        elif tag=="missing_B_tombstone": del snap["ledger"]["registry"][1]
        elif tag=="wrong_pending_due": snap["ledger"]["pending"][0][2]=5
        else: snap["world"]["objects"][2]["position"][0]=11/64
        data=canonical(mutant)
        d=sha256(data).hexdigest()
        need(data!=raw and d!=digest and len(data)<=CAP,"mutation")
        try: decode(data,d)
        except ValueError as ex:
            need(str(ex)==reason,"wrong_rejection")
            out.append(dict(case=tag,rejection=reason,copy_sha256=d,bytes=len(data),before_projection=True))
        else: raise ValueError("accepted_mutant")
    need(len(out)==4 and canonical(decode(raw,digest))==raw,"original_changed")
    return out
