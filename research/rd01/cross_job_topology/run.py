"""E88 exact read-only source/dependency boundary; one project-free preflight."""
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile
from importlib import metadata, util
import json
import os
import resource
import sys
import time

ROOT=Path("/src")
STAGE=ROOT/"research/rd01/cross_job_topology"
GUARD="research/i1_cloud_integration_review/run_passive_check.py"
GUARD_SHA="6a8d8a6bf6a42c7deb9d69deaea82438409aac2152654c51bcdf6b15374c82e1"
DEPS=Path("/deps")
SITE=DEPS/"site"
WHEELS=DEPS/"wheels"
RUNTIME=Path("/opt/codex/runtimes/codex-primary-runtime/dependencies/python")
HOST_SITE=RUNTIME/"lib/python3.12/site-packages"
STDLIB=[str(RUNTIME/"lib/python312.zip"),str(RUNTIME/"lib/python3.12"),
        str(RUNTIME/"lib/python3.12/lib-dynload")]
RUNTIME_SHA="ff2ebff19fc45705ba35560fcf3b4cad7bad6595967eeed209546f0308b5ba7a"
DEPENDENCIES_SHA="1ba49c02e82a5f243a3fee5702c7119bc276da980e3c2de6ed2585a3fb44e19d"
PINS={
 "gymnasium-1.2.3-py3-none-any.whl":"e6314bba8f549c7fdcc8677f7cd786b64908af6e79b57ddaa5ce1825bffb5373",
 "cloudpickle-3.1.2-py3-none-any.whl":"9acb47f6afd73f60dc1df93bb801b472f05ff42fa6c84167d25cb206be1fbf4a",
 "Farama_Notifications-0.0.4-py3-none-any.whl":"14de931035a41961f7c056361dc7f980762a143d05791ef5794a751a2caf05ae",
}
ROOTS=("numpy","numpy.libs","numpy-2.3.5.dist-info","typing_extensions.py",
       "typing_extensions-4.16.0.dist-info")
FORBIDDEN=("pyglet","six","pygame","matplotlib","scipy","pandas","torch","tensorflow",
           "jax","PIL","cv2","pytest","mazelib","ray","networkx","rware",
           "popgym","genesis_lite")
OPTIONAL_ROOTS=("pygame","mazelib","torch","pandas","ray","networkx","rware","popgym")
THIRD=("numpy","typing_extensions","gymnasium","cloudpickle","farama_notifications",
       "experiment")
VERSIONS={"numpy":"2.3.5","typing_extensions":"4.16.0","gymnasium":"1.2.3",
          "cloudpickle":"3.1.2","farama-notifications":"0.0.4"}


def hashcheck(p,digest,size=None):
    assert p.is_file() and not p.is_symlink()
    assert len(digest)==64 and all(c in "0123456789abcdef" for c in digest)
    if size is not None:
        assert p.stat().st_size==size
    assert sha256(p.read_bytes()).hexdigest()==digest


def rows(path):
    out={}
    for line in path.read_text(encoding="ascii").splitlines():
        digest,name=line.split("  ")
        assert len(digest)==64 and all(c in "0123456789abcdef" for c in digest)
        assert not Path(name).is_absolute() and ".." not in Path(name).parts and name not in out
        out[name]=digest
    return out


def exact_files(base):
    actual=set()
    for p in base.rglob("*"):
        assert not p.is_symlink()
        if p.is_dir():
            continue
        assert p.is_file()
        actual.add(str(p.relative_to(base)))
    return actual


def ro(path):
    assert path.exists() and not path.is_symlink()
    assert os.statvfs(path).f_flag & os.ST_RDONLY


def source_check():
    manifest=STAGE/"SOURCE_SHA256"
    entries=rows(manifest)
    required={GUARD,*[str((STAGE/f).relative_to(ROOT)) for f in
        ("PREREG.md","SOURCE_ADMISSION.md","STATIC_BUDGET.md","FREEZE.md","run.py","run_batch.sh",
         "experiment.py","DEPENDENCIES.json","RUNTIME_SHA256")]}
    assert set(entries)==required and len(entries)==10 and entries[GUARD]==GUARD_SHA
    for name,digest in entries.items():
        hashcheck(ROOT/name,digest)
    assert exact_files(ROOT)==required|{".git",str(manifest.relative_to(ROOT))}
    ro(ROOT)


def dep_check():
    hashcheck(STAGE/"DEPENDENCIES.json",DEPENDENCIES_SHA)
    hashcheck(STAGE/"RUNTIME_SHA256",RUNTIME_SHA)
    dep=json.loads((STAGE/"DEPENDENCIES.json").read_text(encoding="ascii"))
    assert set(dep)=={"wheels","runtime","versions"} and dep["versions"]==VERSIONS
    runtime=dep["runtime"]
    assert tuple(runtime["roots"])==ROOTS and runtime["files"]==596
    assert runtime["bytes"]==55362185 and runtime["manifest_sha256"]==RUNTIME_SHA
    assert set(dep["wheels"])==set(PINS)
    assert {p.name for p in SITE.iterdir()}==set(ROOTS)
    assert {p.name for p in WHEELS.iterdir()}==set(PINS)
    for p in (SITE,WHEELS,HOST_SITE):
        ro(p)
    assert list(HOST_SITE.iterdir())==[]
    # The outer launch masks this entire host package directory before Python starts.
    assert any(line.split(" ")[4]==str(HOST_SITE) and "ro" in line.split(" ")[5].split(",")
               for line in Path("/proc/self/mountinfo").read_text().splitlines())
    for n in ROOTS:
        ro(SITE/n)
    installed=rows(STAGE/"RUNTIME_SHA256")
    assert len(installed)==runtime["files"] and exact_files(SITE)==set(installed)
    assert all(Path(n).parts[0] in ROOTS for n in installed)
    total=0
    for n,digest in installed.items():
        p=SITE/n
        hashcheck(p,digest)
        total+=p.stat().st_size
    assert total==runtime["bytes"]
    assert exact_files(WHEELS)==set(PINS)
    for n,digest in PINS.items():
        p=WHEELS/n
        info=dep["wheels"][n]
        assert set(info)=={"sha256","bytes","metadata_member","metadata_sha256"}
        assert info["sha256"]==digest
        ro(p)
        hashcheck(p,digest,info["bytes"])
        with ZipFile(p) as archive:
            member=info["metadata_member"]
            assert member.endswith(".dist-info/METADATA")
            assert sha256(archive.read(member)).hexdigest()==info["metadata_sha256"]
            if n.startswith("gymnasium-"):
                source=archive.read("gymnasium/envs/toy_text/taxi.py")
                assert len(source)==25184 and sha256(source).hexdigest()=="158cfeb253c008139b86e83eaaf90a40ab30552bf29e8f02cd795aefe28838cf"
    return dep


def present(prefix):
    return any(n==prefix or n.startswith(prefix+".") for n in sys.modules)


def no_third_party():
    assert not any(present(n) for n in THIRD)


def safe_modules():
    assert not any(present(n) for n in FORBIDDEN)
    assert not any(".tests." in n or n.endswith(".tests") for n in sys.modules)
    roots=(str(SITE)+"/",str(WHEELS)+"/",str(STAGE)+"/",
           str(ROOT/Path(GUARD).parent)+"/",str(RUNTIME/"lib/python3.12")+"/")
    for name,module in tuple(sys.modules.items()):
        path=getattr(module,"__file__",None)
        if path is not None:
            assert isinstance(path,str) and path.startswith(roots), (name,path)
            assert not path.startswith(str(HOST_SITE)+"/"), (name,path)


def package_precheck():
    # No optional navigation/render packages or plugin discovery from host metadata.
    assert all(util.find_spec(n) is None for n in OPTIONAL_ROOTS)
    assert not metadata.entry_points(group="gymnasium.envs")
    assert not metadata.entry_points(group="gymnasium.envs.plugins")
    for name,version in VERSIONS.items():
        assert metadata.version(name)==version


def package_postcheck(gymnasium):
    registry=gymnasium.envs.registry
    assert not any(k.startswith("popgym-") for k in registry)
    assert registry["Taxi-v3"].entry_point=="gymnasium.envs.toy_text.taxi:TaxiEnv"
    assert all(util.find_spec(n) is None for n in OPTIONAL_ROOTS)
    safe_modules()


def module_path(module,root):
    assert str(module.__file__).startswith(str(root)+"/"), module.__file__


def main():
    start=time.monotonic()
    assert sys.argv[1:] in (["--preflight"],["--run"])
    actual=sys.argv[1:]==["--run"]
    assert __debug__ and sys.version_info[:3]==(3,12,16)
    assert sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode
    assert sys.pycache_prefix=="/no-cache" and sys.path==STDLIB
    assert set(os.environ)<={"OPENBLAS_NUM_THREADS","OMP_NUM_THREADS","MKL_NUM_THREADS",
                             "NUMEXPR_NUM_THREADS","LC_CTYPE"}
    assert not any(k.startswith(("LD_","NETWORKX_","PYGAME_","SDL_")) for k in os.environ)
    hashcheck(ROOT/GUARD,GUARD_SHA)
    no_third_party()
    sys.path.insert(0,str(ROOT/Path(GUARD).parent))
    from run_passive_check import boundary
    boundary()
    assert os.sched_getaffinity(0)=={0}
    source_check()
    dep_check()
    # No implicit host package discovery. Metadata only, no package imports.
    sys.path[:]=STDLIB+[str(SITE),*[str(WHEELS/n) for n in sorted(PINS)],str(STAGE)]
    package_precheck()
    no_third_party()
    safe_modules()
    if not actual:
        print("PREFLIGHT ONLY; no project imports; verified 596 runtime files and 3 wheels",flush=True)
        return
    import numpy
    import typing_extensions
    import gymnasium
    import cloudpickle
    import farama_notifications
    module_path(numpy,SITE/"numpy")
    module_path(typing_extensions,SITE)
    for module,wheel in ((gymnasium,"gymnasium-1.2.3-py3-none-any.whl"),
                         (cloudpickle,"cloudpickle-3.1.2-py3-none-any.whl"),
                         (farama_notifications,"Farama_Notifications-0.0.4-py3-none-any.whl")):
        module_path(module,WHEELS/wheel)
    assert numpy.__version__=="2.3.5" and gymnasium.__version__=="1.2.3"
    assert cloudpickle.__version__=="3.1.2"
    package_postcheck(gymnasium)
    print("RUNTIME: headless Gymnasium1.2.3 TaxiEnv native-only; numpy2.3.5; exact dependencies",flush=True)
    import experiment
    assert Path(experiment.__file__)==STAGE/"experiment.py"
    experiment.run()
    package_postcheck(gymnasium)
    assert sys.path==STDLIB+[str(SITE),*[str(WHEELS/n) for n in sorted(PINS)],str(STAGE)]
    metrics=f"peak_rss_kib={resource.getrusage(resource.RUSAGE_SELF).ru_maxrss} elapsed_s={time.monotonic()-start:.9f}"
    assert len(metrics.encode("ascii"))+1<=128
    print(metrics,flush=True)


if __name__=="__main__":
    main()
