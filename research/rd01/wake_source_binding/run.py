"""Bounded archived conformance only."""
import sys
import resource
import time

def main():
    start=time.monotonic()
    sys.path.insert(0,"/src/research/i1_cloud_integration_review")
    from run_passive_check import boundary
    boundary()
    if sys.argv[1:]==["--preflight"]:
        print("PREFLIGHT ONLY; no project imports",flush=True)
        return
    assert sys.argv[1:]==["--run"]
    sys.path[:0]=["/src/research/rd01/wake_source_binding","/src/research/rd01/live_owner_gap",
                  "/src/research/rd01/live_owner_gap/lineage"]
    from conformance import conformance
    conformance()
    print("peak_rss_kib=", resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
          "elapsed_s=",time.monotonic()-start,flush=True)
if __name__=="__main__":
    main()
