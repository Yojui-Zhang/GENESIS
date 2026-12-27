"""E41 one bounded actual worker or project-free boundary preflight."""
import os
import resource
import sys
import time

sys.path.insert(0, "/src/research/i1_cloud_integration_review")
from run_passive_check import boundary


def preproject():
    assert not any(n == "genesis_lite" or n.startswith("genesis_lite.") for n in sys.modules)
    assert not any(n in sys.modules for n in ("experiment", "source_bridge", "policy", "pomdp_py", "numpy", "scipy", "gymnasium", "cloudpickle", "pygame", "torch", "pybullet"))
    assert not os.path.exists("/input") and not os.path.exists("/external")
    assert not os.path.exists("/src/research/rd01/bounded_report_memory")
    for root, dirs, files in os.walk("/src/research"):
        assert "originals" not in dirs
        assert "actual.log" not in files and "RESULT.md" not in files


if __name__ == "__main__":
    start = time.monotonic()
    boundary()
    assert __debug__ and sys.version_info[:3] == (3, 12, 16)
    preproject()
    assert sys.argv[1:] in (["--preflight"], ["--run"])
    if sys.argv[1:] == ["--preflight"]:
        print("PREFLIGHT ONLY; no project imports", flush=True)
        sys.exit(0)
    sys.path.insert(0, "/src")
    sys.path.insert(0, "/src/research/rd01/active_context_sensing")
    from experiment import run
    run()
    assert not any(n.split(".")[0] in ("pomdp_py","numpy","scipy","gymnasium","cloudpickle","pygame","torch","pybullet") for n in sys.modules)
    metrics = f"peak_rss_kib={resource.getrusage(resource.RUSAGE_SELF).ru_maxrss} elapsed_s={time.monotonic()-start:.9f}"
    assert len(metrics.encode("ascii")) + 1 <= 128
    print(metrics, flush=True)
