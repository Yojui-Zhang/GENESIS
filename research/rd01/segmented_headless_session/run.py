"""E30 strict caller-config parser; project-free rejection before any old module import."""
from hashlib import sha256
from pathlib import Path
import os
import resource
import sys
import time

ROOT=Path("/src")
STAGE="research/rd01/segmented_headless_session"


def parse_args(args):
    flags={"--a-goal-q64","--b-final-q64","--ticks","--chunks"}
    if len(args)!=8:
        raise ValueError("four pairs required")
    pairs={}
    for i in range(0,8,2):
        name,value=args[i],args[i+1]
        if name not in flags or name in pairs:
            raise ValueError("unknown or duplicate option")
        pairs[name]=value
    if set(pairs)!=flags:
        raise ValueError("missing option")
    def number(s):
        # Canonical short signed decimal, no duplicate tokens/leading zeros/coercion.
        if not 1<=len(s)<=2 or (s[0]=="-" and not s[1:]) or not (s[1:] if s[0]=="-" else s).isascii() or not (s[1:] if s[0]=="-" else s).isdigit():
            raise ValueError("noncanonical number")
        n=int(s)
        if str(n)!=s:
            raise ValueError("noncanonical number")
        return n
    a=number(pairs["--a-goal-q64"])
    b=number(pairs["--b-final-q64"])
    total=number(pairs["--ticks"])
    if a not in (0,4,8) or b not in (-2,0,4,6,8,10) or total not in range(1,7):
        raise ValueError("domain")
    text=pairs["--chunks"]
    if not 1<=len(text)<=11:
        raise ValueError("chunk bounds")
    chunks=tuple(number(s) for s in text.split(","))
    if not chunks or any(not 1<=n<=total for n in chunks) or sum(chunks)!=total:
        raise ValueError("chunk sum")
    return a,b,total,chunks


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
        "research/i1_headless_session/session.py":"b1296bc8d4ef66fd5bc9344e13de6b8dd54e8cd5f317e7dda14b0735dcf33147",
        "research/i1_shared_individual_loop/shared_loop.py":"2c8556f267798f63b17273f74ff329654045c66b33005d5f8c9c09a7edd64388",
        "research/i1_local_encounter_loop/encounter.py":"ee6db08b3e0ec29da8bed5d8ec2bb2326756ba6ea1e7a0972c1ba5d785df76c8",
        "research/i1_cloud_integration_review/passive_range.py":"4148d00bb183cb200fa8a02309df886314d555b6592475665bcfae61583a0220",
        "research/i1_cloud_integration_review/run_passive_check.py":"6a8d8a6bf6a42c7deb9d69deaea82438409aac2152654c51bcdf6b15374c82e1",
    }
    assert all(rows[name]==digest for name,digest in exact.items())


def no_project():
    assert not any(n=="genesis_lite" or n.startswith("genesis_lite.") for n in sys.modules)
    assert all(n not in sys.modules for n in ("session","shared_loop","encounter","passive_range","session_segments","numpy","torch","pydantic"))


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
    try:
        config=parse_args(sys.argv[1:])
    except ValueError:
        no_project()
        print("INVALID CLI; no project imports",flush=True)
        sys.exit(2)
    source_check()
    sys.path[:0]=["/src","/src/"+STAGE,"/src/research/i1_headless_session",
                  "/src/research/i1_shared_individual_loop","/src/research/i1_local_encounter_loop"]
    import numpy
    import pydantic
    assert numpy.__version__=="2.3.5" and pydantic.__version__=="2.13.4"
    from session_segments import run
    assert Path(sys.modules["session"].__file__)==ROOT/"research/i1_headless_session/session.py"
    assert Path(sys.modules["shared_loop"].__file__)==ROOT/"research/i1_shared_individual_loop/shared_loop.py"
    assert Path(sys.modules["encounter"].__file__)==ROOT/"research/i1_local_encounter_loop/encounter.py"
    run(*config)
    assert "torch" not in sys.modules
    metrics=f"peak_rss_kib={resource.getrusage(resource.RUSAGE_SELF).ru_maxrss} elapsed_s={time.monotonic()-start:.9f}"
    assert len(metrics.encode("ascii"))+1<=128
    print(metrics,flush=True)
