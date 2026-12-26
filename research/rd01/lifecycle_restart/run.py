"""One guarded process: project-free preflight, actual prefix, or novel suffix."""
import os
import resource
import stat
import sys
import time

STAGE="/src/research/rd01/lifecycle_restart"
sys.path.insert(0,"/src/research/i1_cloud_integration_review")
from run_passive_check import boundary


def no_project():
    assert not any(n=="genesis_lite" or n.startswith("genesis_lite.") for n in sys.modules)
    assert not any(n in sys.modules for n in ("experiment","joint_world","consumer","numpy","pydantic","torch","_e11_frozen_world_m","_genesis_rd02_w02m_frozen_w02d"))


def read_checkpoint(cap):
    assert os.listdir("/input")==["checkpoint.json"]
    path="/input/checkpoint.json"
    assert os.statvfs(path).f_flag & os.ST_RDONLY
    with os.fdopen(os.open(path,os.O_RDONLY|os.O_NOFOLLOW),"rb") as f:
        s=os.fstat(f.fileno())
        assert stat.S_ISREG(s.st_mode) and stat.S_IMODE(s.st_mode)==0o400 and 0<s.st_size<=cap
        raw=f.read(cap+1); assert len(raw)==s.st_size
    return raw


if __name__=="__main__":
    start=time.monotonic()
    boundary()
    assert __debug__ and sys.version_info[:3]==(3,12,16) and os.sched_getaffinity(0)=={0}
    no_project()
    for root,dirs,files in os.walk("/src/research"):
        assert "originals" not in dirs
        assert not {"producer.log","consumer.log","actual.log","checkpoint.json"}.intersection(files)
    args=sys.argv[1:]
    assert args in (["--preflight"],["--produce"]) or len(args)==2 and args[0]=="--consume"
    if args[0]!="--consume": assert not os.path.exists("/input")
    if args==["--preflight"]:
        print("PREFLIGHT ONLY; no project imports",flush=True)
        sys.exit(0)
    sys.path.insert(0,STAGE)
    if args[0]=="--consume":
        import envelope
        raw=read_checkpoint(envelope.CAP)
        obj=envelope.decode(raw,args[1])
        for rejected in envelope.rejected_copies(raw,args[1]):
            print(envelope.canonical(dict(kind="preprojection_rejection",**rejected)).decode("ascii"),flush=True)
        assert raw==read_checkpoint(envelope.CAP) and envelope.canonical(obj)==raw
        no_project()  # only pinned stdlib-only cut validator imported, still no projection/world
    sys.path.insert(0,"/src")
    import numpy
    import pydantic
    assert numpy.__version__=="2.3.5" and pydantic.__version__=="2.13.4"
    import joint_world
    if args==["--produce"]: joint_world.produce()
    else: joint_world.consume(obj,args[1])
    assert "torch" not in sys.modules
    print("peak_rss_kib=",resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,"elapsed_s=",time.monotonic()-start,flush=True)
