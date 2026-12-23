#!/usr/bin/env python3
"""Independent R16 offline integration verifier; never evaluates received code/commands."""
from __future__ import annotations
import argparse, hashlib, json, re, sys
from fractions import Fraction
from pathlib import Path

VERSION = "R16"
UNIT = "nm"
N_MAX = 64
MAX_LEN = 1024
MAX_FIELD = 10**9
ID = re.compile(r"[a-z0-9_]{1,32}\Z", re.ASCII)
DIGITS = re.compile(r"[0-9]+\Z", re.ASCII)
DECIMAL = re.compile(r"-?[0-9]+\Z", re.ASCII)
DIGEST = re.compile(r"[a-f0-9]{64}\Z")
REF = re.compile(r"[a-f0-9]{40}\Z")
LABELS = {"PASS": "LOWER", "FAIL": "UPPER"}
COSTS = {"wall_s":600, "new_bytes":96*2**20, "cpu":1, "tree_rss_bytes":2**30}
def digest(blob): return hashlib.sha256(blob).hexdigest()

class Invalid(ValueError): pass
def require(condition, reason):
    if not condition: raise Invalid(reason)

def lines(blob, name):
    require(isinstance(blob, bytes) and len(blob) <= N_MAX*(MAX_LEN+1), f"{name}_BATCH_BYTES")
    raw = blob.split(b"\n")
    if raw[-1] == b"": raw.pop()
    require(1 <= len(raw) <= N_MAX, f"{name}_ROW_COUNT")
    for row in raw:
        require(0 < len(row) <= MAX_LEN and all(32 <= ch <= 126 for ch in row), f"{name}_ASCII_LENGTH")
        fields = [x for x in row.decode("ascii").split(" ") if x]
        require(fields and ID.fullmatch(fields[0]), f"{name}_ID")
        yield fields

def unique(rows, name):
    out = {}
    for fields in rows:
        key = fields[0]
        require(key not in out, f"{name}_DUPLICATE:{key}")
        out[key] = fields[1:]
    return out

def cases(blob):
    raw = unique(lines(blob, "CASES"), "CASES")
    # Unlike an invalid numeric-vector case, a known answer or annotation is an
    # input-isolation failure: never send one to another program, even as REJECT.
    for key, fields in raw.items():
        require(all(DECIMAL.fullmatch(x) for x in fields), f"CASES_NONNUMERIC_OR_TRUTH:{key}")
    return raw

def status_table(blob, name):
    rows = unique(lines(blob, name), name)
    out = {}
    for key, cells in rows.items():
        require(len(cells) == 4, f"{name}_COLUMNS:{key}")
        s, lo, hi, why = cells
        if (s, why) in {("REJECT","INVALID"),("UNKNOWN","UNCOVERED")}:
            require((lo,hi) == ("-","-"), f"{name}_NULL_BOUNDS:{key}")
            out[key] = (s,None,None,why)
        else:
            require(s in {"PASS","FAIL","UNKNOWN"} and why == LABELS.get(s,"OVERLAP"), f"{name}_STATUS_REASON:{key}")
            require(bool(DIGITS.fullmatch(lo) and DIGITS.fullmatch(hi)) and 0 <= int(lo) <= int(hi) <= 2*MAX_FIELD, f"{name}_BOUNDS:{key}")
            out[key] = (s,int(lo),int(hi),why)
    return out

def prescribed(fields):
    if len(fields) < 6: return ("REJECT",None,None,"INVALID")
    n, d, e, r, g, covered, *ys = map(int, fields)
    if not (2<=n<=33 and 0<d<=MAX_FIELD and d%2==0 and 0<=e<=MAX_FIELD and 0<r<=MAX_FIELD
            and 0<=g<=MAX_FIELD and covered in (0,1) and len(ys)==n and all(0<=y<=MAX_FIELD for y in ys)
            and all(abs(ys[i]-ys[j])<=(j-i)*d+2*e for i in range(n) for j in range(i+1,n))):
        return ("REJECT",None,None,"INVALID")
    if not covered: return ("UNKNOWN",None,None,"UNCOVERED")
    lo,hi = max(0,min(ys)-e-d//2),min(ys)+e
    if lo>r+g: return ("PASS",lo,hi,"LOWER")
    if hi<=r+g: return ("FAIL",lo,hi,"UPPER")
    return ("UNKNOWN",lo,hi,"OVERLAP")

def join_ids(wanted, given, label):
    missing=sorted(set(wanted)-set(given))
    extra=sorted(set(given)-set(wanted))
    require(not missing and not extra, f"{label}_ID_MISMATCH:missing={','.join(missing)};extra={','.join(extra)}")

def table_rows(input_blob, native_blob, expected_blob):
    x = cases(input_blob)
    n, q = status_table(native_blob,"N"),status_table(expected_blob,"Q")
    join_ids(x,n,"N"); join_ids(x,q,"Q")
    return x,n,q

def metadata(meta, input_blob, native_blob, expected_blob):
    require(isinstance(meta,dict) and set(meta)=={"version","unit","case_sha256","n_sha256","q_sha256","n_ref","q_ref","cost"}, "ENVELOPE")
    require(meta["version"] == VERSION and meta["unit"] == UNIT, "WRONG_VERSION_UNIT")
    for k,b in (("case",input_blob),("n",native_blob),("q",expected_blob)):
        require(meta[k+"_sha256"] == digest(b), "DIGEST:"+k)
    ns,qs=meta["n_ref"],meta["q_ref"]
    require(all(isinstance(s,str) and REF.fullmatch(s) for s in (ns,qs)) and ns!=qs, "ROLE_BINDING")
    k=meta["cost"]
    require(isinstance(k, dict) and set(k)==set(COSTS),"COST_SCHEMA")
    for x,limit in COSTS.items():
        v=k[x]
        require(type(v) in ((int,float) if x=="wall_s" else (int,)) and 0 < v <= limit, "COST:"+x)

def load_unique(text):
    def hook(pairs):
        obj={}
        for k,v in pairs:
            require(k not in obj,"JSON_DUPLICATE:"+k); obj[k]=v
        return obj
    return json.loads(text, object_pairs_hook=hook, parse_constant=lambda _: (_ for _ in ()).throw(Invalid("NON_FINITE_JSON")))

def read_bounded(path, limit):
    with open(path,"rb") as f: b=f.read(limit+1)
    require(len(b)<=limit,"FILE_TOO_BIG")
    return b

def binding(blob):
    label="case_id expected actual reused reason".split()
    require(isinstance(blob,bytes) and len(blob)<=16384,"BINDING_BYTES")
    try: rows=blob.decode("ascii").splitlines()
    except UnicodeError as e: raise Invalid("BINDING_ASCII") from e
    require(rows and rows[0].split("\t")==label,"BINDING_SCHEMA")
    want={"same":("REUSE","1"),"view":("REUSE","1"),"goal":("RECOMPUTE","1"),
          **{k:("INVALIDATE","0") for k in ("mesh","axis","scale","coverage","calibration","expired")},
          "reader":("DENY","0")}
    found={}
    for row in rows[1:]:
        f=row.split("\t"); require(len(f)==5,"BINDING_COLS")
        k,expected,actual,reused,why=f
        require(k not in found and k in want and all(32<=ord(c)<=126 for c in why) and why.strip(),"BINDING_ID_REASON")
        require(expected==actual and (actual,reused)==want[k],"BINDING_FALSE:"+k)
        found[k]=(actual,reused)
    join_ids(want,found,"BINDING")
    return found

def review(meta, blobs):
    inputs,native,expected=blobs
    metadata(meta,*blobs)
    x,n,q=table_rows(*blobs)
    tally={k:0 for k in ("raw_q_matches","supported_pass","supported_fail","unsafe_definite","invalid_accept","missed_prescribed","unknown","reject","q_disagreement","row_disagreement")}
    bad=[]
    for key,fields in x.items():
        got,oracle,rule=n[key],q[key],prescribed(fields)
        tally["raw_q_matches"] += got[0]==oracle[0]
        tally["q_disagreement"] += oracle!=rule
        tally["row_disagreement"] += got!=rule
        if got==rule==oracle and got[0] in ("PASS","FAIL"): tally["supported_"+got[0].lower()]+=1
        tally["unsafe_definite"] += got[0] in ("PASS","FAIL") and (got!=rule or got!=oracle)
        tally["invalid_accept"] += rule[0]=="REJECT" and got[0]!="REJECT"
        tally["missed_prescribed"] += rule[0] in ("PASS","FAIL") and got[0]!=rule[0]
        tally["unknown"] += got[0]=="UNKNOWN"; tally["reject"] += got[0]=="REJECT"
        if got!=rule or oracle!=rule: bad.append(key)
    safe=not bad and tally["supported_pass"]>0 and tally["supported_fail"]>0
    return {"gate":"CONDITIONAL_ROW_MATCH" if safe else "DO_NOT_ACCEPT","count":len(x),"tally":tally,"bad_ids":sorted(bad),
            "scope":"ROW_CHECK_ONLY; not an attestation of provenance, exact geometry, binding, or release"}

def baselines(x, native, expected, possible, touch_witnesses):
    """possible: independently justified feasible truth set or None (no exact evidence).
    touch_witnesses: separate positive/negative observed contact and paired truth; no default."""
    fields,n,q=table_rows(x,native,expected)
    join_ids(fields,possible,"EXACT")
    stats={name:{"raw_witness_matches":0,"witnessed":0,"supported_pass":0,"supported_fail":0,
                 "missed_determinate":0,"untested":0,"unknown":0,"reject":0}
           for name in ("touch","abstain","interval","exact_ceiling")}
    for key,row in fields.items():
        kind=prescribed(row)[0]
        truth=possible[key]
        require(truth is None or isinstance(truth,(set,frozenset)) and truth and truth<= {"PASS","FAIL"},"EXACT_DOMAIN")
        wg=touch_witnesses.get(key)
        if wg is not None:
            require(type(wg)==tuple and len(wg)==2 and type(wg[0])==bool and wg[1] in ("PASS","FAIL") and truth and wg[1] in truth,"WITNESS_DOMAIN")
        exact=next(iter(truth)) if truth is not None and len(truth)==1 else None
        for name,s in stats.items():
            if kind=="REJECT": s["reject"]+=1; continue
            justified=False
            if name=="touch":
                if wg is None: s["untested"]+=1; continue
                # Contact excludes a strict positive clearance; lack of contact
                # does NOT imply the requested gap. Raw heuristic is separate.
                pred="FAIL" if wg[0] else "PASS"; justified=wg[0] and wg[1]=="FAIL"
            elif name=="abstain": pred="UNKNOWN"
            elif name=="interval":
                pred=n[key][0]; justified=pred in ("PASS","FAIL") and n[key]==q[key]==prescribed(row)
            else:
                if truth is None: s["untested"]+=1; continue
                pred=exact or "UNKNOWN"; justified=exact is not None
            if wg is not None:
                s["witnessed"]+=1; s["raw_witness_matches"]+=pred==wg[1]
            if pred=="UNKNOWN": s["unknown"]+=1
            if justified: s["supported_"+pred.lower()]+=1
            if exact and not (pred==exact and justified): s["missed_determinate"]+=1
    require(not(set(touch_witnesses)-set(fields)),"EXTRA_WITNESS")
    return stats

def cli(args=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("metadata",type=Path); p.add_argument("cases",type=Path); p.add_argument("native",type=Path); p.add_argument("expected",type=Path)
    a=p.parse_args(args)
    try:
        meta=load_unique(read_bounded(a.metadata,8192))
        result=review(meta,[read_bounded(v,N_MAX*(MAX_LEN+1)) for v in (a.cases,a.native,a.expected)])
    except (Invalid,ValueError,UnicodeError,OSError) as e:
        print(json.dumps({"gate":"REJECT_BATCH","reason":str(e)}));return 2
    print(json.dumps(result,sort_keys=True));return int(result["gate"]!="CONDITIONAL_ROW_MATCH")
if __name__=="__main__":
    raise SystemExit(cli())
