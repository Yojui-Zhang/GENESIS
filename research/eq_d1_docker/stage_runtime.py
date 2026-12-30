"""EQ-D1 offline curated runtime staging. Source-only until separately frozen/authorized."""
from __future__ import annotations

import email.parser
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys

CAP = 512 * 1024 * 1024
BASE = Path("/home/es912/miniconda3")
STDLIB = BASE / "lib/python3.12"
BASE_SITE = STDLIB / "site-packages"
VENV_SITE = Path("/home/6T_HDD/GENESIS_Model/.venv/lib/python3.12/site-packages")
SYSTEM_LIB = Path("/usr/lib/x86_64-linux-gnu")
SECCOMP = Path("/lib/x86_64-linux-gnu/libseccomp.so.2")
OUT = Path("/tmp/genesis-eqd1-runtime-20261230")
READELF = Path("/usr/bin/readelf")
GUEST_GLIBC = frozenset({
    "ld-linux-x86-64.so.2", "libc.so.6", "libm.so.6", "libpthread.so.0",
    "libdl.so.2", "librt.so.1", "libutil.so.1", "libresolv.so.2",
    "libanl.so.1", "libBrokenLocale.so.1",
})
STD_EXCLUDE = {"site-packages", "test", "tests", "idlelib", "tkinter",
               "turtledemo", "ensurepip", "venv", "config-3.12-x86_64-linux-gnu"}
DEV_EXTENSIONS = ("_test", "_ctypes_test", "_tkinter", "_sqlite3",
                  "_curses", "_dbm", "_gdbm", "nis", "_crypt.")
PACKAGES = (
    (BASE_SITE, "numpy", "numpy-2.1.3.dist-info", "2.1.3"),
    (BASE_SITE, "PIL", "pillow-11.1.0.dist-info", "11.1.0"),
    (VENV_SITE, "pydantic", "pydantic-2.14.4.dist-info", "2.14.4"),
    (VENV_SITE, "pydantic_core", "pydantic_core-2.50.5.dist-info", "2.50.5"),
    (VENV_SITE, "annotated_types", "annotated_types-0.8.0.dist-info", "0.8.0"),
    (VENV_SITE, "typing_extensions.py", "typing_extensions-4.16.0.dist-info", "4.16.0"),
    (VENV_SITE, "typing_inspection", "typing_inspection-0.4.5.dist-info", "0.4.5"),
)
PLAN = {}
ELFS = set()
NEEDED = {}
GUEST = set()
BLOCK = 1 << 20


def fail(message):
    raise RuntimeError(message)


def emit(event, **data):
    print(json.dumps(dict(event=event, **data), ensure_ascii=False, sort_keys=True), flush=True)


def ident(st):
    return (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns)


def regular(source, allowed):
    resolved = source.resolve(strict=True)
    root = allowed.resolve(strict=True)
    if not resolved.is_relative_to(root):
        fail("source escapes approved root: " + str(source))
    st = resolved.stat()
    if not stat.S_ISREG(st.st_mode):
        fail("not a regular source file: " + str(source))
    return resolved, st


def add(source, destination, allowed):
    source = Path(source)
    dest = Path(destination)
    if dest.is_absolute() or ".." in dest.parts or dest.name.endswith((".pth", ".pyc", ".pyo")):
        fail("invalid destination: " + str(dest))
    resolved, st = regular(source, allowed)
    if dest in PLAN:
        if PLAN[dest]["resolved"] != resolved:
            fail("destination collision: " + str(dest))
        return
    PLAN[dest] = {"source": source, "resolved": resolved, "identity": ident(st),
                  "size": st.st_size}
    with resolved.open("rb") as f:
        if f.read(4) == b"\x7fELF":
            ELFS.add(dest)


def skip(path, std, package):
    n = path.name
    if n == "__pycache__" or n.endswith((".pyc", ".pyo", ".pth")):
        return True
    if package and n == "tests" and path.is_dir():
        return True
    if std and (n in STD_EXCLUDE or n.startswith("config-3.12") or
                (path.parent.name == "lib-dynload" and n.startswith(DEV_EXTENSIONS))):
        return True
    return False


def tree(source, destination, allowed, std=False, package=False):
    if source.is_symlink():
        fail("directory symlink not admitted: " + str(source))
    if not source.is_dir():
        fail("missing source directory: " + str(source))
    for entry in sorted(source.iterdir(), key=lambda p: p.name):
        if skip(entry, std, package):
            continue
        target = destination / entry.name
        if entry.is_symlink() and entry.resolve(strict=True).is_dir():
            fail("directory symlink not admitted: " + str(entry))
        if entry.is_dir():
            tree(entry, target, allowed, std, package)
        else:
            add(entry, target, allowed)


def package_plan():
    add(BASE / "bin/python3.12", Path("bin/python3.12"), BASE / "bin")
    tree(STDLIB, Path("lib/python3.12"), STDLIB, std=True)
    dest = Path("lib/python3.12/site-packages")
    for root, package, meta, version in PACKAGES:
        source = root / package
        if source.is_dir():
            tree(source, dest / package, root, package=True)
        else:
            add(source, dest / package, root)
        metadata, _ = regular(root / meta / "METADATA", root)
        if metadata.stat().st_size > 2 * BLOCK:
            fail("metadata too large")
        info = email.parser.BytesParser().parsebytes(metadata.read_bytes())
        if info["Version"] != version:
            fail("package version mismatch: " + package)
        tree(root / meta, dest / meta, root)
    for name in ("numpy.libs", "pillow.libs"):
        tree(BASE_SITE / name, dest / name, BASE_SITE)
    resolved, _ = regular(SECCOMP, SYSTEM_LIB)
    if not re.fullmatch(r"libseccomp\.so\.2(?:\.[0-9]+)*", resolved.name):
        fail("unexpected libseccomp SONAME target")
    add(SECCOMP, Path("lib/libseccomp.so.2"), SYSTEM_LIB)


def readelf(source, args):
    if not READELF.is_file():
        fail("missing readelf")
    result = subprocess.run([str(READELF), *args, str(source)], check=True,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            timeout=10, env={"PATH": "/usr/bin:/bin", "LC_ALL": "C"})
    if len(result.stdout) > 4 * BLOCK or result.stderr:
        fail("unexpected readelf output: " + str(source))
    return result.stdout.decode("ascii", "strict")


def elf_needs(dest):
    source = PLAN[dest]["resolved"]
    dynamic = readelf(source, ["-dW"])
    versions = readelf(source, ["-VW"])
    header = readelf(source, ["-hW"])
    if "Advanced Micro Devices X86-64" not in header or "ELF64" not in header:
        fail("unsupported ELF ABI: " + str(source))
    # Guest 22.04 glibc 2.35. Reject higher requirements or private glibc ABI.
    needs_versions = versions.split("Version needs section", 1)[1] if "Version needs section" in versions else ""
    for name in re.findall(r"Name:\s+(GLIBC_[^\s]+)", needs_versions):
        numeric = re.fullmatch(r"GLIBC_(\d+)\.(\d+)(?:\.(\d+))?", name)
        if not numeric or tuple(int(x or 0) for x in numeric.groups()) > (2, 35, 0):
            fail("guest glibc ABI not proved: " + str(source) + " " + name)
    needed = re.findall(r"\(NEEDED\).*?\[([^]]+)\]", dynamic)
    searches = re.findall(r"\((?:RPATH|RUNPATH)\).*?\[([^]]*)\]", dynamic)
    # Wheel-relative libraries remain at their copied package paths.
    # The separately reviewed guest launcher must provide /opt/eq-runtime/lib.
    return needed, searches


def native_plan():
    done = set()
    while ELFS - done:
        dest = sorted(ELFS - done)[0]
        done.add(dest)
        needed, searches = elf_needs(dest)
        NEEDED[str(dest)] = {"needed": needed, "rpath_runpath": searches}
        for name in needed:
            if Path(name).name != name or not re.fullmatch(r"[A-Za-z0-9_.+\-]+", name):
                fail("unexpected native dependency name: " + name)
            if name in GUEST_GLIBC:
                GUEST.add(name)
                continue
            # Prefer already-curated wheel libraries, retaining their relative paths,
            # or an already-selected standalone library. Ambiguous basename is refused.
            matches = [p for p in PLAN if p.name == name]
            if len(matches) > 1:
                fail("ambiguous native dependency: " + name)
            if matches:
                continue
            lib = BASE / "lib" / name
            if not lib.is_file():
                fail("native dependency not in curated/Conda/guest set: " + name)
            add(lib, Path("lib") / name, BASE / "lib")
    for required in ("libseccomp.so.2", "libffi.so.8", "libcrypto.so.3"):
        if Path("lib") / required not in ELFS:
            fail("required native ELF not selected: " + required)


def layout_dirs():
    return {p for dest in PLAN for p in dest.parents if p != Path(".")}


def estimate(block):
    # Reserve generous per-entry filesystem allocation + bounded manifest bytes.
    entries = len(PLAN) + len(layout_dirs()) + 2
    logical = sum(row["size"] for row in PLAN.values())
    rounded = sum(((row["size"] + block - 1) // block) * block for row in PLAN.values())
    reserve = entries * (2 * block + 1024) + 4 * BLOCK
    if logical + reserve > CAP or rounded + reserve > CAP:
        fail("pre-copy runtime size/estimated allocation exceeds cap")
    return logical, rounded, reserve


def actual_size():
    paths = [OUT, *OUT.rglob("*")]
    logical = allocated = 0
    for path in paths:
        st = path.lstat()
        if not (stat.S_ISDIR(st.st_mode) or stat.S_ISREG(st.st_mode)):
            fail("unexpected staged entry: " + str(path))
        logical += st.st_size
        allocated += st.st_blocks * 512
    if max(logical, allocated) > CAP:
        fail("staged logical/allocated cap exceeded")
    return logical, allocated


def copy_one(dest, row):
    source = row["resolved"]
    target = OUT / dest
    target.parent.mkdir(mode=0o755, parents=True, exist_ok=True)
    digest = hashlib.sha256()
    with os.fdopen(os.open(source, os.O_RDONLY | os.O_NOFOLLOW), "rb") as incoming:
        if ident(os.fstat(incoming.fileno())) != row["identity"]:
            fail("source changed before copy: " + str(source))
        with os.fdopen(os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600), "wb") as out:
            remaining = row["size"]
            while remaining:
                data = incoming.read(min(BLOCK, remaining))
                if not data:
                    fail("source truncated: " + str(source))
                out.write(data)
                digest.update(data)
                remaining -= len(data)
            if incoming.read(1) or ident(os.fstat(incoming.fileno())) != row["identity"]:
                fail("source changed during copy: " + str(source))
            out.flush()
            os.fsync(out.fileno())
        os.chmod(target, 0o555 if dest == Path("bin/python3.12") else 0o444)
    # Verify copied bytes independently before claiming provenance.
    with target.open("rb") as check:
        copied = hashlib.file_digest(check, "sha256").hexdigest()
    if copied != digest.hexdigest() or target.stat().st_size != row["size"]:
        fail("staged copy mismatch: " + str(dest))
    return {"path": dest.as_posix(), "source": str(row["source"]),
            "resolved_source": str(source), "size": row["size"], "sha256": copied}


def main():
    if sys.argv[1:] != ["--stage-once"]:
        fail("exact separately authorized --stage-once required")
    if os.path.lexists(OUT):
        fail("staging destination already exists")
    if sys.version_info[:3] != (3, 12, 2):
        fail("wrong host staging interpreter")
    package_plan()
    native_plan()
    block = os.statvfs(OUT.parent).f_frsize
    logical, rounded, reserve = estimate(block)
    emit("precheck", files=len(PLAN), logical=logical, rounded=rounded,
         conservative_reserve=reserve, cap=CAP, guest_native=sorted(GUEST))
    # No changes to source ownership/mode; only new dedicated directory.
    os.umask(0o022)
    OUT.mkdir(mode=0o755, exist_ok=False)
    rows = []
    copied_logical = copied_allocated = 0
    for dest in sorted(PLAN):
        rows.append(copy_one(dest, PLAN[dest]))
        made = (OUT / dest).stat()
        copied_logical += made.st_size
        copied_allocated += made.st_blocks * 512
        if max(copied_logical, copied_allocated) + reserve > CAP:
            fail("copied file allocation plus metadata reserve exceeds staging cap")
        # Fixed-batch complete check includes all directory allocations;
        # bounded linear per-file bookkeeping avoids a full scan per copy.
        if len(rows) % 128 == 0:
            actual_size()
    payload = json.dumps({"files": rows, "native_dependencies": NEEDED,
                          "guest_glibc_sonames": sorted(GUEST),
                          "python": "3.12.2", "cap_bytes": CAP},
                         ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8") + b"\n"
    if len(payload) > 4 * BLOCK or max(actual_size()) + len(payload) + 2 * block > CAP:
        fail("manifest would exceed staging budget")
    manifest = OUT / "RUNTIME_MANIFEST.json"
    with manifest.open("xb") as f:
        f.write(payload)
        f.flush()
        os.fsync(f.fileno())
    os.chmod(manifest, 0o444)
    final_logical, final_allocated = actual_size()
    emit("staged", manifest_sha256=hashlib.sha256(payload).hexdigest(),
         files=len(rows), logical=final_logical, allocated=final_allocated,
         root=str(OUT), result="STAGED_NOT_GUEST_QUALIFIED")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        emit("failure", exception=type(exc).__name__, message=str(exc),
             partial_destination_exists=os.path.lexists(OUT))
        raise SystemExit(1)
