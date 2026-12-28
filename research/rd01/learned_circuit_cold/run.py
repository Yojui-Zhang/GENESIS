"""E102 frozen source and project-free preflight; one bounded actual."""
from hashlib import sha256
from pathlib import Path
import os
import resource
import re
import stat
import sys
import time

ROOT=Path("/src")
STAGE="research/rd01/learned_circuit_cold"
EXACT={
    "research/rd01/learned_circuit_cold/e101_native.py":"023df2c0bbbc98da637458712090090f735a2b77d668418d8cf977bebfac080b",
    "genesis_lite/world/physics.py":"98ef9cb3caeba7357c4e4bb2fb3e18c751a5eb9561e4739986e0df83a8ed089b",
    "genesis_lite/world/geometry.py":"4a4ec3ebda2fddf18027df90da6e8eddb82c1163145892fa5605ba46d218c8e2",
    "genesis_lite/world/contracts.py":"bdb992a201e57173e9d9027c1a3f1cfecc9f522f02812a0430a9f4063002c8b3",
    "genesis_lite/world/timeline.py":"a2a4b3bc6a832fde56f18e306413a28665724661523ba1658c099781d9985570",
    "genesis_lite/world/autonomy.py":"276231fab5e23c3b98411ff6e1bd1b03d83014d5097761ad7098d6d399d39c79",
    "genesis_lite/world/render.py":"8ca4d417be00efb494eb5f7ac042fac2cafc341b0be50aa920b7330e58fb6bc9",
    "genesis_lite/world/appearance.py":"54da41ffc16d3efb41248bd8ce72040b5a30cd6690e4c3923df0fff1404f4062",
    "genesis_lite/world/sdf.py":"4cec85ccfa07716bd1bee6fe1adcbd51709e43e48aedeb1f3cfa53bd1cd735eb",
    "genesis_lite/world/mesh.py":"66ff19e92a40477816d6b603447d22e3204ce41bbb19266d381941c64084aa83",
    "genesis_lite/world/shading.py":"ba250b8cbf1f00613ce4294d6707e5297e2d64a6639cdfff12790a0682f2301d",
    "genesis_lite/world/tonemap.py":"5b9d03066c3bdb8332412e6feca5ed326f8c8fc4bed9a380d8222082071cc497",
    "genesis_lite/world/native.py":"05ee3def94542f24095fbe750032a1fcde59b1f7cb2924e3a7e08d6eb144162b",
    "genesis_lite/schema.py":"23e850ab99cd4086de3e0a8a25105f7fbdbfc7a88b11d35007be90f2fdb0b361",
    "genesis_lite/color.py":"238bb9a09e2200c560ae5a00d5be5702e672b23062a6e5a4fabd707e566f79cf",
    "genesis_lite/config.py":"0c28e2947e880c99661a31df406f8863f25397341cd8944175ac74974034771b",
    "research/i1_cloud_integration_review/run_passive_check.py":"6a8d8a6bf6a42c7deb9d69deaea82438409aac2152654c51bcdf6b15374c82e1",
}


def source_check():
    rows={}
    for line in (ROOT/STAGE/"SOURCE_SHA256").read_text(encoding="ascii").splitlines():
        h,name=line.split("  ")
        assert len(h)==64 and all(c in "0123456789abcdef" for c in h)
        assert not Path(name).is_absolute() and ".." not in Path(name).parts and name not in rows
        p=ROOT/name
        assert p.is_file() and not p.is_symlink()
        assert sha256(p.read_bytes()).hexdigest()==h
        rows[name]=h
    core={n for n in rows if n.startswith("genesis_lite/") and n.endswith(".py")}
    assert len(core)==115
    required=core|{"genesis_lite/world/editor.html",
                   "research/i1_cloud_integration_review/run_passive_check.py"}|{
        STAGE+"/"+f for f in ("PREREG.md","SOURCE_ADMISSION.md","STATIC_BUDGET.md","experiment.py","run.py","run_batch.sh","extract.py","checkpoint_contract.py","e101_native.py")}
    optional={STAGE+"/FREEZE.md"}
    assert set(rows)==required|optional and len(rows)==127
    assert all(rows[name]==digest for name,digest in EXACT.items())
    actual=set()
    for p in ROOT.rglob("*"):
        assert not p.is_symlink()
        if p.is_dir():
            continue
        assert p.is_file()
        actual.add(str(p.relative_to(ROOT)))
    assert actual==set(rows)|{".git",STAGE+"/SOURCE_SHA256",STAGE+"/FREEZE.md"}


def no_project():
    assert not any(n=="genesis_lite" or n.startswith("genesis_lite.") for n in sys.modules)
    assert all(n not in sys.modules for n in ("experiment","e101_native","numpy","torch","pydantic"))


def input_check(want):
    assert re.fullmatch("[0-9a-f]{64}",want)
    p=Path("/input/checkpoint.json")
    assert p.is_file() and not p.is_symlink() and set(Path("/input").iterdir())=={p}
    fd=os.open(p,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as f:
        st=os.fstat(f.fileno())
        assert stat.S_ISREG(st.st_mode) and stat.S_IMODE(st.st_mode)==0o400 and 0<st.st_size<=12288
        assert os.fstatvfs(f.fileno()).f_flag & os.ST_RDONLY
        raw=f.read(16385)
        assert len(raw)==st.st_size and sha256(raw).hexdigest()==want
    return raw


if __name__=="__main__":
    start=time.monotonic()
    guard="research/i1_cloud_integration_review/run_passive_check.py"
    assert sha256((ROOT/guard).read_bytes()).hexdigest()==EXACT[guard]
    sys.path.insert(0,"/src/research/i1_cloud_integration_review")
    from run_passive_check import boundary
    boundary()
    assert __debug__ and sys.version_info[:3]==(3,12,16) and os.sched_getaffinity(0)=={0}
    no_project()
    assert not any(k.startswith("LD_") or k in ("DISPLAY","WAYLAND_DISPLAY") for k in os.environ)
    args=sys.argv[1:]
    assert args in (["--preflight-producer"],["--produce"]) or (len(args)==2 and args[0] in ("--preflight-consumer","--consume"))
    consumer=len(args)==2
    if consumer:
        raw=input_check(args[1])
    else:
        assert not os.path.exists("/input")
    for _,dirs,files in os.walk("/src/research"):
        assert "originals" not in dirs
        assert not {"actual.log","producer.log","consumer.log","checkpoint.json","RESULT.md"}.intersection(files)
    source_check()
    sys.path.insert(0,"/src/"+STAGE)
    if consumer:
        # Exact data contract before any native/module import. The actual
        # consumer runs the separately declared detached negative checks.
        import checkpoint_contract
        assert Path(checkpoint_contract.__file__)==ROOT/STAGE/"checkpoint_contract.py"
        checkpoint_contract.validate_checkpoint(raw,args[1])
        no_project()
    if args[0] in ("--preflight-producer","--preflight-consumer"):
        print("PREFLIGHT ONLY; no project imports",flush=True)
        sys.exit(0)
    assert args[0] in ("--produce","--consume")
    sys.path.insert(0,"/src")
    import experiment
    assert Path(experiment.__file__)==ROOT/STAGE/"experiment.py"
    assert not any(n=="genesis_lite" or n.startswith("genesis_lite.") for n in sys.modules)
    assert all(n not in sys.modules for n in ("e101_native","numpy","torch","pydantic"))
    if consumer:
        experiment.run_consumer(raw,args[1])
    else:
        experiment.run_producer()
    assert Path(sys.modules["e101_native"].__file__)==ROOT/STAGE/"e101_native.py"
    assert sys.modules["numpy"].__version__=="2.3.5" and sys.modules["pydantic"].__version__=="2.13.4"
    assert "torch" not in sys.modules
    metrics=f"peak_rss_kib={resource.getrusage(resource.RUSAGE_SELF).ru_maxrss} elapsed_s={time.monotonic()-start:.9f}"
    assert len(metrics.encode("ascii"))+1<=128
    print(metrics,flush=True)
