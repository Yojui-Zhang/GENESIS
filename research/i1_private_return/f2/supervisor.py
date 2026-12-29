"""F2 host-only exact source staging, bounded pipe capture and trusted handoff."""
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import selectors
import stat
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
E123 = "2911d7397f338639f18eeb0fe9bf3d5ce64cc4dc"
MAIN = "457beea838c33975fde96de752dfb9693c8d16e6"
STAGE = "research/rd01/deadline_local_recheck"
OLD_MANIFEST = STAGE + "/SOURCE_SHA256"
OLD_SHA = "f9a70e7a781cadff06a840c5b0d4f80bae788ce5d1597a85ea6c92eb601e8fe2"
GUARD = "research/i1_cloud_integration_review/run_passive_check.py"
GUARD_SHA = "6a8d8a6bf6a42c7deb9d69deaea82438409aac2152654c51bcdf6b15374c82e1"
F2 = "research/i1_private_return/f2/"
RUNTIME = Path("/opt/codex/runtimes/codex-primary-runtime/dependencies/python")
PYTHON = RUNTIME / "bin/python3.12"
ROLE_CAP = 450000
ROW_CAP = 8192
ROLE_ALLOC = 462848
SHARED = 65536
TOTAL = 1048576
TMP_CAP = 256 * 1024 * 1024
CP_CAP = 32768


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def blob(rev, name):
    return subprocess.check_output(["git", "-C", str(REPO), "show", rev + ":" + name])


def read_manifest(raw):
    rows = {}
    for line in raw.decode("ascii").splitlines():
        h, p = line.split("  ")
        need(re.fullmatch("[0-9a-f]{64}", h) and p not in rows and
             not Path(p).is_absolute() and all(x not in ("..", ".") for x in p.split("/")),
             "manifest path or digest")
        rows[p] = h
    return rows


def write_once(path, raw):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with path.open("xb") as f:
        f.write(raw)
        f.flush()
        os.fsync(f.fileno())


def exact_directory(path):
    need(path.is_dir() and not path.is_symlink() and path.stat().st_uid == os.getuid()
         and stat.S_IMODE(path.stat().st_mode) == 0o700, "private directory required")
    return path.resolve()


def stage_bytes(freeze):
    need(re.fullmatch("[0-9a-f]{40}", freeze), "freeze")
    for name in ("supervisor.py", "launch.sh", "compare.py"):
        need((HERE / name).read_bytes() == blob(freeze, F2 + name), "unfrozen host source")
    manifest = blob(E123, OLD_MANIFEST)
    need(sha(manifest) == OLD_SHA, "E123 manifest pin")
    old = read_manifest(manifest)
    core = {n for n in old if n.startswith("genesis_lite/") and n.endswith(".py")}
    required = core | {"genesis_lite/world/editor.html", GUARD} | {
        STAGE + "/" + n for n in ("PREREG.md", "SOURCE_ADMISSION.md",
                                  "STATIC_BUDGET.md", "experiment.py", "run.py", "run_batch.sh")}
    need(len(core) == 115 and len(old) == 123 and set(old) == required
         and old[GUARD] == GUARD_SHA, "exact E123 whitelist")
    src = {name: blob(E123, name) for name in old}
    need(all(sha(src[n]) == h for n, h in old.items()), "old source SHA")
    src[OLD_MANIFEST] = manifest
    src["codec.py"] = blob(MAIN, "research/i1_cut/codec.py")
    src["worker.py"] = blob(freeze, F2 + "worker.py")
    src["F2_SHA256"] = "".join(f"{sha(v)}  {n}\n" for n, v in sorted(src.items())).encode("ascii")
    return src, blob(MAIN, "research/i1_cut/prefix.py")


def inventory(root):
    full = set()
    for p in root.rglob("*"):
        need(not p.is_symlink(), "unexpected symlink")
        if not p.is_dir():
            need(p.is_file(), "unexpected special file")
            full.add(str(p.relative_to(root)))
    return full


def sizes(root):
    logical = root.stat().st_size
    allocation = root.stat().st_blocks * 512
    for p in root.rglob("*"):
        s = p.lstat()
        logical += s.st_size
        allocation += s.st_blocks * 512
    return logical, allocation


def size(root):
    return max(sizes(root))


def shared_size(out):
    counts = list(sizes(out))
    for role in ("mother", "restore"):
        if (out / role).is_dir():
            for i, n in enumerate(sizes(out / role)):
                counts[i] -= n
    return max(counts)


def prepare(tmp, freeze):
    need(not list(tmp.iterdir()), "staging directory not empty")
    src, prefix = stage_bytes(freeze)
    for name, data in src.items():
        write_once(tmp / "src" / name, data)
    write_once(tmp / "verifier/prefix.py", prefix)
    write_once(tmp / "freeze", (freeze + "\n").encode("ascii"))
    need(size(tmp) <= TMP_CAP, "staging size")


def verify_stage(tmp, freeze):
    # Verify all staged bytes and host source against the recorded final freeze.
    src, prefix = stage_bytes(freeze)
    need(inventory(tmp) == {"src/" + n for n in src} | {"verifier/prefix.py", "freeze"},
         "staging whitelist")
    need((tmp / "freeze").read_bytes() == (freeze + "\n").encode("ascii")
         and (tmp / "verifier/prefix.py").read_bytes() == prefix
         and all((tmp / "src" / n).read_bytes() == raw for n, raw in src.items()),
         "staging byte mismatch")
    need(size(tmp) <= TMP_CAP and PYTHON.is_file(), "runtime/staging bound")


class Capture:
    """Drain both pipes without deadlock, preserve original bytes before parsing."""
    def __init__(self, cmd, dest, cap):
        self.dest = dest
        dest.mkdir(mode=0o700)
        self.cap = cap
        self.count = 0
        self.closed = False
        self.buf = bytearray()
        self.lines = []
        self.stderr_line = 0
        self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.PIPE, env={}, bufsize=0)
        self.sel = selectors.DefaultSelector()
        self.out = (dest / "stdout.log").open("xb")
        self.err = (dest / "stderr.log").open("xb")
        self.sel.register(self.proc.stdout, selectors.EVENT_READ, False)
        self.sel.register(self.proc.stderr, selectors.EVENT_READ, True)

    def pump(self):
        events = self.sel.select()
        for key, _ in events:
            data = os.read(key.fileobj.fileno(), 8192)
            if not data:
                self.sel.unregister(key.fileobj)
                continue
            # Preserve bounded partial output on a cap failure; never accept it.
            room = self.cap - self.count
            sink = self.err if key.data else self.out
            sink.write(data[:room])
            sink.flush()
            self.count += min(len(data), room)
            need(len(data) <= room, "capture cap")
            if key.data:
                for b in data:
                    self.stderr_line += 1
                    need(self.stderr_line <= ROW_CAP, "stderr row cap")
                    if b == 10:
                        self.stderr_line = 0
            else:
                self.buf.extend(data)
                while (end := self.buf.find(b"\n")) >= 0:
                    need(end + 1 <= ROW_CAP, "stdout row cap")
                    self.lines.append(bytes(self.buf[:end + 1]))
                    del self.buf[:end + 1]
                need(len(self.buf) < ROW_CAP, "unterminated oversized row")

    def line(self):
        while not self.lines and self.sel.get_map():
            self.pump()
        need(bool(self.lines), "missing output line")
        return self.lines.pop(0)

    def send(self, message):
        self.proc.stdin.write(message)
        self.proc.stdin.flush()

    def finish(self):
        if not self.proc.stdin.closed:
            self.proc.stdin.close()
        while self.sel.get_map():
            self.pump()
        need(not self.buf and self.stderr_line == 0, "partial final line")
        code = self.proc.wait()
        need(code == 0, f"worker exit {code}")
        self.close()
        return code

    def close(self):
        if self.closed:
            return
        self.closed = True
        self.sel.close()
        for f in (self.proc.stdin, self.proc.stdout, self.proc.stderr, self.out, self.err):
            f.close()

    def abort(self):
        if self.closed:
            return
        if self.proc.poll() is None:
            self.proc.kill()
        self.proc.wait()
        # Collect any output already in the pipes, retaining the original cap.
        try:
            while self.sel.get_map():
                self.pump()
        except ValueError:
            pass
        self.close()


def command(tmp, role, /):
    mounts = []
    if role != "mother":
        mounts = ["--ro-bind", str(tmp / "cut"), "/cut",
                  "--ro-bind", str(tmp / "pins"), "/pins"]
    if role == "verifier":
        mounts += ["--ro-bind", str(tmp / "prefix"), "/prefix",
                   "--ro-bind", str(tmp / "verifier"), "/verifier"]
    return ["/usr/bin/bwrap", "--unshare-pid", "--die-with-parent", "--clearenv",
            "--ro-bind", "/usr", "/usr", "--symlink", "usr/lib", "/lib",
            "--symlink", "usr/lib64", "/lib64",
            "--ro-bind", "/etc/ld.so.cache", "/etc/ld.so.cache",
            "--ro-bind", str(RUNTIME), str(RUNTIME),
            "--ro-bind", str(tmp / "src"), "/src", *mounts,
            "--dev", "/dev", "--proc", "/proc", "--chdir", "/src",
            "--setenv", "OPENBLAS_NUM_THREADS", "1", "--setenv", "OMP_NUM_THREADS", "1",
            "--setenv", "MKL_NUM_THREADS", "1", "--setenv", "NUMEXPR_NUM_THREADS", "1",
            "/usr/bin/taskset", "-c", "0", "/usr/bin/prlimit",
            "--as=536870912:536870912", "--nproc=0:0", "--core=0:0",
            "--fsize=524288:524288", "--", str(PYTHON), "-I", "-B", "/src/worker.py", role]


def step_output(worker):
    rows = bytearray()
    for _ in range(4):
        line = worker.line()
        need(line.startswith(b"{"), "missing suffix raw row")
        rows.extend(line)
    line = worker.line()
    need(line.startswith(b"@STATE "), "missing suffix state")
    rows.extend(line)
    return bytes(rows)


def final_step(worker):
    rows = step_output(worker)
    line = worker.line()
    need(line == b"@DONE 2\n", "bad suffix completion")
    worker.finish()
    need(not worker.lines, "unexpected output after done")
    return rows + line


def run(tmp, out, freeze):
    need(not list(out.iterdir()) and not out.is_relative_to(tmp)
         and not out.is_relative_to(REPO) and not tmp.is_relative_to(REPO),
         "empty independent output/staging required")
    verify_stage(tmp, freeze)
    sys.path.insert(0, str(HERE))
    from compare import validate_prefix, compare_step, compare
    # All source material exists outside archived captured output; prefix is temporary.
    write_once(out / "F2_SHA256", (tmp / "src/F2_SHA256").read_bytes())
    notes = (out / "execution.txt").open("x")
    live = []
    metrics = {}
    def note(msg):
        notes.write(f"{time.monotonic_ns()} {msg}\n")
        notes.flush()
    def role(name, cap):
        # Reserve the *full* two-role bound, not merely the currently emitted
        # prefix while the mother is blocked awaiting GO/GO2.
        need(shared_size(out) <= SHARED and 2 * ROLE_ALLOC + SHARED <= TOTAL,
             "budget before role")
        note(name + " launch")
        w = Capture(command(tmp, name), out / name, cap)
        live.append(w)
        return w
    def done(w, name):
        live.remove(w)
        need(size(w.dest) <= (ROLE_ALLOC if name != "verifier" else 16384), "role allocation")
        need(size(out) <= TOTAL, "archive allocation")
        stderr = (w.dest / "stderr.log").read_bytes().splitlines(keepends=True)
        need(len(stderr) == 2 and stderr[0] ==
             b"BOUNDARY: one CPU; AS 512MiB; FSIZE 512KiB; NPROC 0; no dump; socket denied; source RO\n",
             "missing exact guard diagnostic")
        match = re.fullmatch(rb"METRICS cpu_s=([0-9]+\.[0-9]{9}) peak_rss_kib=([0-9]+) elapsed_s=([0-9]+\.[0-9]{9})\n",
                             stderr[1])
        need(match, "missing role metrics")
        cpu, rss, elapsed = match.groups()
        metrics[name] = (float(cpu), int(rss), float(elapsed))
        need(0 < int(rss) <= 524288 and float(cpu) <= 24 and float(elapsed) <= 24,
             "worker resource metric")
        need(sum(m[1] for m in metrics.values()) <= 1048576, "aggregate worker peak RSS bound")
        note(f"{name} exit=0 bytes={w.count} metrics={metrics[name]}")
    try:
        note(f"single F2 attempt; freeze={freeze}; no retry")
        m = role("mother", ROLE_CAP)
        prefix = bytearray()
        while True:
            line = m.line()
            if line.startswith(b"@CUT_READY "):
                match = re.fullmatch(rb"@CUT_READY ([0-9]+) ([0-9]+)\n", line)
                need(match, "cut ready")
                t, count = map(int, match.groups())
                break
            need(line.startswith(b"{"), "unexpected prefix output")
            prefix.extend(line)
        prefix = bytes(prefix)
        need(0 < t <= 13 and count == len(prefix), "cut charge")
        validate_prefix(prefix, t, count)
        ps = sha(prefix)
        m.send(f"PIN {ps} {count}\n".encode("ascii"))
        chunks = bytearray()
        while True:
            line = m.line()
            if line.startswith(b"@CP_END "):
                match = re.fullmatch(rb"@CP_END ([0-9a-f]{64}) ([0-9]+)\n", line)
                need(match, "cut EOF")
                cs, cp_len = match.groups()
                break
            need(line.startswith(b"@CP "), "cut chunk")
            chunks.extend(line[4:-1])
            need(len(chunks) <= (CP_CAP + 2) // 3 * 4, "encoded cut cap")
        cut = base64.b64decode(chunks, validate=True)
        need(0 < len(cut) <= CP_CAP and len(cut) == int(cp_len)
             and sha(cut).encode("ascii") == cs, "cut integrity")
        pins = cs + b" " + ps.encode("ascii") + b"\n"
        for name, raw in (("cut", cut), ("pins", pins)):
            write_once(tmp / name, raw)
            write_once(out / name, raw)
        write_once(tmp / "prefix", prefix)
        need(size(tmp) <= TMP_CAP, "temporary size")
        v = role("verifier", 4096)
        need(v.line() == f"@VERIFIED {t} {count}\n".encode("ascii"), "verifier refused")
        v.finish()
        need(not v.lines, "unexpected verifier output")
        done(v, "verifier")
        (tmp / "prefix").unlink()  # no prefix mount or readable prefix in restored worker
        need(shared_size(out) <= SHARED, "shared archive allocation")
        note(f"verified cut t={t} prefix={ps} cp={cs.decode()} metered={count}")
        m.send(b"GO\n")
        direct_first = step_output(m)
        need(not m.lines and not m.buf, "mother advanced before GO2")
        r = role("restore", ROLE_CAP)
        restore_first = step_output(r)
        need(not r.lines and not r.buf, "restore advanced before GO2")
        compare_step(prefix, direct_first, restore_first)
        note("first suffix exact match; admit GO2")
        m.send(b"GO2\n")
        direct = direct_first + final_step(m)
        done(m, "mother")
        r.send(b"GO2\n")
        restored = restore_first + final_step(r)
        done(r, "restore")
        need(t + 2 <= 16 and t + 4 <= 18, "native step cap")
        result = compare(prefix, direct, restored)
        write_once(out / "result.json", (json.dumps(result, sort_keys=True) + "\n").encode())
        need(shared_size(out) <= SHARED,
             "final shared archive allocation")
        need(size(out) <= TOTAL and size(tmp) <= TMP_CAP, "final archive/temp cap")
        note("COMPLETE; pending external raw audit")
    except BaseException as exc:
        note(f"STOP {type(exc).__name__}: {str(exc)[:200]}")
        raise
    finally:
        for w in live:
            w.abort()
        notes.close()


if __name__ == "__main__":
    os.umask(0o077)
    if sys.argv[1] == "prepare" and len(sys.argv) == 4:
        prepare(exact_directory(Path(sys.argv[2])), sys.argv[3])
    elif sys.argv[1] == "run" and len(sys.argv) == 5:
        run(exact_directory(Path(sys.argv[2])), exact_directory(Path(sys.argv[3])), sys.argv[4])
    else:
        raise SystemExit("prepare TMP FREEZE | run TMP OUT FREEZE")
