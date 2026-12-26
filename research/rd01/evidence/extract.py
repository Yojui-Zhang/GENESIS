"""Trusted host-only extraction. Never mount the original W02-A archive."""
import os
from pathlib import Path
import stat
import sys
from collections import defaultdict

sys.path.insert(0,str(Path(__file__).resolve().parent))
from codec import (ARCHIVE_COMMIT,ARCHIVE_SHA,ARCHIVE_SIZE,CAP,IDS,Own,
                   SCHEMA,canonical,decode,packet,parse,sha)


def read_bound(path,cap):
    fd=os.open(path,os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(fd,"rb") as f:
        st=os.fstat(f.fileno())
        assert stat.S_ISREG(st.st_mode) and 0<st.st_size<=cap
        raw=f.read(cap+1)
        assert len(raw)==st.st_size
    return raw


def save_new(path,raw):
    fd=os.open(path,os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,0o400)
    with os.fdopen(fd,"wb") as f:
        f.write(raw)
        f.flush()
        os.fsync(f.fileno())


def root_scopes(rows):
    assert len(rows)==14
    init,*events,close=rows
    assert init["kind"]=="init" and close["kind"]=="close"
    enum=tuple(init["enum"])
    assert len(enum)==4 and set(enum)==set(IDS)
    mounts={p[0]:p for p in init["own"]}
    assert tuple(p[0] for p in init["own"])==enum and len(mounts)==4
    assert all(packet(p).tick==0 for p in mounts.values())
    current=dict(mounts)
    pairs={i:[] for i in IDS}
    for t in range(1,5):
        pre,ret,committed=events[3*(t-1):3*t]
        assert [r["kind"] for r in (pre,ret,committed)]==["precommit","solver_return","commit"]
        assert all(r["tick"]==t for r in (pre,ret,committed))
        proposals=pre["proposals"]
        fresh={p[0]:p for p in committed["fresh"]}
        assert tuple(p[0] for p in proposals)==enum
        assert tuple(p[0] for p in committed["fresh"])==enum and len(fresh)==4
        for owner,tick,command,source in proposals:
            s,f=packet(source),packet(fresh[owner])
            assert type(tick) is int and command=="COLLECT" and tick==s.tick==t-1
            assert source==current[owner] and s.id==f.id==owner
            assert f.tick==t and f.previous==command
            pairs[owner].append(dict(source=source,tick=tick,command=command,fresh=fresh[owner]))
        current=fresh
    # Evaluator routing labels stay here. Each emitted scope contains only
    # that owner's actual INIT and its own previously selected source/results.
    return [dict(init=mounts[i],pairs=pairs[i]) for i in IDS]


def extract(archive,out):
    raw=read_bound(archive,ARCHIVE_SIZE)
    assert len(raw)==ARCHIVE_SIZE and sha(raw)==ARCHIVE_SHA and raw.endswith(b"\n")
    data=[parse(line) for line in raw.splitlines() if line.startswith(b"{")]
    assert len(data)==338 and data[0]["kind"]=="schema" and data[-1]["kind"]=="summary"
    assert data[0]["own_fields"]==list(Own._fields)
    groups=defaultdict(list)
    for rec in data[1:-1]:
        groups[tuple(rec["root"])].append(rec)
    assert len(groups)==24 and all(len(k)==4 for k in groups)
    scopes=[]
    for root in groups.values():
        for owner in root_scopes(root):
            scopes.append(dict(scope=len(scopes),**owner))
    assert len(scopes)==96 and sum(len(s["pairs"]) for s in scopes)==384
    payload=canonical(dict(schema=SCHEMA,archive_commit=ARCHIVE_COMMIT,
                           archive_sha256=ARCHIVE_SHA,scopes=scopes))
    digest=sha(payload)
    decode(payload,digest)
    path=out/"projection.json"
    save_new(path,payload)
    readback=read_bound(path,CAP)
    assert readback==payload and sha(readback)==digest
    assert stat.S_IMODE(path.stat().st_mode)==0o400
    receipt=dict(schema="RD01-E01-transfer-v1",archive_commit=ARCHIVE_COMMIT,
                 archive_sha256=ARCHIVE_SHA,archive_bytes=len(raw),
                 projection_sha256=digest,projection_bytes=len(payload),
                 file_mode="0o400",exact_readback=True,
                 source_roots=24,owner_scopes=96,historical_init=96,
                 historical_pairs=384,source_archive_mounted=False)
    save_new(out/"transfer.json",canonical(receipt)+b"\n")
    print(digest,flush=True)


if __name__=="__main__":
    assert len(sys.argv)==3
    extract(Path(sys.argv[1]),Path(sys.argv[2]))
