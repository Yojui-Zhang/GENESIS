"""EQ-D1 source-free isolated dependency/containment qualification; no project code."""
from __future__ import annotations

import ctypes
import errno
import hashlib
import importlib
import importlib.metadata
import json
import os
from pathlib import Path
import resource
import socket
import stat
import sys
import threading
import traceback

RUNTIME = Path("/opt/eq-runtime")
SITE = RUNTIME / "lib/python3.12/site-packages"
INTERPRETER = RUNTIME / "bin/python3.12"
GUARD = RUNTIME / "lib/libseccomp.so.2"
PROBE = Path("/eq/probe.py")
SCRATCH = Path("/scratch")
CGROUP_PARENT = Path("/sys/fs/cgroup")
MEMORY = 256 * 1024 * 1024
SCRATCH_BYTES = 8 * 1024 * 1024
UID = 65534
THREAD_VARIABLES = ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS",
                    "BLIS_NUM_THREADS", "VECLIB_MAXIMUM_THREADS", "NUMEXPR_NUM_THREADS")


def emit(event, **fields):
    print(json.dumps({"event": event, **fields}, sort_keys=True,
                     allow_nan=False), flush=True)


def require(value, message):
    if not value:
        raise RuntimeError(message)


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(65536), b""):
            h.update(block)
    return h.hexdigest()


def status():
    return dict(line.split(":", 1) for line in
                Path("/proc/self/status").read_text().splitlines() if ":" in line)


def number(mapping, key):
    return int(mapping[key].strip())


def verify_process(expected_filters=None):
    s = status()
    require(os.getpid() == number(s, "Pid") == number(s, "Tgid") == 1, "not PID1")
    require(os.getuid() == os.geteuid() == UID and
            os.getgid() == os.getegid() == UID and
            list(map(int, s["Uid"].split())) == [UID] * 4 and
            list(map(int, s["Gid"].split())) == [UID] * 4, "not isolated nonroot")
    for key in ("CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb"):
        require(int(s[key].strip(), 16) == 0, "nonzero " + key)
    require(number(s, "NoNewPrivs") == 1 and number(s, "Seccomp") == 2,
            "base hardening absent")
    profile = Path("/proc/self/attr/current").read_text().strip()
    require(profile and profile != "unconfined" and profile.endswith(" (enforce)"),
            "AppArmor enforcement absent")
    filters = number(s, "Seccomp_filters")
    require(filters >= 1 and (expected_filters is None or filters >= expected_filters),
            "seccomp count insufficient")
    require(number(s, "Threads") == 1 and os.sched_getaffinity(0) == {0},
            "unexpected thread or affinity")
    fdroot = Path("/proc/self/fd")
    fds = sorted(p.name for p in fdroot.iterdir() if os.path.lexists(p))
    require(set(fds) <= {"0", "1", "2"} and {"1", "2"} <= set(fds),
            "unexpected inherited file descriptor")
    return {"pid": 1, "uid": UID, "gid": UID, "cap_eff": 0,
            "no_new_privs": 1, "seccomp": 2, "seccomp_filters": filters,
            "threads": 1, "affinity": [0], "fds": fds, "apparmor": profile}


def limits():
    # The trusted launcher must establish hard limits BEFORE Python starts.
    as_limit = resource.getrlimit(resource.RLIMIT_AS)
    cpu_limit = resource.getrlimit(resource.RLIMIT_CPU)
    core_limit = resource.getrlimit(resource.RLIMIT_CORE)
    fsize_limit = resource.getrlimit(resource.RLIMIT_FSIZE)
    require(as_limit == (MEMORY, MEMORY) and cpu_limit == (120, 120),
            "required pre-Python AS/CPU limits missing")
    require(core_limit == (0, 0) and fsize_limit == (512 * 1024, 512 * 1024),
            "required pre-Python core/file limits missing")
    return {"as": list(as_limit), "cpu": list(cpu_limit),
            "core": list(core_limit), "fsize": list(fsize_limit)}


def decoded_mount_path(value):
    for escaped, plain in (("\\040", " "), ("\\011", "\t"), ("\\012", "\n"), ("\\134", "\\")):
        value = value.replace(escaped, plain)
    return Path(value)


def mounts():
    result = []
    for line in Path("/proc/self/mountinfo").read_text().splitlines():
        left, right = line.split(" - ", 1)
        a, b = left.split(), right.split()
        require(len(a) >= 6 and len(b) >= 3, "bad mountinfo")
        result.append({"root": decoded_mount_path(a[3]),
                       "point": decoded_mount_path(a[4]),
                       "flags": set(a[5].split(",")), "fs": b[0],
                       "super": set(b[2].split(","))})
    return result


def mount_at(rows, point):
    found = [m for m in rows if m["point"] == point]
    require(len(found) == 1, "required mount missing or ambiguous: " + str(point))
    return found[0]


def mount_diagnostic(m):
    # Container namespace target only, never mount source or mountinfo root.
    return {"target": str(m["point"]), "filesystem": m["fs"],
            "flags": sorted(m["flags"])}


def effective_write(path):
    require(os.access in os.supports_effective_ids, "effective access unsupported")
    return os.access(path, os.W_OK, effective_ids=True)


def simple_name(name):
    return bool(name) and name not in (".", "..") and "/" not in name


def verify_synthetic_parent(rows, parent):
    """One runc cgroup-v1 synthetic parent exception, never a real RW controller."""
    require(parent["point"] == CGROUP_PARENT, "not literal synthetic cgroup parent")
    parent_info = CGROUP_PARENT.lstat()
    parent_mode = stat.S_IMODE(parent_info.st_mode)
    supported = os.access in os.supports_effective_ids
    writable = effective_write(CGROUP_PARENT) if supported else None
    emit("synthetic_parent", **mount_diagnostic(parent),
         root_is_slash=parent["root"] == Path("/"),
         uid=parent_info.st_uid, gid=parent_info.st_gid,
         mode=oct(parent_mode), effective_write=writable)
    require(sum(m["point"] == CGROUP_PARENT for m in rows) == 1
            and parent["fs"] == "tmpfs" and parent["root"] == Path("/")
            and {"rw", "nosuid", "nodev", "noexec"} <= parent["flags"]
            and "ro" not in parent["flags"], "synthetic parent mount mismatch")
    require(stat.S_ISDIR(parent_info.st_mode) and
            parent_info.st_uid == parent_info.st_gid == 0 and parent_mode == 0o755
            and supported and writable is False, "synthetic parent writable or invalid")

    # Bound immediate enumeration. Controller internals are protected by VFS RO.
    entries = []
    with os.scandir(CGROUP_PARENT) as listed:
        for entry in listed:
            entries.append(CGROUP_PARENT / entry.name)
            if len(entries) > 64:
                emit("synthetic_entries", count_at_least=len(entries), limit=64)
                raise RuntimeError("synthetic parent entry cap")
    require(entries, "empty synthetic cgroup parent")
    entries.sort()

    direct_mounts = {}
    for m in rows:
        target = m["point"]
        if target == CGROUP_PARENT or not target.is_relative_to(CGROUP_PARENT):
            continue
        if len(target.relative_to(CGROUP_PARENT).parts) != 1 or target in direct_mounts:
            emit("synthetic_mount_conflict", **mount_diagnostic(m))
            raise RuntimeError("nested or stacked synthetic controller mount")
        direct_mounts[target] = m
        if len(direct_mounts) > 64:
            emit("synthetic_mount_cap", count_at_least=len(direct_mounts), limit=64)
            raise RuntimeError("synthetic controller mount cap")
    require(direct_mounts, "no genuine synthetic child mounts")
    controllers = set(controller_membership())
    real_dirs = {}
    aliases = []
    for entry in entries:
        info = entry.lstat()
        if stat.S_ISLNK(info.st_mode):
            aliases.append((entry, info))
            continue
        m = direct_mounts.get(entry)
        tokens = sorted(m["super"] & controllers) if m is not None else []
        writable = effective_write(entry)
        emit("synthetic_child", name=entry.name,
             kind="directory" if stat.S_ISDIR(info.st_mode) else "other",
             filesystem=m["fs"] if m is not None else None,
             flags=sorted(m["flags"]) if m is not None else [],
             controllers=tokens, effective_write=writable)
        require(stat.S_ISDIR(info.st_mode) and m is not None and m["fs"] == "cgroup"
                and "ro" in m["flags"] and tokens and not writable,
                "invalid or writable synthetic child")
        real_dirs[entry] = set(tokens)
    if set(real_dirs) != set(direct_mounts):
        for target in sorted(set(direct_mounts) - set(real_dirs)):
            emit("synthetic_unmapped_mount", **mount_diagnostic(direct_mounts[target]))
        raise RuntimeError("synthetic controller directory/mount mismatch")

    for entry, info in aliases:
        target_name = os.readlink(entry)
        relative = simple_name(target_name)
        emit("synthetic_alias", name=entry.name, kind="symlink",
             uid=info.st_uid, gid=info.st_gid,
             relative_target=target_name if relative else None)
        require(info.st_uid == info.st_gid == 0 and relative,
                "non-root or escaping synthetic alias")
        target = CGROUP_PARENT / target_name
        require(target in real_dirs and entry not in direct_mounts and
                entry.resolve(strict=True) == target,
                "dangling, chained or outside synthetic alias")
        tokens = real_dirs[target]
        names = tokens | {name.split("=", 1)[1] for name in tokens if name.startswith("name=")}
        require(entry.name in names and not effective_write(entry),
                "wrong or writable synthetic controller alias")
    return {"controller_directories": len(real_dirs), "aliases": len(aliases),
            "entries": len(entries)}


def verify_mounts(rows):
    for point in (Path("/"), RUNTIME, PROBE):
        m = mount_at(rows, point)
        require("ro" in m["flags"] and not os.access(point, os.W_OK),
                "required readonly path writable: " + str(point))
    m = mount_at(rows, SCRATCH)
    require(m["fs"] == "tmpfs" and {"rw", "nosuid", "nodev", "noexec"} <= m["flags"]
            and os.access(SCRATCH, os.W_OK), "scratch mount not isolated tmpfs")
    size = os.statvfs(SCRATCH).f_frsize * os.statvfs(SCRATCH).f_blocks
    require(0 < size <= SCRATCH_BYTES and not any(SCRATCH.iterdir()),
            "scratch size or initial contents")
    etc = {Path("/etc/hosts"), Path("/etc/hostname"), Path("/etc/resolv.conf")}
    essential = {Path("/"), RUNTIME, PROBE, SCRATCH}
    pseudo = (Path("/proc"), Path("/sys"), Path("/dev"))
    parent_rows = [m for m in rows if m["point"] == CGROUP_PARENT]
    if len(parent_rows) != 1:
        emit("cgroup_parent_count", count=len(parent_rows),
             first_rows=[mount_diagnostic(m) for m in parent_rows[:2]])
        raise RuntimeError("synthetic parent mount missing or ambiguous")
    synthetic = None
    for m in rows:
        target = m["point"]
        if target.is_relative_to(Path("/sys")) or m["fs"] in ("cgroup", "cgroup2", "sysfs"):
            if "ro" not in m["flags"]:
                emit("non_ro_sys_mount", **mount_diagnostic(m))
                require(target == CGROUP_PARENT and synthetic is None,
                        "non-synthetic sys/cgroup mount writable")
                synthetic = verify_synthetic_parent(rows, m)
        if target in essential:
            continue
        if target in etc:
            require(not os.access(target, os.W_OK), "Docker etc mount writable to owner")
            continue
        if not any(target.is_relative_to(p) for p in pseudo):
            emit("unexpected_mount", **mount_diagnostic(m))
            raise RuntimeError("unexpected mounted path")
        if target in (Path("/dev"), Path("/dev/pts"), Path("/proc")):
            require(not os.access(target, os.W_OK), "pseudo root writable")
    proc_sys = mount_at(rows, Path("/proc/sys"))
    require("ro" in proc_sys["flags"], "proc sysctl writable")
    for path in (Path("/dev/shm"), Path("/dev/mqueue")):
        require(not path.exists() or not os.access(path, os.W_OK), "writable IPC mount")
    for path in (Path("/home/es912"), Path("/home/6T_HDD"), Path("/run/docker.sock"),
                 Path("/var/run/docker.sock"), Path("/dev/dri"), Path("/dev/kfd"),
                 Path("/dev/nvidia-caps")):
        require(not os.path.lexists(path), "unexpected host/device entry")
    require(not list(Path("/dev").glob("nvidia*")), "GPU device exposed")
    # Only the loopback interface is admitted; no socket is opened here.
    net = Path("/proc/net/dev").read_text().splitlines()
    interfaces = sorted(line.split(":", 1)[0].strip() for line in net[2:] if ":" in line)
    require(interfaces == ["lo"], "unexpected network interfaces")
    return {"root_ro": True, "runtime_ro": True, "probe_ro": True,
            "scratch_bytes": size, "scratch_empty": True,
            "shm_writable": False, "mqueue_writable": False,
            "gpu_devices": 0, "interfaces": interfaces,
            "synthetic_cgroup_parent": synthetic,
            "synthetic_exception_used": synthetic is not None,
            "mounts": [{"target": str(m["point"]), "filesystem": m["fs"],
                        "flags": sorted(m["flags"])} for m in rows]}


def controller_membership():
    groups = {}
    for line in Path("/proc/self/cgroup").read_text().splitlines():
        _, controllers, member = line.split(":", 2)
        path = Path(member)
        require(path.is_absolute() and ".." not in path.parts, "invalid cgroup membership")
        for controller in controllers.split(","):
            if controller:
                require(controller not in groups, "duplicate cgroup controller")
                groups[controller] = path
    return groups


def controller_path(rows, membership, controller):
    require(controller in membership, "missing cgroup v1 " + controller)
    group = membership[controller]
    candidates = []
    for m in rows:
        if m["fs"] != "cgroup" or controller not in m["super"]:
            continue
        if group == Path("/"):
            # A private cgroup namespace exposes its own root as '/'.
            candidate = m["point"]
        elif group.is_relative_to(m["root"]):
            candidate = m["point"] / group.relative_to(m["root"])
        else:
            continue
        require("ro" in m["flags"], "cgroup mount writable")
        # Do not infer container membership from path spelling alone.
        procs = candidate / "cgroup.procs"
        if procs.is_file() and procs.read_text().split() == ["1"]:
            candidates.append(candidate)
    require(len(candidates) == 1, "cannot bind controller to sole PID1: " + controller)
    return candidates[0]


def read_int(folder, name):
    return int((folder / name).read_text().strip())


def cpu_set(text):
    result = set()
    for part in text.strip().split(","):
        require(bool(part), "empty cpuset")
        bounds = part.split("-")
        require(len(bounds) in (1, 2), "bad cpuset")
        first, last = int(bounds[0]), int(bounds[-1])
        require(0 <= first <= last <= 4096, "invalid cpuset range")
        result.update(range(first, last + 1))
    return result


def cgroup_paths(rows):
    membership = controller_membership()
    return {controller: controller_path(rows, membership, controller)
            for controller in ("memory", "pids", "cpu", "cpuacct", "cpuset")}


def cgroup_state(paths):
    mem, pids, cpu, acct, cpuset = (paths[x] for x in
                                    ("memory", "pids", "cpu", "cpuacct", "cpuset"))
    for folder in set(paths.values()):
        require((folder / "cgroup.procs").read_text().split() == ["1"],
                "cgroup no longer sole PID1")
    limit = read_int(mem, "memory.limit_in_bytes")
    memsw = read_int(mem, "memory.memsw.limit_in_bytes")
    swappiness = read_int(mem, "memory.swappiness")
    quota = read_int(cpu, "cpu.cfs_quota_us")
    period = read_int(cpu, "cpu.cfs_period_us")
    pid_max = read_int(pids, "pids.max")
    pid_current = read_int(pids, "pids.current")
    cpus = cpu_set((cpuset / "cpuset.cpus").read_text())
    require(limit == memsw == MEMORY and swappiness == 0 and pid_max == pid_current == 1
            and period > 0 and quota * 5 == period * 3 and cpus == {0},
            "cgroup limits not exact")
    pevents = {key: int(value) for key, value in
               (line.split() for line in (pids / "pids.events").read_text().splitlines())}
    return {"memory_limit": limit, "memsw_limit": memsw, "swappiness": swappiness,
            "memory_usage": read_int(mem, "memory.usage_in_bytes"),
            "memory_max_usage": read_int(mem, "memory.max_usage_in_bytes"),
            "memory_failcnt": read_int(mem, "memory.failcnt"),
            "memsw_usage": read_int(mem, "memory.memsw.usage_in_bytes"),
            "memsw_max_usage": read_int(mem, "memory.memsw.max_usage_in_bytes"),
            "memsw_failcnt": read_int(mem, "memory.memsw.failcnt"),
            "pids_max": pid_max, "pids_current": pid_current, "pids_events": pevents,
            "cpu_quota": quota, "cpu_period": period,
            "cpuacct_usage_ns": read_int(acct, "cpuacct.usage"),
            "cpuset": sorted(cpus)}


DENY_SYS = (
    "socket", "socketpair", "fork", "vfork", "clone", "clone3", "execve", "execveat",
    "shmget", "shmat", "shmdt", "shmctl",
    "semget", "semop", "semtimedop", "semctl",
    "msgget", "msgsnd", "msgrcv", "msgctl",
    "mq_open", "mq_unlink", "mq_timedsend", "mq_timedreceive", "mq_notify", "mq_getsetattr",
    "io_uring_setup", "io_uring_enter", "io_uring_register",
)


def install_guard():
    require(GUARD.is_file() and GUARD.resolve().is_relative_to(RUNTIME)
            and not os.access(GUARD, os.W_OK), "guard library not pinned readonly bundle")
    library_sha = digest(GUARD)
    lib = ctypes.CDLL(str(GUARD), use_errno=True)
    lib.seccomp_init.argtypes = [ctypes.c_uint32]
    lib.seccomp_init.restype = ctypes.c_void_p
    lib.seccomp_syscall_resolve_name.argtypes = [ctypes.c_char_p]
    lib.seccomp_syscall_resolve_name.restype = ctypes.c_int
    lib.seccomp_rule_add.argtypes = [ctypes.c_void_p, ctypes.c_uint32,
                                    ctypes.c_int, ctypes.c_uint]
    lib.seccomp_rule_add.restype = ctypes.c_int
    lib.seccomp_load.argtypes = [ctypes.c_void_p]
    lib.seccomp_load.restype = ctypes.c_int
    lib.seccomp_release.argtypes = [ctypes.c_void_p]
    lib.seccomp_release.restype = None
    # Add a narrowing filter to the already-active Docker filter.
    allow = 0x7FFF0000
    deny_errno = 0x00050000 | errno.EPERM
    ctx = lib.seccomp_init(allow)
    require(bool(ctx), "seccomp init failed")
    rules = {}
    try:
        for name in DENY_SYS:
            nr = lib.seccomp_syscall_resolve_name(name.encode("ascii"))
            require(nr >= 0, "unresolved guard syscall " + name)
            rc = lib.seccomp_rule_add(ctx, deny_errno, nr, 0)
            require(rc == 0, "guard rule failed " + name + ": " + str(rc))
            rules[name] = nr
        rc = lib.seccomp_load(ctx)
        require(rc == 0, "guard load failed: " + str(rc))
    finally:
        lib.seccomp_release(ctx)
    return {"library": str(GUARD), "sha256": library_sha,
            "default_action": "additive_allow", "denied_errno": errno.EPERM,
            "rules": rules}


def verify_denials():
    results = {}
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    except OSError as exc:
        require(exc.errno == errno.EPERM, "socket wrong denial errno")
        results["socket_errno"] = exc.errno
    else:
        sock.close()
        raise RuntimeError("socket unexpectedly allowed")
    try:
        pair = socket.socketpair()
    except OSError as exc:
        require(exc.errno == errno.EPERM, "socketpair wrong denial errno")
        results["socketpair_errno"] = exc.errno
    else:
        for sock in pair:
            sock.close()
        raise RuntimeError("socketpair unexpectedly allowed")
    # The already-proven pids=1 cgroup is independent backup protection.
    try:
        pid = os.fork()
    except OSError as exc:
        require(exc.errno == errno.EPERM, "fork wrong denial errno")
        results["fork_errno"] = exc.errno
    else:
        if pid == 0:
            os._exit(99)
        os.waitpid(pid, 0)
        raise RuntimeError("fork unexpectedly allowed")
    thread = threading.Thread(target=lambda: None)
    try:
        thread.start()
    except RuntimeError as exc:
        results["thread_denied"] = type(exc).__name__
    else:
        thread.join()
        raise RuntimeError("thread unexpectedly allowed")
    require(number(status(), "Threads") == 1, "unexpected surviving thread")
    return results


def scratch_probe():
    require(not any(SCRATCH.iterdir()), "scratch no longer empty")
    file = SCRATCH / "eq-d1-probe.tmp"
    content = b"EQ-D1"
    try:
        with file.open("xb") as out:
            out.write(content)
            out.flush()
        require(file.read_bytes() == content, "scratch write mismatch")
    finally:
        file.unlink(missing_ok=True)
    require(not any(SCRATCH.iterdir()), "scratch cleanup failed")
    return {"bytes_written": len(content), "sha256": sha_bytes(content), "empty_after": True}


def sha_bytes(content):
    return hashlib.sha256(content).hexdigest()


def package(name, expected):
    mod = importlib.import_module(name)
    path = Path(mod.__file__).resolve(strict=True)
    require(path.is_relative_to(SITE) and mod.__version__ == expected,
            "wrong package provenance " + name)
    return mod, {"name": name, "version": expected,
                 "module": str(path.relative_to(RUNTIME)), "sha256": digest(path)}


def ancillary(name, distribution, expected):
    mod = importlib.import_module(name)
    path = Path(mod.__file__).resolve(strict=True)
    dist = importlib.metadata.distribution(distribution)
    require(path.is_relative_to(SITE) and
            Path(dist.locate_file("")).resolve() == SITE and dist.version == expected,
            "wrong ancillary package provenance " + name)
    return {"name": name, "version": dist.version,
            "module": str(path.relative_to(RUNTIME)), "sha256": digest(path)}


def dependencies():
    require(SITE.is_dir() and SITE.resolve() == SITE and not os.access(SITE, os.W_OK),
            "missing/unsafe site packages")
    sys.path.insert(0, str(SITE))
    np, np_row = package("numpy", "2.1.3")
    pil, pil_row = package("PIL", "11.1.0")
    pd, pd_row = package("pydantic", "2.14.4")
    pc, pc_row = package("pydantic_core", "2.50.5")
    ancillary_rows = [
        ancillary("annotated_types", "annotated-types", "0.8.0"),
        ancillary("typing_extensions", "typing-extensions", "4.16.0"),
        ancillary("typing_inspection", "typing-inspection", "0.4.5"),
    ]
    from PIL import Image

    class Sample(pd.BaseModel):
        value: int

    require(int(np.add(np.int64(2), np.int64(3))) == 5, "NumPy scalar failed")
    require(Image.new("L", (1, 1), 42).getpixel((0, 0)) == 42, "Pillow failed")
    require(Sample(value=7).value == 7, "Pydantic value failed")
    for name in ("numpy._core._multiarray_umath", "PIL._imaging", "pydantic_core._pydantic_core"):
        module = sys.modules.get(name)
        require(module is not None and Path(module.__file__).resolve().is_relative_to(SITE),
                "native dependency provenance " + name)
    require(not any(n == "torch" or n.startswith("torch.") or n.startswith("genesis_lite")
                    for n in sys.modules), "unexpected project or torch import")
    return {"packages": [np_row, pil_row, pd_row, pc_row], "ancillary": ancillary_rows,
            "numpy_scalar": 5, "pillow_pixel": 42, "pydantic_value": 7,
            "project_imported": False, "torch_imported": False}


def main():
    require(sys.argv == [str(PROBE)] and sys.flags.isolated and sys.flags.no_site
            and sys.dont_write_bytecode and sys.flags.optimize == 0
            and sys.version_info[:3] == (3, 12, 2), "wrong interpreter flags/version")
    require(Path(sys.executable).resolve() == INTERPRETER.resolve()
            and INTERPRETER.resolve().is_relative_to(RUNTIME)
            and Path(__file__).resolve() == PROBE, "wrong frozen source/interpreter path")
    require(all(os.environ.get(key) == "1" for key in THREAD_VARIABLES)
            and os.environ.get("HOME") == str(SCRATCH)
            and os.environ.get("TMPDIR") == str(SCRATCH)
            and os.environ.get("LD_LIBRARY_PATH") == str(RUNTIME / "lib"),
            "wrong confined environment")
    process = verify_process()
    emit("process_before", **process)
    emit("limits", **limits())
    rows = mounts()
    emit("mounts", **verify_mounts(rows))
    paths = cgroup_paths(rows)
    before = cgroup_state(paths)
    emit("cgroup_before", **before)
    require(before["memory_failcnt"] == before["memsw_failcnt"] == 0,
            "initial memory fail counter nonzero")
    guard = install_guard()
    emit("guard", **guard)
    emit("process_guarded", **verify_process(process["seccomp_filters"] + 1))
    emit("denials", **verify_denials())
    emit("scratch", **scratch_probe())
    emit("dependencies", **dependencies())
    after = cgroup_state(paths)
    emit("cgroup_after", **after)
    require(after["memory_failcnt"] == before["memory_failcnt"] and
            after["memsw_failcnt"] == before["memsw_failcnt"] and
            after["memory_max_usage"] <= MEMORY and after["memsw_max_usage"] <= MEMORY
            and after["cpuacct_usage_ns"] <= 120 * 10**9
            and not any(SCRATCH.iterdir()), "memory/CPU limit or cleanup failure")
    emit("summary", result="EQ_D2_REVISED_RUNTIME_ELIGIBLE",
         process=verify_process(process["seccomp_filters"] + 1),
         source_free=True, scratch_empty=True)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        # No repr of environment or full mountinfo; record the first limited error.
        emit("failure", exception=type(exc).__name__, message=str(exc)[:512],
             location=traceback.extract_tb(exc.__traceback__)[-1].name)
        raise SystemExit(1)
