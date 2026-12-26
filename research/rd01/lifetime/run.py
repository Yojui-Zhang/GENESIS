"""One bounded E06 worker, or the identical project-free boundary preflight."""
import hashlib
import os
from pathlib import Path
import resource
import sys
import time

SRC=Path("/src")
STAGE=SRC/"research/rd01/lifetime"
GUARD=SRC/"research/i1_cloud_integration_review"
ENCOUNTER=SRC/"research/i1_local_encounter_loop"
SURVIVAL=SRC/"research/i2_conserved_survival"
SOURCE_SHA={
    GUARD/"run_passive_check.py":"6a8d8a6bf6a42c7deb9d69deaea82438409aac2152654c51bcdf6b15374c82e1",
    ENCOUNTER/"encounter.py":"ee6db08b3e0ec29da8bed5d8ec2bb2326756ba6ea1e7a0972c1ba5d785df76c8",
    SURVIVAL/"brain.py":"44828fee906db937a0af8aa7c0ae9891b0b1425b8bd58f7338956a9c30a64fce",
    SURVIVAL/"ledger.py":"431297ea7de06a260f4dc7fbdf474a1722af9ab1a81911e2747b7d644e1d106d",
    SURVIVAL/"experiment.py":"57f55bd08c7957abffde9c37373b26b93f0b8cdd3e9859ec63fcdc4637b7786a",
}


def assert_sha(path):
    assert path.is_file() and not path.is_symlink()
    assert hashlib.sha256(path.read_bytes()).hexdigest()==SOURCE_SHA[path], str(path)


assert_sha(GUARD/"run_passive_check.py")
sys.path.insert(0,str(GUARD))
from run_passive_check import boundary
assert Path(sys.modules["run_passive_check"].__file__)==GUARD/"run_passive_check.py"


def preproject():
    assert not any(n=="genesis_lite" or n.startswith("genesis_lite.") for n in sys.modules)
    assert not any(n in sys.modules for n in ("experiment","brain","ledger","encounter",
                                              "viability","lifetime_world","numpy","pydantic","torch"))
    assert not os.path.exists("/input")
    assert not (SURVIVAL/"originals").exists() and not (STAGE/"originals").exists()


if __name__=="__main__":
    start=time.monotonic()
    boundary()
    assert sys.version_info[:3]==(3,12,16)
    preproject()
    assert sys.argv[1:] in (["--preflight"],["--run"])
    if sys.argv[1:]==["--preflight"]:
        print("PREFLIGHT ONLY; no project imports",flush=True)
        sys.exit(0)
    for path in SOURCE_SHA:
        assert_sha(path)
    # Unique stage module names. The original generic names are resolved only
    # to the actual verified Q13 and encounter source, not another RD01 brain.
    sys.path.insert(0,str(SRC))
    sys.path.insert(0,str(ENCOUNTER))
    sys.path.insert(0,str(SURVIVAL))
    sys.path.insert(0,str(STAGE))
    import numpy
    import pydantic
    assert numpy.__version__=="2.3.5" and pydantic.__version__=="2.13.4"
    import lifetime_world
    for name,base in (("brain",SURVIVAL),("ledger",SURVIVAL),("experiment",SURVIVAL),
                      ("encounter",ENCOUNTER),("viability",STAGE),("lifetime_world",STAGE)):
        assert Path(sys.modules[name].__file__)==base/(name+".py")
    lifetime_world.run()
    assert "torch" not in sys.modules
    print("peak_rss_kib=",resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
          "elapsed_s=",time.monotonic()-start,flush=True)
