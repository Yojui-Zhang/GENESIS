"""R5c: read-only, process-visible Linux CPU and RAM limits; no reservations."""
import json
import os
import re
import sys
from fractions import Fraction

_SCHEMA = "r5c.resource_probe.v1"
_FILES = ("cpu.max", "memory.max", "memory.current")
_PROC = {"membership": ("self/cgroup", 65536), "mounts": ("self/mountinfo", 2097152),
         "mem": ("meminfo", 65536)}
_ESCAPE = {"040": " ", "011": "\t", "012": "\n", "134": "\\"}


class _Problem(Exception):
    """Fixed public reason only."""


class _System:
    linux = sys.platform.startswith("linux")

    @staticmethod
    def affinity():
        return len(os.sched_getaffinity(0))

    @staticmethod
    def _read(fd, limit):
        with os.fdopen(fd, "rb") as f:
            # procfs files may have st_size zero. Limit actual bytes read.
            raw = f.read(limit + 1)
        if len(raw) > limit:
            raise _Problem("read_limit")
        return raw.decode("utf-8")

    def proc(self, name):
        tail, limit = _PROC[name]
        return self._read(os.open("/proc/" + tail, os.O_RDONLY | os.O_CLOEXEC |
                                  os.O_NOFOLLOW), limit)

    def control(self, path, name):
        if name not in _FILES:
            raise AssertionError("non-control field")
        # Follow directory components by fd, never a symlink. Do not list directories.
        flags = os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW | os.O_DIRECTORY
        d = os.open("/", flags)
        try:
            for part in path:
                nxt = os.open(part, flags, dir_fd=d)
                os.close(d)
                d = nxt
            fd = os.open(name, os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW |
                         os.O_NONBLOCK, dir_fd=d)
            return self._read(fd, 256)
        finally:
            os.close(d)


def _value(call, *args):
    try:
        return call(*args), None
    except PermissionError:
        return None, "read_denied"
    except (FileNotFoundError, NotADirectoryError, AttributeError, NotImplementedError):
        return None, "unavailable"
    except (OSError, UnicodeError):
        return None, "read_error"
    except _Problem as exc:
        return None, exc.args[0]


def _num(s, positive=False):
    if not re.fullmatch(r"[0-9]{1,20}", s):
        raise _Problem("malformed")
    n = int(s)
    if positive and n == 0:
        raise _Problem("malformed")
    return n


def _components(path):
    if path == "/":
        return ()
    if not path.startswith("/") or "\x00" in path:
        raise _Problem("unsafe_path")
    p = tuple(path[1:].split("/"))
    if len(p) > 64 or any(x in ("", ".", "..") for x in p):
        raise _Problem("unsafe_path")
    return p


def _mount_path(s):
    if re.search(r"\\(?!040|011|012|134)", s):
        raise _Problem("malformed")
    return _components(re.sub(r"\\(040|011|012|134)", lambda m: _ESCAPE[m[1]], s))


def _topology(reader):
    data = reader.proc("membership")
    members, legacy = [], set()
    for line in data.splitlines():
        fields = line.split(":", 2)
        if len(fields) != 3:
            raise _Problem("malformed")
        h, ctrls, path = fields
        if h == "0" and not ctrls:
            members.append(_components(path))
        elif re.fullmatch(r"[1-9][0-9]*", h) and ctrls:
            names = ctrls.split(",")
            if not all(re.fullmatch(r"(?:name=)?[A-Za-z0-9_.-]+", n) for n in names):
                raise _Problem("malformed")
            legacy.update(names)
        else:
            raise _Problem("malformed")
    if not members:
        raise _Problem("v2_unavailable")
    if len(members) != 1:
        raise _Problem("ambiguous_mapping")
    member = members[0]
    mounts, matches = [], []
    for line in reader.proc("mounts").splitlines():
        left, sep, right = line.partition(" - ")
        fields, tail = left.split(" "), right.split(" ")
        if not sep or len(fields) < 6 or len(tail) < 3:
            raise _Problem("malformed")
        point = _mount_path(fields[4])
        index = len(mounts)
        mounts.append(point)
        if tail[0] == "cgroup2":
            root = _mount_path(fields[3])
            if member[:len(root)] == root:
                matches.append((index, point, member[len(root):]))
    if not matches:
        raise _Problem("unmapped")
    if len(matches) != 1:
        raise _Problem("ambiguous_mapping")
    index, point, suffix = matches[0]
    levels = [point + suffix[:n] for n in range(len(suffix), -1, -1)]
    # A stacked mount or a bind over a queried control file may hide cgroupfs.
    # Reject rather than accidentally read unrelated data through that mount.
    blocked = set()
    targets = [(level, field, level + (field,)) for level in levels for field in _FILES]
    for i, other in enumerate(mounts):
        if i != index and other[:len(point)] == point:
            blocked.update((level, field) for level, field, target in targets
                           if target[:len(other)] == other)
    return levels, legacy, blocked


def _affinity(reader):
    n = reader.affinity()
    if type(n) is not int or n < 1:
        raise _Problem("malformed")
    return n


def _proc_memory(reader):
    field = [s for s in reader.proc("mem").splitlines() if s.startswith("MemAvailable:")]
    if not field:
        raise _Problem("unavailable")
    match = re.fullmatch(r"MemAvailable:[ \t]+([0-9]{1,20})[ \t]+kB[ \t]*", field[0])
    if len(field) != 1 or match is None:
        raise _Problem("malformed")
    return int(match[1]) * 1024


def _quota(reader, level):
    f = reader.control(level, "cpu.max").split()
    if len(f) != 2:
        raise _Problem("malformed")
    period = _num(f[1], positive=True)
    return None if f[0] == "max" else Fraction(_num(f[0], positive=True), period)


def _memory(reader, level):
    lim = reader.control(level, "memory.max").strip()
    cap = None if lim == "max" else _num(lim)
    used = _num(reader.control(level, "memory.current").strip())
    return None if cap is None else max(0, cap-used)


def _scan(reader, levels, func, excluded):
    result, problem = [], None
    for level in levels:
        if level in excluded:
            problem = problem or "ambiguous_mapping"
            continue
        value, err = _value(func, reader, level)
        if err:
            problem = problem or err
        elif value is not None:
            result.append(value)
    return result, problem


def _state(issue, known, finite):
    if issue:
        return ("partial" if known else "unknown"), issue
    return "observed", ("finite_visible_limit" if finite else "no_finite_visible_limit")


def _snapshot(reader):
    """Internal injectable boundary; fixtures supply inputs, not oracle answers."""
    if reader.linux:
        affinity, ae = _value(_affinity, reader)
        proc, pe = _value(_proc_memory, reader)
        tree, err = _value(_topology, reader)
    else:
        affinity = proc = tree = None
        ae = pe = err = "unsupported_os"
    levels, legacy, blocked = tree if tree is not None else ([], set(), set())
    # If that controller lives in an unmeasured v1 hierarchy, keep independent
    # dimensions, but do not interpret the v2 quota as the whole constraint.
    ce = "hybrid_unverified" if "cpu" in legacy else err
    me = "hybrid_unverified" if "memory" in legacy else err
    quotas, qe = _scan(reader, [] if ce else levels, _quota,
                       {lv for lv, name in blocked if name == "cpu.max"})
    rooms, re_err = _scan(reader, [] if me else levels, _memory,
                          {lv for lv, name in blocked if name.startswith("memory.")})
    ci, mi = ce or qe or ae, me or re_err or pe
    bounds = quotas + ([Fraction(affinity)] if affinity is not None else [])
    cpu = min(bounds, default=None)
    ram = min(rooms, default=None)
    cs, cr = _state(ci, cpu is not None, bool(quotas))
    ms, mr = _state(mi, proc is not None or ram is not None, bool(rooms))
    return {"schema": _SCHEMA, "scope": "visible_only",
            "cpu": {"status": cs, "reason": cr, "affinity_count": affinity,
                    "visible_capacity_num": cpu.numerator if cpu is not None else None,
                    "visible_capacity_den": cpu.denominator if cpu is not None else None},
            "ram": {"status": ms, "reason": mr, "proc_available_bytes": proc,
                    "visible_headroom_bytes": ram,
                    "advisory_bytes": (min([proc] + rooms) if mi is None else None)}}


def main(argv=None, reader=None):
    if argv is None:
        argv = sys.argv[1:]
    if argv:
        print("resource_probe takes no arguments", file=sys.stderr)
        return 2
    print(json.dumps(_snapshot(_System() if reader is None else reader),
                     allow_nan=False, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
