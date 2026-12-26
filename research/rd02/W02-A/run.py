"""One bounded W02-A worker or project-free boundary preflight."""
import os
import resource
import sys
import time

sys.path.insert(0, "/src/research/i1_cloud_integration_review")
from run_passive_check import boundary

if __name__ == "__main__":
    start = time.monotonic()
    boundary()
    assert sys.version_info[:3] == (3, 12, 16)
    assert not any(n == "genesis_lite" or n.startswith("genesis_lite.") for n in sys.modules)
    assert "experiment" not in sys.modules
    assert sys.argv[1:] in (["--preflight"], ["--run"])
    if sys.argv[1:] == ["--preflight"]:
        print("PREFLIGHT ONLY; no project imports", flush=True)
        sys.exit(0)
    assert not os.path.exists("/input")
    sys.path.insert(0, "/src")
    sys.path.insert(0, "/src/research/i2_recycled_lifecycle")
    sys.path.insert(0, "/src/research/rd02/W02-A")
    import numpy
    import pydantic
    assert numpy.__version__ == "2.3.5" and pydantic.__version__ == "2.13.4"
    from experiment import run
    run()
    assert "torch" not in sys.modules
    print("peak_rss_kib=", resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
          "elapsed_s=", time.monotonic()-start, flush=True)
