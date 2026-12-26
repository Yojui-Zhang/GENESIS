"""Bounded caller-configurable research session; not a production runtime."""
import resource
import sys
import time

def configuration(argv):
    domains = {"--a-goal-q64": (0,4,8), "--b-final-q64": (-2,0,4,6,8,10),
               "--ticks": tuple(range(1,7))}
    if len(argv) != 6:
        raise ValueError("exactly three option/value pairs required")
    values = {}
    for key, value in zip(argv[::2], argv[1::2]):
        if key not in domains or key in values:
            raise ValueError("unknown or duplicated option")
        if value not in {str(n) for n in domains[key]}:
            raise ValueError("out-of-domain integer")
        values[key] = int(value)
    return values["--a-goal-q64"], values["--b-final-q64"], values["--ticks"]

def main(argv):
    start = time.monotonic()
    sys.path.insert(0, "/src/research/i1_cloud_integration_review")
    from run_passive_check import boundary
    boundary()
    if argv == ["--preflight"]:
        print("PREFLIGHT ONLY; no project imports", flush=True)
        return 0
    try:
        a_goal, b_final, horizon = configuration(argv)
    except ValueError as error:
        assert "genesis_lite" not in sys.modules and "shared_loop" not in sys.modules
        print("CONFIG_REJECTED:", error, "no project imports, no world steps", flush=True)
        return 2
    sys.path.insert(0, "/src")
    sys.path.insert(0, "/src/research/i1_local_encounter_loop")
    sys.path.insert(0, "/src/research/i1_shared_individual_loop")
    sys.path.insert(0, "/src/research/i1_headless_session")
    from session import run
    run(a_goal, b_final, horizon)
    assert "torch" not in sys.modules
    print("peak_rss_kib=", resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
          "elapsed_s=", time.monotonic()-start, flush=True)
    return 0

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
