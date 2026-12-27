"""E69 host-only waited-producer transfer; stdlib, no candidate/project imports."""
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import resource
import stat
import sys

CAP=7600
LOG_CAP=300000
ROW_CAP=8192
BOUNDARY=b"BOUNDARY: one CPU; AS 512MiB; FSIZE 512KiB; NPROC 0; no dump; socket denied; source RO\n"


def canon(obj):
    return json.dumps(obj,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode("ascii")


def digest(obj):
    return sha256(canon(obj)).hexdigest()


def unique(pairs):
    d={}
    for k,v in pairs:
        assert k not in d
        d[k]=v
    return d


def bad_constant(s):
    raise ValueError(s)


def parse(raw):
    assert raw.isascii()
    obj=json.loads(raw.decode("ascii"),object_pairs_hook=unique,parse_constant=bad_constant)
    assert type(obj) is dict and canon(obj)==raw
    return obj


def read_regular(path,cap):
    with os.fdopen(os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK),"rb") as f:
        s=os.fstat(f.fileno())
        assert stat.S_ISREG(s.st_mode) and s.st_uid==os.getuid() and 0<s.st_size<=cap
        raw=f.read(cap+1)
        assert len(raw)==s.st_size
        return raw


def save_once(path,raw):
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o400)
    with os.fdopen(fd,"wb") as f:
        assert f.write(raw)==len(raw)
        f.flush()
        os.fsync(f.fileno())
        assert stat.S_IMODE(os.fstat(f.fileno()).st_mode)==0o400


def from_log(log):
    lines=log.splitlines(keepends=True)
    assert all(v.endswith(b"\n") and len(v)<=ROW_CAP and v.isascii() for v in lines)
    assert len(lines)>=26 and lines[0]==BOUNDARY
    assert re.fullmatch(rb"peak_rss_kib=[0-9]+ elapsed_s=[0-9]+\.[0-9]{9}\n",lines[-1])
    rows=[parse(line[:-1]) for line in lines[1:-1]]
    assert all(type(r.get("kind")) is str for r in rows)
    assert rows[-2]["kind"]=="CHECKPOINT" and rows[-1]["kind"]=="summary"
    assert sum(r["kind"]=="CHECKPOINT" for r in rows)==1
    assert rows[-1]["result"]=="E69_PRODUCER_COMPLETE_PENDING_EXTERNAL_AUDIT"
    assert rows[-2].keys()=={"kind","payload","sha256"}
    cp=rows[-2]["payload"]
    raw=canon(cp)
    want=rows[-2]["sha256"]
    assert 0<len(raw)<=CAP and re.fullmatch("[0-9a-f]{64}",want) and sha256(raw).hexdigest()==want
    assert parse(raw)==cp and cp["tick"]==11
    assert set(cp)=={"schema","case","tick","time_hex","phase","world","world_sha256","raw","ledger",
                    "ledger_sha256","roles","own","own_sha256","evaluator_rays","physical_reach",
                    "retired_a_raw","retirement_cut","prior_grant","last_cut","producer_counts"}
    assert cp["schema"]=="E69-CANONICAL-1" and cp["case"]=="CONTINUATION"
    assert cp["phase"]=="POSTCOMMIT_PREDECISION" and cp["roles"]==[False,True]
    assert cp["time_hex"]==(11/32).hex()
    assert rows[-1]["sha256"]==want and rows[-1]["tick"]==11
    mounts=[r for r in rows if r["kind"]=="mount"]
    pre=[r for r in rows if r["kind"]=="precommit"]
    ret=[r for r in rows if r["kind"]=="return"]
    assert len(mounts)==1 and len(pre)==len(ret)==11
    assert [r["tick"] for r in pre]==[r["tick"] for r in ret]==list(range(1,12))
    assert [r["kind"] for r in rows if r["kind"] in ("precommit","return")]==["precommit","return"]*11
    assert all(type(r["tick"]) is int and 0<=r["tick"]<=11 for r in rows if "tick" in r)
    assert rows.index(mounts[0])<rows.index(pre[0]) and rows.index(ret[-1])<len(rows)-2
    # Exact final committed native world: complete canonical value must match actual return,
    # actual position/velocity bits and identity. This is NOT a reconstructed checkpoint.
    final=ret[-1]
    assert cp["world_sha256"]==digest(cp["world"])==final["committed_world_sha256"]
    assert cp["raw"]==final["raw"] and cp["ledger"]==final["ledger"]
    assert cp["ledger_sha256"]==digest(cp["ledger"])==final["ledger_sha256"]
    assert [[float(v).hex() for v in o["position"]+o["velocity"]] for o in cp["world"]["objects"]]==cp["raw"]
    assert [o["id"] for o in cp["world"]["objects"]]==["A","B","D"]
    assert cp["world"]["objects"][0]["agent"] is None and cp["world"]["objects"][0]["motion"]==[]
    assert cp["world"]["objects"][0]["motion_start"]==0
    assert cp["evaluator_rays"]==final["evaluator_rays"]
    assert cp["physical_reach"]==final["committed_reach"]
    assert cp["own_sha256"]==digest(cp["own"])
    own=dict(cp["own"])
    assert own.pop("pv")==cp["raw"][1] and own==final["own_receipts"][1]
    assert final["own_receipts"][0] is None and own["owner"]=="B" and own["tick"]==11 and own["alive"] is True
    retired=ret[7]
    assert cp["retirement_cut"]["role_patch"]==retired["role_patch"] and cp["retirement_cut"]["role_patch"]
    assert all(not r["role_patch"] for i,r in enumerate(ret) if i!=7)
    assert cp["retirement_cut"]=={k:retired[k] for k in ("tick","native_return_sha256",
        "committed_world_sha256","role_patch","role_patch_sha256")}
    assert retired["role_patch_sha256"]==digest(retired["role_patch"])
    assert cp["retired_a_raw"]==cp["raw"][0]==retired["raw"][0]
    assert cp["last_cut"]=={**{k:final[k] for k in ("tick","source_sha256","request_sha256",
        "native_return_sha256","committed_world_sha256","ledger_sha256")},"own_sha256":cp["own_sha256"]}
    assert cp["prior_grant"]==final["grant_events"][0] and len(final["grant_events"])==1
    grant=cp["prior_grant"]
    assert grant["outcome"]=="GRANTED" and grant["debit"]==grant["credit"]==1
    assert grant["precut_stock"]==2
    assert grant["stock_before"]==2 and grant["stock_after"]==1
    assert grant["reserve_after_upkeep_before_grant"]==0 and grant["reserve_after"]==1
    assert grant["source"]==pre[-1]["collect"][1] and grant["source"] is not None
    proposal=dict(grant["source"])
    sid=proposal.pop("source_id")
    assert sid==digest(proposal) and proposal["owner"]=="B" and proposal["material"]=="A"
    assert proposal["source_tick"]==10 and proposal["world_sha256"]==pre[-1]["source_sha256"]
    assert proposal["ledger_sha256"]==pre[-1]["ledger_sha256"] and proposal["own_sha256"]==pre[-1]["own_sha256"][1]
    assert pre[-1]["collect"][0] is None and pre[-1]["prevalidations"][1]=="ACCEPT"
    assert pre[-1]["source_sha256"]==ret[-2]["committed_world_sha256"]
    assert pre[-1]["ledger_sha256"]==ret[-2]["ledger_sha256"]
    ledger=cp["ledger"]
    assert ledger["tick"]==11 and ledger["world_sha256"]==cp["world_sha256"]
    assert ledger["owners"]==["A","B"] and ledger["materials"]==["A","B","D"]
    assert ledger["initial_reserves"]==[1,2] and ledger["initial_locked"]==[4,1] and ledger["total"]==8
    assert ledger["reserves"]==[0,1] and ledger["locked"]==[1,1] and ledger["stocks"]==[2,0,0]
    assert ledger["spent"]==3 and ledger["retired"]==[8,None] and ledger["alive"]==[False,True]
    assert ledger["paid"]==[["A",4],["B",4],["B",8]] and ledger["missed"]==[["A",8]]
    assert ledger["released"]==[["A",9],["A",10],["A",11]] and ledger["accepted"]==[[sid,"B","A",11]]
    assert own["reserve"]==1 and own["local_material"]=="A" and own["local_stock"]==2 and own["local_status"]=="AVAILABLE"
    assert final["native_return_sha256"]==final["committed_world_sha256"] and all(final["checks"].values())
    return raw,want


def transfer(directory):
    assert __debug__ and os.sched_getaffinity(0)=={0}
    for res,n in ((resource.RLIMIT_AS,536870912),(resource.RLIMIT_FSIZE,524288),
                  (resource.RLIMIT_NPROC,0),(resource.RLIMIT_CORE,0)):
        assert resource.getrlimit(res)==(n,n)
    assert directory.is_dir() and not directory.is_symlink()
    assert stat.S_IMODE(directory.stat().st_mode)==0o700 and directory.stat().st_uid==os.getuid()
    log=read_regular(directory/"producer.log",LOG_CAP)
    custody=read_regular(directory/"execution.txt",4096).decode("ascii").splitlines()
    assert len(custody)==5
    assert re.fullmatch(r"\d+ preflight launch",custody[0])
    p=re.fullmatch(r"(\d+) preflight wait_exit=0 capture_exit=0 bytes=(\d+)",custody[1])
    launch=re.fullmatch(r"(\d+) producer launch",custody[2])
    waited=re.fullmatch(r"(\d+) producer wait_exit=0 capture_exit=0 bytes=(\d+)",custody[3])
    start=re.fullmatch(r"(\d+) extract start",custody[4])
    assert p and launch and waited and start and int(waited[2])==len(log)
    assert int(p[1])<=int(launch[1])<=int(waited[1])<=int(start[1])
    preflight=read_regular(directory/"preflight.log",4096)
    assert preflight==BOUNDARY+b"PREFLIGHT ONLY; no project imports\n" and len(preflight)==int(p[2])
    raw,want=from_log(log)
    dest=directory/"checkpoint.json"
    save_once(dest,raw)
    assert stat.S_IMODE(dest.lstat().st_mode)==0o400 and read_regular(dest,CAP)==raw
    receipt=dict(schema="E69-host-transfer-v1",tick=11,bytes=len(raw),sha256=want,
                 producer_log_bytes=len(log),producer_log_sha256=sha256(log).hexdigest(),
                 producer_wait_exit=0,producer_wait_ns=int(waited[1]),extract_start_ns=int(start[1]),
                 mode="0400",exact_readback=True)
    save_once(directory/"transfer.json",canon(receipt)+b"\n")
    fd=os.open(directory,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try: os.fsync(fd)
    finally: os.close(fd)
    print(want,flush=True)


if __name__=="__main__":
    assert len(sys.argv)==2
    transfer(Path(sys.argv[1]))
