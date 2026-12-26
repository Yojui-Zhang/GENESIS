"""One bounded WRM01 worker invocation; project-free preflight and decoder."""
from copy import deepcopy
import os
import resource
import stat
import sys
import time

sys.path.insert(0,"/src/research/i1_world_restart_memory")
sys.path.insert(0,"/src/research/i1_cloud_integration_review")
from run_passive_check import boundary
from codec import CAP, canonical, decode, sha


def preproject():
    assert not any(n == "genesis_lite" or n.startswith("genesis_lite.")
                   for n in sys.modules)
    assert "experiment" not in sys.modules


def load(digest):
    path="/input/checkpoint.json"
    assert os.statvfs(path).f_flag & os.ST_RDONLY
    with open(path,"rb") as f:
        st=os.fstat(f.fileno())
        assert stat.S_ISREG(st.st_mode) and 0<st.st_size<=CAP and not st.st_mode & 0o222
        payload=f.read(CAP+1)
        assert len(payload)==st.st_size
    preproject()
    data=decode(payload,digest)
    # Precisely two decoder controls; neither can call solver or import project.
    truncated=payload[:-1]
    assert truncated and sha(truncated)!=digest
    try:
        decode(truncated,digest)
    except ValueError as exc:
        assert str(exc)=="digest"
        print(canonical({"k":"negative","case":"truncated","result":"REJECT_DIGEST",
                         "project_imported":False,"solver_calls":0}).decode("ascii"),flush=True)
    else:
        raise AssertionError("truncated checkpoint accepted")
    foreign=deepcopy(data)
    foreign["roots"][0]["private"]["id"]="wrong"
    changed=canonical(foreign)
    new_digest=sha(changed)
    assert new_digest!=digest
    try:
        decode(changed,new_digest)
    except ValueError as exc:
        assert str(exc)=="identity"
        print(canonical({"k":"negative","case":"foreign_identity","result":"REJECT_IDENTITY",
                         "matching_mutation_digest":True,"project_imported":False,
                         "solver_calls":0}).decode("ascii"),flush=True)
    else:
        raise AssertionError("foreign private identity accepted")
    preproject()
    assert canonical(data)==payload and sha(payload)==digest
    print(canonical({"k":"checkpoint_read","bytes":len(payload),"sha256":digest,
                     "ro":True,"project_imported":False}).decode("ascii"),flush=True)
    return data


if __name__=="__main__":
    start=time.monotonic()
    boundary()
    preproject()
    args=sys.argv[1:]
    assert len(args) in (1,2)
    if args==["--preflight"]:
        assert not os.path.exists("/input")
        print("PREFLIGHT ONLY; no project imports",flush=True)
        sys.exit(0)
    if args==["--produce"]:
        assert not os.path.exists("/input")
        data=None
    else:
        assert len(args)==2 and args[0]=="--consume"
        data=load(args[1])
    # No project code or solver reachable from the pure input decoder above.
    sys.path.insert(0,"/src")
    sys.path.insert(0,"/src/research/i1_local_encounter_loop")
    from experiment import produce, consume
    if args==["--produce"]:
        produce()
    else:
        consume(data)
    assert "torch" not in sys.modules
    print("peak_rss_kib=",resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
          "elapsed_s=",time.monotonic()-start,flush=True)
