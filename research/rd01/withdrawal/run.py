"""One bounded RD01-W01 worker, or project-free boundary-only preflight."""
import os
import resource
import sys
import time

sys.path.insert(0, "/src/research/i1_cloud_integration_review")
from run_passive_check import boundary

if __name__ == "__main__":
    start = time.monotonic()
    boundary()
    assert not any(n == "genesis_lite" or n.startswith("genesis_lite.") for n in sys.modules)
    assert not any(n in sys.modules for n in ("study", "experiment", "brain", "policy"))
    assert sys.argv[1:] in (["--preflight"], ["--run"])
    if sys.argv[1:] == ["--preflight"]:
        print("PREFLIGHT ONLY; no project imports", flush=True)
        sys.exit(0)
    assert not os.path.exists("/input")
    sys.path.insert(0, "/src")
    sys.path.insert(0, "/src/research/i1_local_encounter_loop")
    sys.path.insert(0, "/src/research/i1_tiny_brain_active_inquiry")
    sys.path.insert(0, "/src/research/rd01/withdrawal")
    from study import run
    run()
    assert "torch" not in sys.modules
    print("peak_rss_kib=", resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
          "elapsed_s=", time.monotonic() - start, flush=True)
