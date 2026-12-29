"""One scoped offline role. Run only after root's immutable freeze and review."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

root = Path(__file__).resolve().parents[2]
study = root / "research/i2_history_reachability"
if len(sys.argv) != 2 or sys.argv[1] not in ("baseline", "candidate"):
    raise SystemExit("role required")
role = sys.argv[1]
out = study / "originals" / role
out.mkdir(parents=True, exist_ok=False)  # no overwrite or repeat
python_root = "/opt/codex/runtimes/codex-primary-runtime/dependencies/python"
cmd = [
    "/usr/bin/timeout", "--signal=TERM", "--kill-after=1s", "60s",
    "/usr/bin/taskset", "-c", "0",
    "/usr/bin/prlimit", "--as=536870912:536870912", "--cpu=60:60",
    "--fsize=1048576:1048576", "--core=0:0", "--",
    "/usr/bin/bwrap", "--unshare-all", "--die-with-parent", "--new-session",
    "--ro-bind", "/usr", "/usr", "--symlink", "usr/bin", "/bin",
    "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib64", "/lib64",
    "--ro-bind", python_root, python_root,
    "--ro-bind", str(root), "/src", "--proc", "/proc", "--dev", "/dev",
    "--size", "1048576", "--tmpfs", "/tmp", "--chdir", "/src",
    "--clearenv", "--setenv", "PATH", "/usr/bin",
    "--setenv", "HOME", "/tmp", "--setenv", "TMPDIR", "/tmp",
    "--setenv", "OPENBLAS_NUM_THREADS", "1", "--setenv", "OMP_NUM_THREADS", "1",
    "--setenv", "MKL_NUM_THREADS", "1", "--setenv", "PYTHONDONTWRITEBYTECODE", "1",
    python_root + "/bin/python3.12", "-B", "-m",
    "research.i2_history_reachability.check_history",
]
start = time.monotonic_ns()
with (out / "stdout.jsonl").open("xb") as stdout, (out / "stderr.txt").open("xb") as stderr:
    child = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=stdout, stderr=stderr)
    _, status, usage = os.wait4(child.pid, 0)
    child.returncode = os.waitstatus_to_exitcode(status)
end = time.monotonic_ns()
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
metrics = {
    "role": role, "command": cmd, "exit": child.returncode,
    "elapsed_ns": end-start, "user_s": usage.ru_utime, "system_s": usage.ru_stime,
    "maxrss_kib": usage.ru_maxrss,
    "stdout_sha256": sha(out / "stdout.jsonl"), "stderr_sha256": sha(out / "stderr.txt"),
    "timeline_sha256": sha(root / "genesis_lite/world/timeline.py"),
    "harness_sha256": sha(study / "check_history.py"),
    "runtime": python_root + "/bin/python3.12",
}
(out / "metrics.json").write_text(json.dumps(metrics, sort_keys=True, indent=2)+"\n")
print(json.dumps(metrics, sort_keys=True))
