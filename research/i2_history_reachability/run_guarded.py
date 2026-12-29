"""Trusted stdlib entry under bwrap pre-exec filter; no source import pre-guard."""
from contextlib import redirect_stdout
from hashlib import sha256
from pathlib import Path
import errno
import os
import resource
import runpy
import socket
import stat
import sys
import sysconfig

root = Path("/src")
study = root / "research/i2_history_reachability"
runtime = Path("/opt/codex/runtimes/codex-primary-runtime/dependencies/python")
assert __debug__ and sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode
assert sys.version_info[:3] == (3, 12, 16)
assert len(sys.argv) == 2
assert os.sched_getaffinity(0) == {0}
assert resource.getrlimit(resource.RLIMIT_CPU) == (60,)*2
assert not any(name in sys.modules for name in ("site", "pydantic", "numpy", "torch", "genesis_lite"))
assert not any(key.startswith("LD_") or key in ("DISPLAY", "WAYLAND_DISPLAY") for key in os.environ)
assert os.statvfs(root).f_flag & os.ST_RDONLY
assert not Path("/workspace/scratch").exists()
# Ignore only listdir's already-closed own directory fd; reject every live
# inherited FD beyond stdin/stdout/stderr, including unconsumed BPF fd.
for value in os.listdir("/proc/self/fd"):
    fd = int(value)
    if fd <= 2:
        continue
    try:
        os.fstat(fd)
    except OSError as exc:
        assert exc.errno == errno.EBADF
    else:
        raise AssertionError("unexpected inherited fd")
assert stat.S_ISCHR(os.fstat(0).st_mode)
assert all(stat.S_ISREG(os.fstat(fd).st_mode) for fd in (1, 2))
assert Path("/proc/self/fd/0").resolve() == Path("/dev/null")
# These probes occur BEFORE the Python guard installs its additional filter.
# No bind/connect/send, and any unexpected socket creation fails closed.
for family in (socket.AF_INET, socket.AF_UNIX, socket.AF_INET6):
    try:
        with socket.socket(family, socket.SOCK_STREAM):
            raise AssertionError("pre-exec socket unexpectedly permitted")
    except PermissionError as exc:
        assert exc.errno == errno.EPERM
try:
    a, b = socket.socketpair()
except PermissionError as exc:
    assert exc.errno == errno.EPERM
else:
    a.close()
    b.close()
    raise AssertionError("pre-exec socketpair unexpectedly permitted")
print("PREEXEC: socket/socketpair denied before Python boundary; no inherited fd", file=sys.stderr, flush=True)


def check(path, expected):
    assert path.is_file() and not path.is_symlink()
    assert sha256(path.read_bytes()).hexdigest() == expected


check(root / "genesis_lite/world/timeline.py", sys.argv[1])
check(study / "check_history.py", "921c2e6fa66c0b1107ae870fedffa6fdc52d7442bf82d4c4d3115be9c5c1635a")
check(study / "guard_f2.py", "6a8d8a6bf6a42c7deb9d69deaea82438409aac2152654c51bcdf6b15374c82e1")
guard = runpy.run_path(str(study / "guard_f2.py"), run_name="guard_f2")
with redirect_stdout(sys.stderr):
    guard["boundary"]()  # original pinned F2 boundary, not its main
assert __debug__ and os.sched_getaffinity(0) == {0}
# No site.main, sitecustomize or .pth execution. Add only existing pinned
# runtime dependency directories after both filters and before fixture imports.
for key in ("purelib", "platlib"):
    deps = Path(sysconfig.get_path(key)).resolve()
    assert deps.is_relative_to(runtime.resolve()) and deps.is_dir()
    if str(deps) not in sys.path:
        sys.path.append(str(deps))
sys.path.insert(0, str(root))
sys.argv = [str(study / "check_history.py")]
runpy.run_path(str(study / "check_history.py"), run_name="__main__")
