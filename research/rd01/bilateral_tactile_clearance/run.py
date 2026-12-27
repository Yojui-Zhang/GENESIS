"""E48 frozen source and project-free preflight; one bounded actual."""
from hashlib import sha256
from pathlib import Path
import os
import resource
import sys
import time

ROOT=Path("/src")
STAGE="research/rd01/bilateral_tactile_clearance"
EXACT={
    "genesis_lite/world/timeline.py":"a2a4b3bc6a832fde56f18e306413a28665724661523ba1658c099781d9985570",
    "genesis_lite/world/articulated.py":"e569e8346cd6112d02fd89783e02e0ace79873418e5c37a10993631e1f015bfa",
    "genesis_lite/world/geometry.py":"4a4ec3ebda2fddf18027df90da6e8eddb82c1163145892fa5605ba46d218c8e2",
    "genesis_lite/world/contracts.py":"bdb992a201e57173e9d9027c1a3f1cfecc9f522f02812a0430a9f4063002c8b3",
    "genesis_lite/world/physics.py":"98ef9cb3caeba7357c4e4bb2fb3e18c751a5eb9561e4739986e0df83a8ed089b",
    "genesis_lite/world/motion.py":"005f563ff9828fc7f787056d25e6ecaff49e80931cacfa50c08103e6350c3de6",
    "genesis_lite/config.py":"0c28e2947e880c99661a31df406f8863f25397341cd8944175ac74974034771b",
    "research/i1_cloud_integration_review/run_passive_check.py":"6a8d8a6bf6a42c7deb9d69deaea82438409aac2152654c51bcdf6b15374c82e1",
}


def source_check():
    rows={}
    for line in (ROOT/STAGE/"SOURCE_SHA256").read_text(encoding="ascii").splitlines():
        h,name=line.split("  ")
        assert len(h)==64 and all(c in "0123456789abcdef" for c in h)
        assert not Path(name).is_absolute() and ".." not in Path(name).parts and name not in rows
        assert sha256((ROOT/name).read_bytes()).hexdigest()==h
        rows[name]=h
    assert sum(n.startswith("genesis_lite/") and n.endswith(".py") for n in rows)==115
    assert all(rows[name]==digest for name,digest in EXACT.items())
    assert all(STAGE+"/"+f in rows for f in ("PREREG.md","experiment.py","run.py","run_batch.sh"))


def no_project():
    assert not any(n=="genesis_lite" or n.startswith("genesis_lite.") for n in sys.modules)
    assert all(n not in sys.modules for n in ("experiment","numpy","torch","pydantic"))


if __name__=="__main__":
    start=time.monotonic()
    sys.path.insert(0,"/src/research/i1_cloud_integration_review")
    from run_passive_check import boundary
    boundary()
    assert __debug__ and sys.version_info[:3]==(3,12,16) and os.sched_getaffinity(0)=={0}
    no_project()
    assert not os.path.exists("/input")
    for _,dirs,files in os.walk("/src/research"):
        assert "originals" not in dirs
        assert not {"actual.log","producer.log","consumer.log","checkpoint.json","RESULT.md"}.intersection(files)
    source_check()
    if sys.argv[1:]==["--preflight"]:
        print("PREFLIGHT ONLY; no project imports",flush=True)
        sys.exit(0)
    assert sys.argv[1:]==["--run"]
    sys.path[:0]=["/src","/src/"+STAGE]
    import numpy
    import pydantic
    assert numpy.__version__=="2.3.5" and pydantic.__version__=="2.13.4"
    import experiment
    assert Path(experiment.__file__)==ROOT/STAGE/"experiment.py"
    experiment.run()
    assert "torch" not in sys.modules
    metrics=f"peak_rss_kib={resource.getrusage(resource.RUSAGE_SELF).ru_maxrss} elapsed_s={time.monotonic()-start:.9f}"
    assert len(metrics.encode("ascii"))+1<=128
    print(metrics,flush=True)
