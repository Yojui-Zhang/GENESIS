"""Trusted host stdlib extraction only, after successful producer wait."""
import os
from pathlib import Path
import stat
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from codec import CAP, LOG_CAP, canonical, decode, from_log, sha


def read_bound(path, cap):
    flags=os.O_RDONLY | os.O_NOFOLLOW
    with os.fdopen(os.open(path,flags),"rb") as f:
        st=os.fstat(f.fileno())
        assert stat.S_ISREG(st.st_mode) and 0<st.st_size<=cap
        raw=f.read(cap+1)
        assert len(raw)==st.st_size
    return raw


def save_new(path, content, mode):
    flags=os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
    with os.fdopen(os.open(path,flags,mode),"wb") as f:
        f.write(content)
        f.flush()
        os.fsync(f.fileno())


def extract(directory):
    log=read_bound(directory/"producer.log",LOG_CAP)
    payload,digest=from_log(log)
    out=directory/"checkpoint.json"
    save_new(out,payload,0o444)
    exact=read_bound(out,CAP)
    assert exact==payload and not out.stat().st_mode & 0o222
    decode(exact,digest)
    receipt={"schema":"WRM01-host-transfer-v1","bytes":len(exact),"sha256":digest,
             "producer_log_sha256":sha(log),"mode":oct(stat.S_IMODE(out.stat().st_mode)),
             "exact_decoded_bytes":True,"producer_exit_status":0}
    save_new(directory/"transfer.json",canonical(receipt)+b"\n",0o444)
    # Shell consumes only the validated hex digest, never a checkpoint command.
    print(digest,flush=True)


if __name__=="__main__":
    assert len(sys.argv)==2
    extract(Path(sys.argv[1]))
