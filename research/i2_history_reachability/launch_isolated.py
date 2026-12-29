"""One separately approved isolation correction; preserve the first failed role."""
import ctypes
import errno
import hashlib
import json
import os
from pathlib import Path
import resource
import subprocess
import sys
import time

root = Path(__file__).resolve().parents[2]
study = root / "research/i2_history_reachability"
runtime = "/opt/codex/runtimes/codex-primary-runtime/dependencies/python"
BASELINE = "a2a4b3bc6a832fde56f18e306413a28665724661523ba1658c099781d9985570"
HARNESS = "921c2e6fa66c0b1107ae870fedffa6fdc52d7442bf82d4c4d3115be9c5c1635a"
GUARD = "6a8d8a6bf6a42c7deb9d69deaea82438409aac2152654c51bcdf6b15374c82e1"
DENY = (b"socket", b"socketpair", b"io_uring_setup")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def export_filter(fd):
    # Installed libseccomp emits classic seccomp BPF for bwrap's --seccomp.
    # No project imports; apply in bwrap before trusted interpreter startup.
    sec = ctypes.CDLL("libseccomp.so.2")
    sec.seccomp_init.argtypes = [ctypes.c_uint32]
    sec.seccomp_init.restype = ctypes.c_void_p
    sec.seccomp_syscall_resolve_name.argtypes = [ctypes.c_char_p]
    sec.seccomp_syscall_resolve_name.restype = ctypes.c_int
    sec.seccomp_rule_add.argtypes = [ctypes.c_void_p, ctypes.c_uint32,
                                    ctypes.c_int, ctypes.c_uint]
    sec.seccomp_rule_add.restype = ctypes.c_int
    sec.seccomp_export_bpf.argtypes = [ctypes.c_void_p, ctypes.c_int]
    sec.seccomp_export_bpf.restype = ctypes.c_int
    sec.seccomp_release.argtypes = [ctypes.c_void_p]
    sec.seccomp_release.restype = None
    ctx = sec.seccomp_init(0x7fff0000)  # ALLOW; no socket/pair/io_uring
    if not ctx:
        raise RuntimeError("seccomp_init failed")
    try:
        for name in DENY:
            nr = sec.seccomp_syscall_resolve_name(name)
            if nr < 0 or sec.seccomp_rule_add(ctx, 0x00050000 | errno.EPERM,
                                              nr, 0) != 0:
                raise RuntimeError("pre-exec seccomp rule failed: " + name.decode())
        if sec.seccomp_export_bpf(ctx, fd) != 0:
            raise RuntimeError("seccomp_export_bpf failed")
    finally:
        sec.seccomp_release(ctx)
    size = os.fstat(fd).st_size
    if not 0 < size <= 32768 or size % 8:
        raise RuntimeError("invalid exported BPF size")
    os.lseek(fd, 0, os.SEEK_SET)


def main():
    if len(sys.argv) != 3 or sys.argv[1] not in ("baseline-env-correction", "candidate"):
        raise SystemExit("role and reviewed timeline SHA required")
    role, expected = sys.argv[1:]
    if len(expected) != 64 or any(c not in "0123456789abcdef" for c in expected):
        raise SystemExit("invalid reviewed timeline SHA")
    if role == "baseline-env-correction" and expected != BASELINE:
        raise SystemExit("baseline timeline pin changed")
    if role == "candidate" and expected == BASELINE:
        raise SystemExit("candidate still baseline")
    source = root / "genesis_lite/world/timeline.py"
    harness = study / "check_history.py"
    guard = study / "guard_f2.py"
    if sha(source) != expected or sha(harness) != HARNESS or sha(guard) != GUARD:
        raise SystemExit("frozen source pin mismatch")
    out = study / "originals" / role
    out.mkdir(parents=True, exist_ok=False)  # no repeat/overwrite
    start = time.monotonic_ns()
    parent_start = resource.getrusage(resource.RUSAGE_SELF)
    child = None
    preparation_error = None
    cmd = []
    usage = None
    # Save BPF bytes as an original; bwrap receives exactly this open fd.
    filter_path = out / "preexec.bpf"
    with filter_path.open("xb+") as bpf, (out / "stdout.jsonl").open("xb") as stdout, (out / "stderr.txt").open("xb") as stderr:
        try:
            export_filter(bpf.fileno())
            os.fsync(bpf.fileno())
            cmd = [
                "/usr/bin/timeout", "--signal=TERM", "--kill-after=1s", "60s",
                "/usr/bin/taskset", "-c", "0",
                "/usr/bin/bwrap", "--unshare-pid", "--die-with-parent", "--new-session",
                "--seccomp", str(bpf.fileno()),
                "--ro-bind", "/usr", "/usr", "--symlink", "usr/bin", "/bin",
                "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib64", "/lib64",
                "--ro-bind", "/etc/ld.so.cache", "/etc/ld.so.cache",
                "--ro-bind", runtime, runtime,
                "--ro-bind", str(root), "/src", "--proc", "/proc", "--dev", "/dev",
                "--size", "1048576", "--tmpfs", "/tmp", "--chdir", "/src",
                "--clearenv", "--setenv", "PATH", "/usr/bin",
                "--setenv", "HOME", "/tmp", "--setenv", "TMPDIR", "/tmp",
                "--setenv", "OPENBLAS_NUM_THREADS", "1", "--setenv", "OMP_NUM_THREADS", "1",
                "--setenv", "MKL_NUM_THREADS", "1", "--setenv", "NUMEXPR_NUM_THREADS", "1",
                "/usr/bin/prlimit", "--as=536870912:536870912", "--cpu=60:60",
                "--nproc=0:0", "--fsize=524288:524288", "--core=0:0", "--",
                runtime + "/bin/python3.12", "-I", "-S", "-B",
                "/src/research/i2_history_reachability/run_guarded.py", expected,
            ]
            child = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=stdout,
                                     stderr=stderr, close_fds=True, pass_fds=(bpf.fileno(),))
            _, status, usage = os.wait4(child.pid, 0)
            child.returncode = os.waitstatus_to_exitcode(status)
        except Exception as exc:
            preparation_error = type(exc).__name__ + ": " + str(exc)
            stderr.write(("LAUNCH_FAILURE: " + preparation_error + "\n").encode())
    end = time.monotonic_ns()
    parent_end = resource.getrusage(resource.RUSAGE_SELF)
    metrics = {
        "role": role, "command": cmd,
        "exit": child.returncode if child is not None and usage is not None else 125,
        "preparation_error": preparation_error,
        "elapsed_ns": end-start,
        "user_s": usage.ru_utime if usage is not None else None,
        "system_s": usage.ru_stime if usage is not None else None,
        "maxrss_kib": usage.ru_maxrss if usage is not None else None,
        "parent_user_s": parent_end.ru_utime-parent_start.ru_utime,
        "parent_system_s": parent_end.ru_stime-parent_start.ru_stime,
        "parent_maxrss_kib": parent_end.ru_maxrss,
        "preexec_denied": [name.decode() for name in DENY],
        "preexec_bpf_sha256": sha(filter_path),
        "stdout_sha256": sha(out / "stdout.jsonl"),
        "stderr_sha256": sha(out / "stderr.txt"),
        "timeline_sha256": sha(source), "harness_sha256": sha(harness),
        "guard_sha256": sha(guard), "runtime": runtime + "/bin/python3.12",
    }
    with (out / "metrics.json").open("x") as record:
        record.write(json.dumps(metrics, sort_keys=True, indent=2) + "\n")
    print(json.dumps(metrics, sort_keys=True), flush=True)
    return metrics["exit"] if 0 <= metrics["exit"] <= 255 else 125


if __name__ == "__main__":
    sys.exit(main())
