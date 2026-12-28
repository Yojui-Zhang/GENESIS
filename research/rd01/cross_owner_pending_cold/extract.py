"""E108 waited host-only extraction and independent actual-prefix data join."""
from base64 import b64decode,b64encode
from copy import deepcopy
from hashlib import sha256
import os,re,resource,stat,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from checkpoint_contract import CAP,CHUNK,canon,h,parse,validate_checkpoint,P_KEYS,R_KEYS
STAGE=Path(__file__).resolve().parent
ROOT=STAGE.parents[2]
BOUNDARY=b"BOUNDARY: one CPU; AS 512MiB; FSIZE 512KiB; NPROC 0; no dump; socket denied; source RO\n"

def read_regular(path,cap):
    with os.fdopen(os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK),"rb") as f:
        st=os.fstat(f.fileno())
        assert stat.S_ISREG(st.st_mode) and st.st_uid==os.getuid() and 0<st.st_size<=cap
        raw=f.read(cap+1);assert len(raw)==st.st_size
        return raw

def save_once(path,raw):
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o400)
    with os.fdopen(fd,"wb") as f:
        assert f.write(raw)==len(raw);f.flush();os.fsync(f.fileno())
        assert stat.S_IMODE(os.fstat(f.fileno()).st_mode)==0o400
    assert read_regular(path,len(raw))==raw

def manifest():
    raw=read_regular(STAGE/"SOURCE_SHA256",65536); entries={}
    for line in raw.decode("ascii").splitlines():
        digest,name=line.split("  ")
        assert re.fullmatch("[0-9a-f]{64}",digest) and name not in entries and not Path(name).is_absolute() and ".." not in Path(name).parts
        file=ROOT/name
        assert file.is_file() and not file.is_symlink() and sha256(file.read_bytes()).hexdigest()==digest
        entries[name]=digest
    assert len(entries)==127
    return sha256(raw).hexdigest()

def verify_prefix(rows,c):
    # Original exact comparable canonical row digests, from old E107 archive
    # at source review. Host additionally reconstructs current state from NEW
    # emitted records; old logs never mounted and not a state source.
    assert [h(row) for row in rows]==(STAGE/"REFERENCE_PREFIX_SHA256").read_text("ascii").splitlines()
    law,m,a,b=rows[:4];assert law["kind"]=="law" and m["kind"]=="mount"
    w=deepcopy(m["world"]);l=deepcopy(m["ledger"]);own=[a,b]
    assert h(w)==m["world_sha256"] and h(l)==m["ledger_sha256"]
    action_counts={};outcomes={}
    for t in range(1,10):
        p,r,a,b=rows[4+(t-1)*4:8+(t-1)*4]
        assert [x["kind"] for x in (p,r,a,b)]==["precommit","return","owner_receipt","owner_receipt"]
        assert all(x["tick"]==t for x in (p,r,a,b))
        assert p["source_sha256"]==h(w)==r["source_sha256"] and p["old_ledger_sha256"]==h(l)==r["old_ledger_sha256"]
        assert p["own_sha256"]==[x["own_sha256"] for x in own]
        for name,start,tracks in p["accepted_tracks"]:
            o=w["objects"]["ABCDE".index(name)];o["motion_start"]=start;o["motion"]=tracks
        assert h(w)==p["request_sha256"]==r["request_sha256"]
        for o,rv in zip(w["objects"],r["raw"],strict=True):
            o["position"]=[float.fromhex(x) for x in rv[:3]];o["velocity"]=[float.fromhex(x) for x in rv[3:]]
        assert not r["role_patch"] and h(w)==r["native_return_sha256"]==r["committed_world_sha256"]
        for choice in p["choices"]:
            k=choice["reason"];action_counts[k]=action_counts.get(k,0)+1
        for e in r["due_events"]:
            assert e[1]=="PAID" and e[5] is not None
            l["paid"].append(e[5]);(l["waste"] if e[5][4]=="C" else l["offsite"]).append(e[5])
        for e in r["grant_events"]:
            k=e[3];outcomes[k]=outcomes.get(k,0)+1
            l["resolved"].append(e[:4]+[t])
            if e[-1] is not None:l["grants"].append(e[-1])
        for e in r["environment_events"]:
            assert e[0]=="PROCESS2" and l["process"] is None
            l["process"]=e[1];l["pending"]=[e[1][0],e[2],e[1][2]]
            l["waste"]=[x for x in l["waste"] if x not in e[1][2]]
        x=r["locations"]
        for key,loc in (("reserve_tokens","reserve"),("locked_tokens","locked"),("available","available"),
                        ("retired","retired"),("k_remaining","k_remaining"),("k_used","k_used")):l[key]=x[loc]
        assert [v[2] for v in l["waste"]]==x["waste"] and [v[2] for v in l["offsite"]]==x["offsite"]
        l["tick"]=t;l["world_sha256"]=h(w)
        assert h(l)==r["ledger_sha256"]
        own=[a,b]
        for i,o in enumerate(own):
            assert o["own_sha256"]==r["own_sha256"][i]==h({**o["own"],"pv":r["raw"][i]})
    assert canon(c["world"])==canon(w) and canon(c["ledger"])==canon(l)
    assert c["raw"]==r["raw"] and c["initial_passive"]==m["raw"][2:]
    assert c["own"]==[{**x["own"],"pv":r["raw"][i]} for i,x in enumerate(own)]
    assert c["rays"]==[x["rays"] for x in own] and c["local"]==[x["committed_reach"] for x in own]
    assert c["action_counts"]==action_counts and c["outcome_counts"]==outcomes
    assert c["anchors"]==dict(p={k:p[k] for k in P_KEYS},r={k:r[k] for k in R_KEYS},p_sha=h(p),r_sha=h(r))

def from_log(raw):
    lines=raw.splitlines(keepends=True)
    assert all(len(x)<=8192 and x.endswith(b"\n") for x in lines)
    assert lines[0]==BOUNDARY and re.fullmatch(rb"peak_rss_kib=[0-9]+ elapsed_s=[0-9]+\.[0-9]{9}\n",lines[-1])
    rows=[parse(x[:-1]) for x in lines[1:-1]]
    m=rows[40];assert set(m)=={"kind","sha256","bytes","chunks"} and m["kind"]=="checkpoint_meta"
    want,size,count=m["sha256"],m["bytes"],m["chunks"]
    assert type(size) is int and 0<size<=CAP and type(count) is int and count==(size+CHUNK-1)//CHUNK<=6
    assert len(rows)==43+count
    chunks=[]
    for i,row in enumerate(rows[41:41+count]):
        assert set(row)=={"kind","index","chunks","sha256","data"} and row["kind"]=="checkpoint_chunk"
        assert (row["index"],row["chunks"],row["sha256"])==(i,count,want)
        b=b64decode(row["data"],validate=True)
        assert b64encode(b).decode("ascii")==row["data"] and len(b)==min(CHUNK,size-i*CHUNK)
        chunks.append(b)
    data=b"".join(chunks);assert len(data)==size
    assert rows[41+count]=={**m,"kind":"checkpoint_end"}
    c=validate_checkpoint(data,want)
    s=rows[-1]
    assert s["result"]=="E108_PRODUCER_COMPLETE_PENDING_AUDIT" and s["checkpoint_sha256"]==want
    assert s["tick"]==9 and s["future_precommits"]==0 and s["checkpoint_bytes"]==size
    verify_prefix(rows[:40],c)
    return data,want,count

def transfer(out):
    assert __debug__ and os.sched_getaffinity(0)=={0}
    for r,n in ((resource.RLIMIT_AS,536870912),(resource.RLIMIT_FSIZE,524288),(resource.RLIMIT_NPROC,0),(resource.RLIMIT_CORE,0)):
        assert resource.getrlimit(r)==(n,n)
    source=manifest();log=read_regular(out/"producer.log",300000)
    notes=read_regular(out/"execution.txt",4096).decode("ascii").splitlines()
    assert len(notes)==5
    waited=re.fullmatch(r"(\d+) producer wait_exit=0 capture_exit=0 bytes=(\d+)",notes[-2])
    start=re.fullmatch(r"(\d+) extract start",notes[-1])
    assert waited and start and int(waited[2])==len(log) and int(waited[1])<=int(start[1])
    raw,want,count=from_log(log)
    save_once(out/"checkpoint.json",raw)
    save_once(out/"transfer.json",canon(dict(schema="E108-transfer-v1",sha256=want,bytes=len(raw),chunks=count,
        producer_log_sha256=sha256(log).hexdigest(),producer_log_bytes=len(log),producer_wait_exit=0,capture_exit=0,
        source_manifest_sha256=source,producer_wait_ns=int(waited[1]),extract_start_ns=int(start[1]),
        exact_readback=True,reference_prefix_equal=True,mode="0400"))+b"\n")
    fd=os.open(out,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:os.fsync(fd)
    finally:os.close(fd)
    print(want,flush=True)
if __name__=="__main__":
    assert len(sys.argv)==2
    transfer(Path(sys.argv[1]))
