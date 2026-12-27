"""E32 bounded live operator retask; project-free boundary preflight."""
from hashlib import sha256
from pathlib import Path
import os
import resource
import sys
import time

ROOT=Path("/src")
STAGE="research/rd01/live_target_retask"


def source_check():
    rows={}
    for line in (ROOT/STAGE/"SOURCE_SHA256").read_text(encoding="ascii").splitlines():
        h,name=line.split("  ")
        assert len(h)==64 and all(c in "0123456789abcdef" for c in h)
        assert not Path(name).is_absolute() and ".." not in Path(name).parts and name not in rows
        assert sha256((ROOT/name).read_bytes()).hexdigest()==h
        rows[name]=h
    assert sum(n.startswith("genesis_lite/") and n.endswith(".py") for n in rows)==115
    exact={
        "research/rd01/segmented_headless_session/session_segments.py":"3d92ad08a4419f923e18b0aa57fdc0b2b0af086726a0830df60d82abb56570e4",
        "research/i1_headless_session/session.py":"b1296bc8d4ef66fd5bc9344e13de6b8dd54e8cd5f317e7dda14b0735dcf33147",
        "research/i1_shared_individual_loop/shared_loop.py":"2c8556f267798f63b17273f74ff329654045c66b33005d5f8c9c09a7edd64388",
        "research/i1_local_encounter_loop/encounter.py":"ee6db08b3e0ec29da8bed5d8ec2bb2326756ba6ea1e7a0972c1ba5d785df76c8",
        "research/i1_cloud_integration_review/passive_range.py":"4148d00bb183cb200fa8a02309df886314d555b6592475665bcfae61583a0220",
        "research/i1_cloud_integration_review/run_passive_check.py":"6a8d8a6bf6a42c7deb9d69deaea82438409aac2152654c51bcdf6b15374c82e1",
    }
    assert all(rows[name]==digest for name,digest in exact.items())


def no_project():
    assert not any(n=="genesis_lite" or n.startswith("genesis_lite.") for n in sys.modules)
    assert all(n not in sys.modules for n in ("session","shared_loop","encounter","passive_range","session_segments","retask_session","numpy","torch","pydantic"))


if __name__=="__main__":
    start=time.monotonic()
    sys.path.insert(0,"/src/research/i1_cloud_integration_review")
    from run_passive_check import boundary
    boundary()
    assert __debug__ and sys.version_info[:3]==(3,12,16)
    no_project()
    assert not os.path.exists("/input")
    for root,dirs,files in os.walk("/src/research"):
        assert "originals" not in dirs and "actual.log" not in files and "RESULT.md" not in files
    if sys.argv[1:]==["--preflight"]:
        print("PREFLIGHT ONLY; no project imports",flush=True)
        sys.exit(0)
    assert sys.argv[1:]==["--run"]
    source_check()
    sys.path[:0]=["/src","/src/"+STAGE,"/src/research/rd01/segmented_headless_session","/src/research/i1_headless_session",
                  "/src/research/i1_shared_individual_loop","/src/research/i1_local_encounter_loop"]
    import numpy
    import pydantic
    assert numpy.__version__=="2.3.5" and pydantic.__version__=="2.13.4"
    from retask_session import run
    assert Path(sys.modules["session_segments"].__file__)==ROOT/"research/rd01/segmented_headless_session/session_segments.py"
    assert Path(sys.modules["session"].__file__)==ROOT/"research/i1_headless_session/session.py"
    assert Path(sys.modules["shared_loop"].__file__)==ROOT/"research/i1_shared_individual_loop/shared_loop.py"
    assert Path(sys.modules["encounter"].__file__)==ROOT/"research/i1_local_encounter_loop/encounter.py"
    run()
    assert "torch" not in sys.modules
    metrics=f"peak_rss_kib={resource.getrusage(resource.RUSAGE_SELF).ru_maxrss} elapsed_s={time.monotonic()-start:.9f}"
    assert len(metrics.encode("ascii"))+1<=128
    print(metrics,flush=True)
