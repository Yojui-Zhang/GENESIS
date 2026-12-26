"""Single admitted execution, reusing the tested process-local boundary."""
import sys
import resource
import time
sys.path.insert(0, "/src/research/i1_cloud_integration_review")
from run_passive_check import boundary

if __name__ == "__main__":
    start = time.monotonic()
    boundary()
    if sys.argv[1:] == ["--preflight"]:
        print("PREFLIGHT ONLY; no encounter/project imports", flush=True)
        sys.exit(0)
    assert not sys.argv[1:]
    sys.path.insert(0, "/src")
    sys.path.insert(0, "/src/research/i1_local_encounter_loop")
    from encounter import run
    run()
    print("peak_rss_kib=",resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
          "elapsed_s=",time.monotonic()-start,flush=True)
