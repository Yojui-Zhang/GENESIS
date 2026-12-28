"""E102 host-only actual waited-producer checkpoint extraction. Stdlib/data only."""
from base64 import b64decode, b64encode
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import resource
import stat
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from checkpoint_contract import validate_checkpoint,unpack,geometry,owner,blob,pv_bytes,digest,eq

CAP = 12288
CHUNK = 3072
LOG_CAP = 300000
ROW_CAP = 8192
BOUNDARY = b"BOUNDARY: one CPU; AS 512MiB; FSIZE 512KiB; NPROC 0; no dump; socket denied; source RO\n"
E101_SHA = "023df2c0bbbc98da637458712090090f735a2b77d668418d8cf977bebfac080b"
STAGE = "research/rd01/learned_circuit_cold"
ZERO = ["0x0.0p+0"] * 3


def canon(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                      allow_nan=False).encode("ascii")


def h(obj):
    return sha256(canon(obj)).hexdigest()


def unique(pairs):
    d = {}
    for k, v in pairs:
        assert k not in d
        d[k] = v
    return d


def bad_constant(s):
    raise ValueError(s)


def parse(raw):
    assert raw.isascii()
    obj = json.loads(raw.decode("ascii"), object_pairs_hook=unique, parse_constant=bad_constant)
    assert canon(obj) == raw
    return obj


def read_regular(path, cap):
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as f:
        s = os.fstat(f.fileno())
        assert stat.S_ISREG(s.st_mode) and s.st_uid == os.getuid() and 0 < s.st_size <= cap
        raw = f.read(cap + 1)
        assert len(raw) == s.st_size
        return raw


def save_once(path, raw):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o400)
    with os.fdopen(fd, "wb") as f:
        assert f.write(raw) == len(raw)
        f.flush()
        os.fsync(f.fileno())
        assert stat.S_IMODE(os.fstat(f.fileno()).st_mode) == 0o400


def manifest_check():
    root = Path(__file__).resolve().parents[3]
    stage = root / STAGE
    path = stage / "SOURCE_SHA256"
    raw = path.read_bytes()
    rows = {}
    for line in raw.decode("ascii").splitlines():
        digest, name = line.split("  ")
        assert re.fullmatch("[0-9a-f]{64}", digest)
        assert not Path(name).is_absolute() and ".." not in Path(name).parts and name not in rows
        p = root / name
        assert p.is_file() and not p.is_symlink() and sha256(p.read_bytes()).hexdigest() == digest
        rows[name] = digest
    core = {n for n in rows if n.startswith("genesis_lite/") and n.endswith(".py")}
    required = core | {"genesis_lite/world/editor.html", "research/i1_cloud_integration_review/run_passive_check.py"} | {
        STAGE + "/" + n for n in ("PREREG.md", "SOURCE_ADMISSION.md", "STATIC_BUDGET.md", "FREEZE.md",
                                   "experiment.py", "run.py", "run_batch.sh", "extract.py",
                                   "checkpoint_contract.py", "e101_native.py")}
    assert len(core) == 115 and set(rows) == required and len(rows) == 127
    assert rows[STAGE + "/e101_native.py"] == E101_SHA
    assert Path(sys.modules["checkpoint_contract"].__file__).resolve() == stage / "checkpoint_contract.py"
    return sha256(raw).hexdigest()


def verify_prefix(m,template,pre,ret,cp):
    """Host joins the actual P/R chain; no solver, hidden mapping or actor calls."""
    assert m[0:4]==["M",0,0,True] and len(m)==13
    assert template[0]=="WORLD_TEMPLATE"
    w=deepcopy(template[1])
    assert m[4]==template[2]==h(w) and m[5]==b64encode(pv_bytes([o["position"]+o["velocity"] for o in w["objects"]])).decode("ascii")
    c=m[6];p=m[8];state=m[10];raw=m[5]
    assert c==[0,m[4],0,0,0,0,1,0,False,None,False,[],[],[],None]
    assert h(c)==m[7] and h(p)==m[9]
    assert geometry(raw)==(m[11],m[12]) and owner(c,raw,m[11],m[12],None,0)==p
    assert blob(state,16)==bytes([0]*8+[1]+[0]*7)
    witnesses=[];active=None
    commands=[[0.,6.,0.],[6.,0.,0.],[0.,-6.,0.],[-6.,0.,0.]]+[[0.,0.,0.]]*3
    for tick,(pr,r) in enumerate(zip(pre,ret,strict=True),1):
        assert len(pr)==12 and len(r)==13 and pr[:3]==["P",0,tick] and r[:3]==["R",0,tick]
        assert pr[3]==h(w)==c[1] and pr[5]==h(c) and pr[6]==h(p) and pr[7]==digest(blob(state,16))
        choice,sid,gcmd=pr[9:12];a,b,_=choice
        assert a in (0,2,4,5,6)
        if sid is not None:
            assert a in (5,6) and b in (1,2) and p[5][b-1] and p[3]==[0.,0.,1.,0.,0.,0.]
            assert sid==h(["A",a,b,tick-1,pr[3],pr[5],pr[6]])
            assert sid not in [e[0] for e in c[11]]
        else: assert a in (0,2,4)
        expected_track=[c[5],4 if c[3]==2 else 1 if c[2]==1 else 3] if c[2] in (1,3) else None
        assert gcmd==expected_track
        req=deepcopy(w)
        def track(i,a):
            req["objects"][i]["motion"]=[{"time":0.0,"targets":{},"velocity":commands[a]}]
            req["objects"][i]["motion_start"]=(tick-1)/32
        track(0,a)
        if gcmd: track(*gcmd)
        assert h(req)==pr[4]
        nr=r[6];old=unpack(raw);new=unpack(nr)
        for i,o in enumerate(req["objects"]):
            v=commands[a] if i==0 else commands[gcmd[1]] if gcmd and i==gcmd[0] else [0.,0.,0.]
            assert new[i][:3]==[old[i][j]+v[j]/32 for j in range(3)] and new[i][3:]==v
            o["position"]=new[i][:3];o["velocity"]=new[i][3:]
        assert h(req)==r[3]
        bands,local=geometry(nr);assert eq(bands,r[7]) and eq(local,r[8])
        gaps=[]
        for i in range(5):
            for j in range(i+1,5):
                gaps.append(round(max(max(min(old[j][k],new[j][k])-.125-(max(old[i][k],new[i][k])+.125),
                    min(old[i][k],new[i][k])-.125-(max(old[j][k],new[j][k])+.125)) for k in range(3))*64))
        assert gaps==r[9] and min(gaps)>0
        phase,stage,button,gate,job,served,done,op,cycle,first=r[10]
        accepted,services,cycles=deepcopy(c[11:14]);ack=0
        for e in r[11]:
            if e[0] in ("PRESS","RELEASE"):
                assert sid and b==e[1] and a==(5 if e[0]=="PRESS" else 6) and local[b-1][3] and old[0]==new[0]
                accepted.append([sid,a,b,e[2],tick]);ack=a
                if a==5:
                    assert active is None
                    active=dict(tick=tick,button=b,source=sid,world_sha=pr[3],circuit_sha=pr[5],own=p,own_sha=pr[6],choice=choice)
            elif e[0]=="OPEN":
                assert active and tick==active["tick"]+3 and c[2]==1 and c[3]==2
                assert c[5] in (3,4) and new[c[5]][0]==24/64 and new[c[5]][3:]==[0.,0.,0.]
                assert all(x[0] is None for x in bands[0 if e[1]==1 else 2])
            elif e[0]=="SERVICE":
                assert c[2]==2 and c[9]==e[2] and new[0]==[0.,(24 if e[1]==1 else -24)/64,1.,0.,0.,0.]
                assert accepted[-1][1]==5
                services.append([c[6],e[1],tick,e[2],accepted[-1][0]])
            elif e[0]=="CLOSED":
                assert c[2]==3 and c[3]==2 and new[0]==[0.,0.,1.,0.,0.,0.] and all(new[i][0]==0 and new[i][3:]==[0.,0.,0.] for i in (3,4))
                cycles.append([c[6],c[4],c[5],c[10],tick]);assert e[1]==int(c[10])
            elif e[0]=="NEW_JOB": assert tick==28 and job==2 and first==28 and len(services)==2
            else: raise AssertionError(e)
        cc=[tick,r[3],phase,stage,button,gate,job,served,done,op,cycle,accepted,services,cycles,first]
        pp=owner(cc,nr,bands,local,a,ack);ss=r[12]
        assert h(cc)==r[4] and h(pp)==r[5] and blob(ss,16)[6]==served
        if any(e[0]=="OPEN" for e in r[11]):
            witnesses.append(dict(press=active,open=dict(tick=tick,own=pp,own_sha=r[5],raw=nr,
                             raw_sha=digest(blob(nr,240)),state=ss,state_sha=digest(blob(ss,16)))))
            active=None
        w,c,p,raw,state=req,cc,pp,nr,ss
    assert active is None and len(witnesses)==2
    assert eq(cp["witnesses"],witnesses) and eq(cp["world"],w) and cp["world_sha"]==h(w)
    assert eq(cp["circuit"],c) and eq(cp["own"],p) and cp["raw"]==raw and cp["state"]==state
    assert geometry(raw)==(cp["bands"],cp["local"])


def from_log(log):
    lines=log.splitlines(keepends=True)
    assert all(v.endswith(b"\n") and len(v)<=ROW_CAP and v.isascii() for v in lines)
    assert lines[0]==BOUNDARY and re.fullmatch(rb"peak_rss_kib=[0-9]+ elapsed_s=[0-9]+\.[0-9]{9}\n",lines[-1])
    rows=[parse(line[:-1]) for line in lines[1:-1]]
    assert rows[0][0]=="LAW" and rows[1][0]=="M" and rows[2][0]=="WORLD_TEMPLATE"
    assert [r[0] for r in rows[3:59]]==["P","R"]*28
    pre,ret=rows[3:59:2],rows[4:59:2]
    meta=rows[59]
    assert len(meta)==4 and meta[0]=="CHECKPOINT_META"
    want,size,count=meta[1:]
    assert re.fullmatch("[0-9a-f]{64}",want) and type(size) is int and 0<size<=CAP and type(count) is int
    assert 1<=count<=4 and count==(size+CHUNK-1)//CHUNK and len(rows)==62+count
    chunks=[]
    for i,ch in enumerate(rows[60:60+count]):
        assert ch[:4]==["CHECKPOINT_CHUNK",i,count,want] and len(ch)==5
        b=b64decode(ch[4],validate=True)
        assert len(b)==min(CHUNK,size-i*CHUNK) and b64encode(b).decode("ascii")==ch[4]
        chunks.append(b)
    data=b"".join(chunks)
    assert len(data)==size and sha256(data).hexdigest()==want
    assert rows[60+count]==["CHECKPOINT_END",want,size,count]
    cp=validate_checkpoint(data,want)
    done=rows[61+count]
    assert done["kind"]=="summary" and done["result"]=="E102_PRODUCER_COMPLETE_PENDING_AUDIT"
    assert (done["tick"],done["actual_steps"],done["checkpoint_sha256"],done["checkpoint_bytes"],done["checkpoint_chunks"])==(28,28,want,size,count)
    assert (done["final_world_sha"],done["final_own_sha"],done["final_state_sha"],done["future_precommits"],done["pending"])==(cp["world_sha"],cp["own_sha"],cp["state_sha"],0,None)
    verify_prefix(rows[1],rows[2],pre,ret,cp)
    return data,want,count


def transfer(directory):
    assert __debug__ and os.sched_getaffinity(0) == {0}
    for res, n in ((resource.RLIMIT_AS,536870912),(resource.RLIMIT_FSIZE,524288),
                   (resource.RLIMIT_NPROC,0),(resource.RLIMIT_CORE,0)):
        assert resource.getrlimit(res) == (n,n)
    assert all(n not in sys.modules for n in ("genesis_lite", "e101_native", "experiment", "numpy", "pydantic", "torch"))
    manifest_sha = manifest_check()
    log = read_regular(directory / "producer.log", LOG_CAP)
    custody = read_regular(directory / "execution.txt", 4096).decode("ascii").splitlines()
    assert len(custody) == 5
    waited = re.fullmatch(r"(\d+) producer wait_exit=0 capture_exit=0 bytes=(\d+)", custody[-2])
    start = re.fullmatch(r"(\d+) extract start", custody[-1])
    assert waited and start and int(waited[2]) == len(log) and int(waited[1]) <= int(start[1])
    raw, digest, count = from_log(log)
    dest = directory / "checkpoint.json"
    save_once(dest, raw)
    assert stat.S_IMODE(dest.lstat().st_mode) == 0o400 and read_regular(dest, CAP) == raw
    receipt = dict(schema="E102-host-transfer-v1", bytes=len(raw), sha256=digest, chunks=count,
                   producer_log_bytes=len(log), producer_log_sha256=sha256(log).hexdigest(),
                   producer_wait_exit=0, producer_wait_ns=int(waited[1]), extract_start_ns=int(start[1]),
                   source_manifest_sha256=manifest_sha, mode="0400", exact_readback=True)
    save_once(directory / "transfer.json", canon(receipt) + b"\n")
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)
    print(digest, flush=True)


if __name__ == "__main__":
    assert len(sys.argv) == 2
    transfer(Path(sys.argv[1]))
