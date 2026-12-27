"""Host transfer only after waited producer. Never execute a source/world."""
import base64
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import resource
import stat
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from checkpoint import CAP,canonical,decode,unique,bad_constant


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
    assert all(v.endswith(b"\n") and len(v)<=8192 and v.isascii() for v in lines)
    assert len(lines)>=10 and lines[0].startswith(b"BOUNDARY: ")
    assert lines[-1].startswith(b"peak_rss_kib=")
    rows=[json.loads(line.decode("ascii"),object_pairs_hook=unique,parse_constant=bad_constant)
          for line in lines[1:-1]]
    assert all(type(r) is dict and type(r.get("kind")) is str for r in rows)
    kinds=[r["kind"] for r in rows]
    assert kinds[:8]==["e30_mount","e30_precommit","e30_precommit","e30_actual_tick",
                       "e30_precommit","e30_precommit","e30_actual_tick","e30_yield"]
    assert kinds[8:10]==["e32_retask","e44_save"] and kinds[-1]=="producer_complete"
    chunks=rows[10:-1]
    assert 1<=len(chunks)<=6 and kinds[10:-1]==["checkpoint_chunk"]*len(chunks)
    size,digest=chunks[0]["bytes"],chunks[0]["sha256"]
    assert CAP==16384 and type(size) is int and 0<size<=CAP
    assert type(digest) is str and re.fullmatch("[0-9a-f]{64}",digest)
    assert len(chunks)==(size+3071)//3072
    parts=[]
    for j,ch in enumerate(chunks,1):
        assert ch.keys()=={"kind","index","count","bytes","sha256","data"}
        assert all(type(ch[n]) is int for n in ("index","count","bytes"))
        assert (ch["index"],ch["count"],ch["bytes"],ch["sha256"])==(j,len(chunks),size,digest)
        data=ch["data"]
        assert type(data) is str and data.isascii() and len(data)<=4096
        part=base64.b64decode(data,validate=True)
        assert len(part)==min(3072,size-(j-1)*3072)
        assert base64.b64encode(part).decode("ascii")==data
        parts.append(part)
    raw=b"".join(parts)
    assert len(raw)==size and sha256(raw).hexdigest()==digest
    obj=decode(raw,digest)
    assert canonical(obj)==raw
    done=rows[-1]
    assert (done["result"],done["tick"],done["bytes"],done["count"],done["sha256"],done["next"]) == (
        "E44_PREFIX_CUT2_ONLY",2,size,len(chunks),digest,"UNEXECUTED_SUFFIX")
    t1,t2,yielded,retask,saved=rows[3],rows[6],rows[7],rows[8],rows[9]
    assert (t1["global_tick"],t2["global_tick"])==(1,2)
    assert t1["actions"]==t2["actions"]==[0,1]
    assert t1["actual_state_q64"]==[0,20,0,64] and t2["actual_state_q64"]==[0,22,0,64]
    queue=obj["queued"]; lasts=[p["last"] for p in obj["private"]]
    assert queue==t2["fresh_own_packets"]==yielded["own_packets"]==retask["own_packets"]==saved["queued"]
    assert lasts==t1["fresh_own_packets"]==t2["actor_lasts"]==yielded["actor_lasts"]==retask["prior_packets"]
    assert yielded["queued_not_consumed"] is True and yielded["remaining"]==3
    assert retask["global_tick"]==obj["tick"] and retask["phase"]==obj["phase"]
    assert retask["previous_B_goals"]==obj["retask"]["prior"] and retask["new_B_goals"]==obj["retask"]["next"]
    assert retask["B_cursor"]==obj["retask"]["cursor"] and retask["A_goals"]==[0]
    assert retask["all_other_refs_values_unchanged"] is True
    assert retask["external_operator_event"] is True and retask["new_observation"] is False and retask["new_step"] is False
    assert retask["counts_after"]==saved["counts"]==obj["counts"]
    assert saved["digest"]==digest and saved["bytes"]==size and saved["retask"]==obj["retask"]
    assert saved["private"]==obj["private"] and saved["state_q64"]==t2["actual_state_q64"]
    assert saved["raw_x_v_hex"]==t2["raw_x_v_hex"]
    assert saved["world_sha256"]==sha256(obj["world_json"].encode("ascii")).hexdigest()
    return raw,digest,len(parts)


def transfer(directory):
    assert __debug__ and os.sched_getaffinity(0)=={0}
    for res,n in ((resource.RLIMIT_AS,536870912),(resource.RLIMIT_FSIZE,524288),
                  (resource.RLIMIT_NPROC,0),(resource.RLIMIT_CORE,0)):
        assert resource.getrlimit(res)==(n,n)
    log=read_regular(directory/"producer.log",65536)
    custody=read_regular(directory/"execution.txt",4096).decode("ascii").splitlines()
    assert len(custody)==5
    waited=re.fullmatch(r"(\d+) producer wait_exit=0 capture_exit=0 bytes=(\d+)",custody[-2])
    start=re.fullmatch(r"(\d+) extract start",custody[-1])
    assert waited and start and int(waited[2])==len(log) and int(waited[1])<=int(start[1])
    raw,digest,count=from_log(log)
    dest=directory/"checkpoint.json"
    save_once(dest,raw)
    assert stat.S_IMODE(dest.lstat().st_mode)==0o400 and read_regular(dest,CAP)==raw
    receipt=dict(schema="E44-host-transfer-v1",bytes=len(raw),sha256=digest,chunks=count,
                 producer_log_bytes=len(log),producer_log_sha256=sha256(log).hexdigest(),
                 producer_wait_exit=0,producer_wait_ns=int(waited[1]),extract_start_ns=int(start[1]),
                 mode="0400",exact_readback=True)
    save_once(directory/"transfer.json",canonical(receipt)+b"\n")
    # Preserve directory entry as well as file bytes before transfer.
    fd=os.open(directory,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try: os.fsync(fd)
    finally: os.close(fd)
    print(digest,flush=True)


if __name__=="__main__":
    assert len(sys.argv)==2
    transfer(Path(sys.argv[1]))
