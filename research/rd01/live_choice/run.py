"""E02 one bounded actual worker or project-free boundary preflight."""
import os
import resource
import sys
import time

sys.path.insert(0,"/src/research/i1_cloud_integration_review")
from run_passive_check import boundary


def preproject():
    assert not any(n=="genesis_lite" or n.startswith("genesis_lite.") for n in sys.modules)
    assert not any(n in sys.modules for n in ("experiment","live_world","consumer",
                                              "numpy","torch"))
    assert not os.path.exists("/input")
    for p in ("/src/research/rd02/W02-E/originals",
              "/src/research/rd02/W02-D/originals",
              "/src/research/rd01/live_choice/world_source/W02-E/originals",
              "/src/research/rd01/live_choice/world_source/W02-D/originals"):
        assert not os.path.exists(p)


if __name__=="__main__":
    start=time.monotonic()
    boundary()
    assert sys.version_info[:3]==(3,12,16)
    preproject()
    assert sys.argv[1:] in (["--preflight"],["--run"])
    if sys.argv[1:]==["--preflight"]:
        print("PREFLIGHT ONLY; no project imports",flush=True)
        sys.exit(0)
    sys.path.insert(0,"/src")
    sys.path.insert(0,"/src/research/rd01/live_choice")
    import numpy
    import pydantic
    assert numpy.__version__=="2.3.5" and pydantic.__version__=="2.13.4"
    from live_world import run
    run()
    assert "torch" not in sys.modules
    print("peak_rss_kib=",resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
          "elapsed_s=",time.monotonic()-start,flush=True)
