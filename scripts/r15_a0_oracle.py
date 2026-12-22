#!/usr/bin/env python3
"""Q's independent offline analytic/ABI oracle for R15 A0's fixed public fixture."""
import argparse
import copy
import hashlib
import json
import math
import os
import re
import resource
import sqlite3
import struct
import sys
import time
from fractions import Fraction as F
from pathlib import Path

FIXTURE = "8376a7f2498e824c837c22f23c419a43e5a1b04db8befc2756ad86ba5cf270a9"
LEDGER = "53fabcdd67c72750d7eec63d5da6ddcbf974396184e278fef99a71b335bde7da"
PROTOCOL = "d6a4ca56f3e7e42eb97d1f35a504509b8ba095ec"
ABI = "5a37b0c46833c18c9392b7c1dc294dcab5eeb3f3"
DESIGN = "c6c61328f6e7f4a17e526aea9bb5bb08370187af"
EPS = 1e-12
HKEY = ("world_sha256", "event_sha256", "private_sha256")
COLUMNS = ("revision","parent_revision","tick","request_id","payload","state","force_mN","effort2_mNs",
           "policy_in_hex","policy_out_hex",*HKEY)
TRACE = {"schema","case_id","step_index","op","status","reason","before","after","effect","receipt",
         "policy","read","presentation","returned_revision"}
HEX = re.compile(r"[0-9a-f]{64}\Z")
SLUG = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,79}\Z")
class Rejected(ValueError):
    pass

def need(cond, tag):
    if not cond:
        raise Rejected(tag)

def sha(data):
    return hashlib.sha256(data).hexdigest()

def dump(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",",":"), allow_nan=False)

def read_json(data):
    def uniq(items):
        out={}
        for k,v in items:
            need(k not in out,"duplicate_json_key:"+k)
            out[k]=v
        return out
    def nonfinite(_):
        raise Rejected("nonfinite_json")
    def bounded(t):
        v=float(t);need(math.isfinite(v),"nonfinite_float");return v
    return json.loads(data, object_pairs_hook=uniq, parse_constant=nonfinite, parse_float=bounded)

def blob(p, limit):
    need(not p.is_symlink() and p.is_file() and p.stat().st_size <= limit,"missing_link_or_large:"+p.name)
    b=p.read_bytes()
    need(len(b)<=limit,"large_read")
    return b

def digestfile(p):
    need(p.is_file() and not p.is_symlink(),"not_regular:"+p.name)
    h=hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda:f.read(1<<17),b""):
            h.update(b)
    return h.hexdigest()

def pinned(p, h, limit=1<<20):
    b=blob(p,limit)
    need(sha(b)==h,"pin:"+p.name)
    return read_json(b)

def exact_int(v):
    return type(v) is int

def exact(a,b):
    return type(a) is type(b) and a==b

def finite(v):
    return type(v) in (int,float) and math.isfinite(v)

def binding(c):
    return {k:c[k] for k in ("actor_id","asset_id","body_id","sensor_id")}

def ids(data):
    return [c["case_id"] for c in data["cases"]]

def inputs(cases_path, ledger_path):
    c=pinned(cases_path,FIXTURE); l=pinned(ledger_path,LEDGER)
    need(c["schema"]=="R15_A0_CASES_V1" and l["schema"]=="R15_A0_Q_ROW_LEDGER_V1","scope")
    names=ids(c)
    need(len(names)==len(set(names))==20 and set(names)==set(l["cases"]),"case_set")
    need(sum(len(a["ops"]) for a in c["cases"])==223,"op_count")
    for case in c["cases"]:
        name=case["case_id"]; rows=l["cases"][name]
        need(SLUG.fullmatch(name) and len(rows)==1+len(case["ops"]),"ledger_length:"+name)
        need([r[0] for r in rows]==["init"]+[a["op"] for a in case["ops"]],"ledger_ops:"+name)
    return c,l

def v0(x):
    return F(str(x))

def state(ini, hist):
    # Different algorithm from a stepper: analytic sums over force times, using rationals.
    m=v0(ini["mass_kg"]); x0=v0(ini["x_m"]); u0=v0(ini["v_m_s"]); n=len(hist); dt=F(1,2)
    fn=[F(mn,1000) for mn in hist]
    u=u0+dt*sum(fn,F(0))/m
    x=x0+n*dt*u0+dt*dt*sum((a*(n-j-F(1,2)) for j,a in enumerate(fn)),F(0))/m
    return {"revision":n+1,"tick":n,"x_m":float(x),"v_m_s":float(u),"mass_kg":float(m),
            "effort_N_s":float(sum(map(abs,fn),F(0))*dt),"kinetic_J":float(m*u*u/2)}

def sensed(ini, history, at, now):
    acq=at; avail=at+1
    if now<avail: status,n="PENDING",-2
    else:
        # The fixture states are dyadic; decimal beacon offsets are interpreted exactly.
        pos=v0(state(ini,history[:at])["x_m"]); distance=abs(v0(ini["beacon_x_m"])-pos)
        if at in ini["occluded_ticks"] or distance>3: status,n="UNKNOWN",-1
        else: status,n="OK",int((1000*distance+F(1,2))//1)
    return {"source_revision":acq+1,"acquired_tick":acq,"available_tick":avail,"status":status,
            "range_mm":n if n>=0 else None,"wire_hex":struct.pack(">4i",acq,avail,n,0).hex()}

def intent(receipt):
    n=receipt["range_mm"]
    return 0 if n is None else (-2000 if n<1350 else 2000)

def eventspec(rev, p, hist, ini, proc, inp, out):
    return {"revision":rev,"parent_revision":rev-1,"tick":rev-1,"request_id":p,"payload":proc,
            "state":state(ini,hist),"force_mN":hist[-1] if hist else 0,"effort2_mNs":sum(map(abs,hist)),
            "policy_in_hex":inp,"policy_out_hex":out}

def expected_case(c, ledger):
    name,ini=c["case_id"],c["initial"]; hist=[]; seen={}; rows=[]; ev={}
    for ind,(opname,status,reason) in enumerate(ledger):
        j=ind-1; op={} if j<0 else c["ops"][j]; old=state(ini,hist)
        r={"schema":"R15_A0_TRACE_V1","case_id":name,"step_index":j,"op":opname,"status":status,
           "reason":reason,"before":None if j<0 else old,"after":old,"effect":None,"receipt":None,
           "policy":None,"read":None,"presentation":None,"returned_revision":None}
        now=len(hist)
        if j<0:
            r["returned_revision"]=1
            ev[1]=eventspec(1,"_GenesisRoot",hist,ini,{"initial":ini,"op":"init"},"","")
        elif status=="REJECT": pass
        elif status=="REPLAY":
            r["returned_revision"]=seen[op["request_id"]]
        elif opname=="step":
            mode=op["mode"]; inp=out=""
            if mode=="policy":
                rec=sensed(ini,hist,now-1,now); r["receipt"]=rec; f=intent(rec)
                inp=rec["wire_hex"]; out=struct.pack(">i",f).hex()
                r["policy"]={"input_hex":inp,"output_hex":out,"exit_code":0}
            elif mode=="control": f=op["force_mN"]
            else:
                need(mode=="coast","mode"); f=0
            hist.append(f); cur=state(ini,hist); rev=cur["revision"]; rid=op["request_id"]
            r["after"]=cur; r["returned_revision"]=rev; seen[rid]=rev
            r["effect"]={"request_id":rid,"parent_revision":old["revision"],"mode":mode,"force_N":f/1000,
                         "dt_s":.5,"impulse_N_s":f/2000,"work_J":(f/1000)*(cur["x_m"]-old["x_m"])}
            ev[rev]=eventspec(rev,rid,hist,ini,op,inp,out)
        elif opname=="sense":
            r["receipt"]=sensed(ini,hist,op["at"],now)
        elif opname=="read":
            at=op["at"]; read=state(ini,hist[:at]); r["read"]=read
            dx=read["x_m"]-ini["beacon_x_m"]
            r["presentation"]={"view":op["view"],"revision":at+1,"projected_x_m":dx if op["view"]=="front" else -dx}
        elif opname not in ("replay","reopen"): raise Rejected("op")
        rows.append(r)
    return rows,ev

def file_set(root, names):
    need(root.is_dir() and not root.is_symlink() and (root/"db").is_dir()
         and not (root/"db").is_symlink(),"actual_root")
    got={p.name for p in (root/"db").iterdir()}
    need(got=={n+".sqlite" for n in names},"wrong_db_set_or_unsealed_wal")
    paths=sorted(["trace.jsonl","run.json"]+["db/"+n+".sqlite" for n in names])
    hashes={rel:digestfile(root/rel) for rel in paths}
    manifest="".join(v+"  "+rel+"\n" for rel,v in hashes.items()).encode()
    return sha(manifest),hashes

def raw_text(v):
    need(type(v) is bytes,"DB_non_BLOB")
    return v.decode("utf-8")

def validate_tree(got,want,key="",strict=False):
    if isinstance(want,dict):
        need(type(got) is dict and (set(got)==set(want) if strict else set(want)<=set(got)),"keys:"+key)
        for k,v in want.items():
            validate_tree(got[k],v,key+"."+k,strict)
    elif isinstance(want,list):
        need(isinstance(got,list) and len(got)==len(want),"list:"+key)
        for i,(a,b) in enumerate(zip(got,want)):validate_tree(a,b,key+"/"+str(i),strict)
    elif type(want) is float:
        need(finite(got),"not_finite:"+key)
        last=key.rsplit(".",1)[-1]
        diff=abs(got-want)
        need(diff<=(0. if last in ("dt_s","mass_kg","force_N") else EPS),"quantity:"+key)
    else:
        need(exact(got,want),"exact:"+key)

def db_rows(path,ini,expected):
    # SQLite only permits a read-only immutable handle; also no hot journals in the archive.
    con=sqlite3.connect(path.resolve().as_uri()+"?mode=ro&immutable=1",uri=True)
    try:
        con.execute("pragma query_only=1"); con.execute("pragma trusted_schema=OFF")
        tables=con.execute("select name,type from sqlite_master where name in ('meta','events')").fetchall()
        need(set(tables)=={("events","table"),("meta","table")},"DB_tables")
        dbini=con.execute("select v from meta where k='initial'").fetchall()
        need(len(dbini)==1,"DB_init_count")
        initval=read_json(raw_text(dbini[0][0]))
        # Initial input values may be rendered by native JSON as 0 or 0.0.
        need(dump(ini)==dump(initval) or numeric_json_equal(initval,ini),"DB_initial")
        records=con.execute("select "+",".join(COLUMNS)+" from events order by revision").fetchall()
        need(len(records)==len(expected),"DB_event_count")
        out={}
        for record in records:
            z=dict(zip(COLUMNS,record)); rev=z["revision"]
            need(exact_int(rev) and rev in expected and rev not in out,"DB_revision")
            e=expected[rev]
            for k in ["revision","parent_revision","tick","force_mN","effort2_mNs"]:
                need(exact(z[k],e[k]),"DB_"+k+":"+str(rev))
            for k in ["request_id","policy_in_hex","policy_out_hex"]:
                need(raw_text(z[k])==e[k],"DB_"+k+":"+str(rev))
            need(numeric_json_equal(read_json(raw_text(z["payload"])),e["payload"]),"DB_payload:"+str(rev))
            need(type(z["state"]) is bytes and len(z["state"])==24,"DB_state_bytes")
            sx,sv,sm=struct.unpack(">3d",z["state"])
            validate_tree({"x_m":sx,"v_m_s":sv,"mass_kg":sm},
                          {k:e["state"][k] for k in ("x_m","v_m_s","mass_kg")},"DB")
            hs={k:raw_text(z[k]) for k in HKEY}
            need(all(HEX.fullmatch(v) for v in hs.values()),"DB_digests")
            if rev>1:
                prev=out[rev-1]
                need(hs["event_sha256"]!=prev["event_sha256"],"DB_event_no_advance")
                need((hs["private_sha256"]!=prev["private_sha256"])==bool(e["policy_in_hex"]),"DB_private_advance")
            out[rev]=hs
        return out
    finally:
        con.close()

def numeric_json_equal(g,w):
    if type(w) is dict:
        return type(g) is dict and set(g)==set(w) and all(numeric_json_equal(g[k],v) for k,v in w.items())
    if type(w) is list:
        return type(g) is list and len(g)==len(w) and all(numeric_json_equal(x,y) for x,y in zip(g,w))
    if type(w) in (int,float):
        return finite(g) and g==w
    return exact(g,w)

def compare_one(a,e,db):
    need(isinstance(a,dict) and set(a)==TRACE,"trace_keys")
    # Rejected, replayed and read-only rows must expose no undeclared private receipt/policy data.
    for k in ("schema","case_id","step_index","op","status","reason","returned_revision","receipt","policy","presentation"):
        validate_tree(a[k],e[k],k,True)
    for k in ("before","after","read"):
        w=e[k]; g=a[k]
        if w is None:need(g is None,k)
        else:
            z={**w,**db[w["revision"]]}
            validate_tree(g,z,k,True)
    if e["effect"] is None:
        need(a["effect"] is None,"ghost_effect")
    else:
        z={**e["effect"],"event_id":db[e["after"]["revision"]]["event_sha256"]}
        validate_tree(a["effect"],z,"effect",True)
        old,new,f=a["before"],a["after"],a["effect"]
        im=old["mass_kg"]*(new["v_m_s"]-old["v_m_s"])
        work=f["force_N"]*(new["x_m"]-old["x_m"])
        dk=new["kinetic_J"]-old["kinetic_J"]
        need(abs(im-f["impulse_N_s"])<=EPS,"momentum_balance")
        need(abs(dk-work)<=EPS and abs(dk-f["work_J"])<=EPS,"energy_balance")
    return True

def series(rows,field):
    return [r["policy"][field] for r in rows if r.get("policy") is not None]
def heads(rows):
    return [tuple(r["after"][k] for k in HKEY) for r in rows if r["step_index"]==-1 or r["effect"] is not None]

def cross_checks(R):
    checks={}
    def test(label,fn):
        try:need(bool(fn()),label);checks[label]="PASS"
        except (KeyError,IndexError,TypeError,ValueError):checks[label]="FAIL"
    wires=lambda n:[(a,b) for a,b in zip(series(R[n],"input_hex"),series(R[n],"output_hex"))]
    test("same_prefix_and_different_second_action",lambda:len(wires("MassLow"))==3 and len(wires("MassHigh"))==3
         and wires("MassLow")[0]==wires("MassHigh")[0] and wires("MassLow")[1][0]!=wires("MassHigh")[1][0]
         and wires("MassLow")[1][1]!=wires("MassHigh")[1][1]
         and R["MassLow"][-1]["after"]["tick"]==R["MassHigh"][-1]["after"]["tick"]==6)
    test("different_absolute_same_private",lambda:wires("Translation")==wires("MassLow")
         and len(wires("Translation"))==3 and R["Translation"][0]["after"]["x_m"]-R["MassLow"][0]["after"]["x_m"]==4)
    test("different_hidden_unknown_same_private",lambda:wires("HiddenTwin")==wires("OutOfRange") and len(wires("HiddenTwin"))==3)
    test("mask_not_early",lambda:wires("MassLow")[0]==wires("OccludeSecond")[0]
         and wires("MassLow")[1][0]!=wires("OccludeSecond")[1][0])
    test("irrelevant_read_schedule",lambda:all(heads(R[n])==heads(R["MassLow"]) and wires(n)==wires("MassLow")
         for n in ("NoObserver","TwoObservers","ReorderedViews","Delayed")))
    def pairs():
        d={}
        for n in ("TwoObservers","ReorderedViews"):
            d[n]={}
            for r in R[n]:
                p=r["presentation"]
                if p is not None:
                    d[n][p["revision"],p["view"]]=p["projected_x_m"]
        return (d["TwoObservers"]==d["ReorderedViews"] and
                all((rev,"front") in d["TwoObservers"] and (rev,"rear") in d["TwoObservers"] and
                abs(d["TwoObservers"][rev,"front"]+d["TwoObservers"][rev,"rear"])<=EPS
                for rev in range(1,8)) and abs(d["TwoObservers"][1,"front"])>EPS)
    test("both_real_projections",pairs)
    test("signed_and_later_force",lambda:
         abs(R["PosForce"][-1]["after"]["v_m_s"]+R["NegForce"][-1]["after"]["v_m_s"])<=EPS
         and abs(R["PosForce"][-1]["after"]["x_m"]+R["NegForce"][-1]["after"]["x_m"])<=EPS
         and R["PosForce"][-1]["after"]["v_m_s"]==R["LateForce"][-1]["after"]["v_m_s"]
         and R["PosForce"][-1]["after"]["x_m"]!=R["LateForce"][-1]["after"]["x_m"])
    return checks

def shorterr(err):
    return type(err).__name__+":"+str(err)[:180]

def write_new(p,data):
    with p.open("xb") as handle: handle.write(data)

def trace_index(rows,expected_keys):
    pairs={};dup=set();order=[]
    for x in rows:
        need(isinstance(x,dict) and type(x.get("case_id")) is str and exact_int(x.get("step_index")),"trace_key_type")
        k=(x["case_id"],x["step_index"]);order.append(k)
        if k in pairs:dup.add(k)
        else:pairs[k]=x
    return pairs,dup,order==expected_keys

def score(cases,ledger,root,raw_pin,out):
    names=ids(cases); expected={}; expected_events={}; actual_by={}; results={}; errors=[]; db_info={}
    for c in cases["cases"]:
        name=c["case_id"]; er,ee=expected_case(c,ledger["cases"][name]);expected[name]=er;expected_events[name]=ee
        for e in er:
            results[(name,e["step_index"]) ]={"case_id":name,"step_index":e["step_index"],"op":e["op"],
                      "expected_status":e["status"],"result":"NOT_RUN","reason":"not_examined"}
    exp=b"".join((dump(x)+"\n").encode() for n in names for x in expected[n])
    write_new(out/"expected.jsonl",exp)
    digest=None; files={}; rawrows=[]; pairs={}; bad_keys=set()
    try:
        digest,files=file_set(root,names);need(HEX.fullmatch(raw_pin) and digest==raw_pin,"original_outer_pin")
        rmeta=read_json(blob(root/"run.json",1<<20))
        want_counts={"schema":"R15_A0_RUN_V1","status":"COMPLETE","n_cases":len(names),
            "n_ops":sum(len(r)-1 for r in expected.values()),
            "rejected_ops":sum(e["status"]=="REJECT" for v in expected.values() for e in v),
            "policy_calls":sum(e["policy"] is not None for v in expected.values() for e in v),
            "trace_sha256":files["trace.jsonl"]}
        validate_tree(rmeta,want_counts,"run")
        stream=blob(root/"trace.jsonl",32<<20)
        rawrows=[read_json(line) for line in stream.decode("utf-8").splitlines()]
        pairs,bad_keys,ordered=trace_index(rawrows,list(results))
        if not ordered:errors.append("trace_order_count_or_duplicate")
        for k in set(pairs)-set(results):
            errors.append("unexpected_trace_key:"+str(k))
        for c in cases["cases"]:
            n=c["case_id"]
            try:
                d=db_rows(root/"db"/(n+".sqlite"),c["initial"],expected_events[n]); db_info[n]=d
            except (sqlite3.Error,ValueError,TypeError,IndexError,struct.error,OSError,KeyError) as err:
                errors.append("database:"+n+":"+shorterr(err));continue
            actual_by[n]=[]
            for e in expected[n]:
                k=(n,e["step_index"]);rr=results[k]
                if k not in pairs:rr["reason"]="no_actual_row";continue
                a=pairs[k];actual_by[n].append(a)
                try:
                    need(k not in bad_keys,"duplicate_row");compare_one(a,e,d)
                    rr["result"]="PASS";rr["reason"]=None
                except (ValueError,TypeError,IndexError,KeyError,struct.error) as err:
                    rr["result"]="FAIL";rr["reason"]=shorterr(err)
                if type(a.get("status")) is str:rr["actual_status"]=a["status"]
                if isinstance(e["receipt"],dict):
                    rr["expected_sensor_status"]=e["receipt"]["status"]
                if rr["result"]=="PASS" and e["effect"] is not None:
                    hh=a["after"];prev=a["before"];fx=a["effect"]
                    rr["abs_residual"]={"x_m":abs(hh["x_m"]-e["after"]["x_m"]),
                       "v_m_s":abs(hh["v_m_s"]-e["after"]["v_m_s"]),
                       "impulse_N_s":abs(hh["mass_kg"]*(hh["v_m_s"]-prev["v_m_s"])-fx["impulse_N_s"]),
                       "effort_N_s":abs(hh["effort_N_s"]-e["after"]["effort_N_s"]),
                       "work_J":abs(fx["work_J"]-e["effect"]["work_J"]),
                       "work_vs_dK_J":abs(fx["work_J"]-(hh["kinetic_J"]-prev["kinetic_J"]))}
        after,_=file_set(root,names)
        need(after==digest,"changed_original_inputs")
    except (OSError,UnicodeError,ValueError,TypeError,IndexError,KeyError,sqlite3.Error,struct.error) as exc:
        errors.append(shorterr(exc))
    cross=cross_checks(actual_by)
    counts={k:sum(r["result"]==k for r in results.values()) for k in ("PASS","FAIL","UNKNOWN","NOT_RUN")}
    maxes={}
    for row in results.values():
        for k,v in row.get("abs_residual",{}).items():maxes[k]=max(v,maxes.get(k,0))
    pass_all=not errors and counts["PASS"]==243 and len(db_info)==20 and all(v=="PASS" for v in cross.values())
    report={"schema":"R15_A0_Q_COMPARISON_V1","scope":"public-A0-engineering-only","status":"PASS_PUBLIC_A0_ONLY" if pass_all else "HOLD",
      "authority":"NONE","A1":"NOT_AUTHORIZED","science_or_learning_claim":False,"case_count":len(names),"expected_rows":len(results),
      "outer_pin":raw_pin,"computed_pin":digest,"source_counts":{"trace_rows":len(rawrows),"original_databases_verified":len(db_info)},
      "rows_by_result":counts,"expected_controls":{"init":20,"operations":223,"expected_rejections":20,"expected_replay":1,
      "accepted_policy_calls":43},"max_abs_residual":maxes,"cross_checks":cross,"errors":errors,
      "rows":list(results.values()),"expected_rows_sha256":sha(exp)}
    buf=(dump(report)+"\n").encode();write_new(out/"comparison.json",buf)
    return 0 if pass_all else 2,files

def fake_actual(e,db):
    a=copy.deepcopy(e)
    for k in ("before","after","read"):
        if a[k] is not None:a[k].update(db[a[k]["revision"]])
    if a["effect"] is not None:
        a["effect"]["event_id"]=db[a["after"]["revision"]]["event_sha256"]
    return a

def selfcontrols(cases,ledger,out):
    # Local fictive records; no native binary, actual archive or real policy process.
    checks={}
    def result(name,fn,reject=False):
        try:
            succeeded=bool(fn())
            checks[name]="PASS" if succeeded and not reject else "FAIL"
        except (ValueError,TypeError,KeyError,IndexError,sqlite3.Error,struct.error):
            checks[name]="PASS" if reject else "FAIL"
    exp={}; states={}
    for c in cases["cases"]:
        n=c["case_id"];ee,ev=expected_case(c,ledger["cases"][n]);exp[n]=ee;d={}
        for rev,row in ev.items():
            d[rev]={k:sha((k+str(rev)).encode()) for k in HKEY}
        states[n]=d
    low=exp["MassLow"]; high=exp["MassHigh"]
    result("hand_computed_lower_mass",lambda:low[-1]["after"]["x_m"]==.75 and low[-1]["after"]["v_m_s"]==-1
           and [r["receipt"]["range_mm"] for r in low if r["policy"]]==[1500,1250,500])
    result("hand_computed_higher_mass",lambda:high[-1]["after"]["x_m"]==1.625 and high[-1]["after"]["v_m_s"]==.5
           and [r["receipt"]["range_mm"] for r in high if r["policy"]]==[1500,1375,750])
    result("wire_endian",lambda:low[2]["policy"]["input_hex"]=="0000000000000001000005dc00000000"
           and low[2]["policy"]["output_hex"]=="000007d0" and low[4]["policy"]["output_hex"]=="fffff830")
    result("all_nonidentifiable_same",lambda:series(exp["HiddenTwin"],"input_hex")==series(exp["OutOfRange"],"input_hex"))
    def row(n,idx):
        e=exp[n][idx+1];d=states[n];a=fake_actual(e,d);return a,e,d
    def edit(n,idx,path,value):
        a,e,d=row(n,idx); obj=a
        for k in path[:-1]:obj=obj[k]
        obj[path[-1]]=value
        return compare_one(a,e,d)
    result("correct_row",lambda:compare_one(*row("MassLow",1)))
    result("wrong_force_sign",lambda:edit("MassLow",1,["effect","force_N"],-2.),True)
    result("plausible_wrong_action",lambda:edit("MassLow",1,["policy","output_hex"],"fffff830"),True)
    result("private_tag_in_reserved",lambda:edit("MassLow",1,["policy","input_hex"],"0000000000000001000005dc00000001"),True)
    result("early_data",lambda:edit("Delayed",0,["receipt","range_mm"],1500),True)
    result("wrong_receipt_source",lambda:edit("MassLow",1,["receipt","source_revision"],2),True)
    result("wrong_position",lambda:edit("MassLow",1,["after","x_m"],.2501),True)
    result("unaccounted_effort",lambda:edit("MassLow",1,["after","effort_N_s"],0.),True)
    result("wrong_work",lambda:edit("MassLow",1,["effect","work_J"],-.5),True)
    result("fake_private_hash",lambda:edit("MassLow",1,["after","private_sha256"],"d"*64),True)
    result("wrong_projection",lambda:edit("TwoObservers",0,["presentation","projected_x_m"],1.5),True)
    result("parent_changed_by_spectator",lambda:edit("TwoObservers",0,["after","revision"],2),True)
    result("forbidden_truth_read",lambda:edit("Rejects",8,["status"],"OK"),True)
    result("double_effect_on_retry",lambda:edit("Rejects",18,["policy"],{"exit_code":0}),True)
    result("changed_actor_receipt_size",lambda:edit("MassLow",1,["policy","input_hex"],"00"),True)
    result("spurious_extra_wire_key",lambda:edit("MassLow",1,["policy","case_id"],"MassLow"),True)
    result("wrong_finite",lambda:edit("MassLow",1,["after","x_m"],float("nan")),True)
    result("duplicate_json_key",lambda:read_json('{"x":1,"x":2}'),True)
    result("nonfinite_json",lambda:read_json('{"x":NaN}'),True)
    ka={"case_id":"Fixture","step_index":-1};kb={"case_id":"Fixture","step_index":0};ks=[("Fixture",-1),("Fixture",0)]
    result("complete_order",lambda:trace_index([ka,kb],ks)[2])
    result("repeated_key",lambda:not trace_index([ka,ka],ks)[2] and ("Fixture",-1) in trace_index([ka,ka],ks)[1])
    result("missing_row",lambda:not trace_index([ka],ks)[2])
    result("permuted_rows",lambda:not trace_index([kb,ka],ks)[2])

    # An independently hand-written one-row synthetic SQLite record exercises real DB decoding.
    con=sqlite3.connect(":memory:");c=cases["cases"][0]
    con.execute("create table meta(k text primary key,v blob)");con.execute("insert into meta values(?,?)",("initial",dump(c["initial"]).encode()))
    con.execute("create table events("+",".join(COLUMNS)+")")
    stub=[1,0,0,b"_GenesisRoot",dump({"op":"init","initial":c["initial"]}).encode(),struct.pack(">3d",0.,0.,1.),
          0,0,b"",b"",*[b"a"*64,b"b"*64,b"c"*64]]
    con.execute("insert into events values("+",".join(["?"]*len(stub))+")",stub);con.commit()
    import tempfile
    with tempfile.TemporaryDirectory(dir=out,prefix="self-db-") as sub:
        p=Path(sub)/"mock.sqlite";disk=sqlite3.connect(p);con.backup(disk);disk.close()
        ee,ev=expected_case(c,ledger["cases"][c["case_id"]])
        single={1:ev[1]}
        result("original_mock_sqlite",lambda:db_rows(p,c["initial"],single))
        def mutated(sql,val):
            d=sqlite3.connect(p);d.execute(sql,(val,));d.commit();d.close()
            return db_rows(p,c["initial"],single)
        result("sql_original_state_wrong",lambda:mutated("update events set state=?",struct.pack(">3d",.25,0.,1.)),True)
        d=sqlite3.connect(p);d.execute("update events set state=?",(stub[5],));d.commit();d.close()
        result("sql_payload_tamper",lambda:mutated("update events set payload=?",b'{"op":"forged"}'),True)
        d=sqlite3.connect(p);d.execute("update events set payload=?",(stub[4],));d.commit();d.close()
        result("sql_parent_tamper",lambda:mutated("update events set parent_revision=?",1),True)
        result("missing_db_or_trace",lambda:file_set(Path(sub),ids(cases)),True)
    con.close()
    ok=all(v=="PASS" for v in checks.values())
    write_new(out/"controls.json",(dump({"schema":"R15_A0_Q_CONTROLS_V1","scope":"fictive-Q-selfcheck","passed":sum(v=="PASS" for v in checks.values()),"total":len(checks),"checks":checks})+"\n").encode())
    return 0 if ok else 2,{}

def simple_size(p):
    return sum(f.stat().st_size for f in p.rglob("*") if f.is_file() and not f.is_symlink())

def main(argv=None):
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument("mode",choices=["selfcheck","score"])
    for n in ("cases","ledger","out"):ap.add_argument("--"+n,type=Path,required=True)
    ap.add_argument("--lease-id",required=True);ap.add_argument("--actual",type=Path);ap.add_argument("--actual-files-sha256")
    args=ap.parse_args(argv)
    need(SLUG.fullmatch(args.lease_id),"lease_identifier");need(not args.out.exists() and not args.out.is_symlink(),"output_must_be_new")
    need((args.actual is None)==(args.actual_files_sha256 is None),"both_actual_pins")
    need((args.mode=="score")==bool(args.actual),"scope_mode")
    if args.actual is not None:
        need(args.out.resolve()!=args.actual.resolve() and args.actual.resolve() not in args.out.resolve().parents,"never_write_in_actual")
    args.out.mkdir(parents=False,mode=0o700)
    start=time.monotonic(); before=resource.getrusage(resource.RUSAGE_SELF); files={};err=None
    try:
        cases,l=inputs(args.cases,args.ledger)
        if args.mode=="selfcheck":rc,files=selfcontrols(cases,l,args.out)
        else:rc,files=score(cases,l,args.actual,args.actual_files_sha256,args.out)
    except (ValueError,TypeError,RuntimeError,KeyError,IndexError,sqlite3.Error,struct.error,OSError) as exc:
        rc=2;err=shorterr(exc)
    now=resource.getrusage(resource.RUSAGE_SELF); wall=time.monotonic()-start
    if wall>600 or now.ru_maxrss*1024>1<<30 or simple_size(args.out)>64<<20 or len(os.sched_getaffinity(0))>2:
        rc=2;err=(err+";" if err else "")+"scope_resource_exceeded"
    obs={"schema":"R15_A0_Q_EXECUTION_V1","scope":"public-A0-only","mode":args.mode,"lease_id":args.lease_id,
         "exit":rc,"error":err,"protocol_git":PROTOCOL,"abi_git":ABI,"joint_design_git":DESIGN,"source_sha256":digestfile(Path(__file__)),
         "fixture_sha256":FIXTURE,"expected_status_ledger_sha256":LEDGER,"actual_originals_sha256":files,
         "outputs_sha256":{p.name:digestfile(p) for p in sorted(args.out.iterdir()) if p.is_file()},
         "wall_s_before_receipt_write":wall,"process_rss_hwm_bytes":now.ru_maxrss*1024,
         "cpu_user_s":now.ru_utime-before.ru_utime,"cpu_system_s":now.ru_stime-before.ru_stime,
         "affinity":sorted(os.sched_getaffinity(0)),"new_bytes_before_receipt":simple_size(args.out),
         "external_monitor_required":True,"solver_calls":0,"native_actor_calls_by_Q":0,"A1":"NOT_RUN"}
    write_new(args.out/"evidence.json",(dump(obs)+"\n").encode());print(dump({"mode":args.mode,"exit":rc,"status":"COMPLETE" if not rc else "HOLD"}));return rc

if __name__=="__main__":
    try:sys.exit(main())
    except (OSError,ValueError) as exc:
        print(shorterr(exc),file=sys.stderr);sys.exit(2)
