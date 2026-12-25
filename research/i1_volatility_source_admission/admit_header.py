"""VT-A01/A: authenticate one ZIP and decode its first CSV header only."""
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import re
import select
import stat
import struct
import subprocess
import sys
import time
import urllib.error
import urllib.request
import zipfile

PRE = "24bc5f31465d19902750b5c3c4033ae223328490"
COMMIT = "788bc98e5c3d39c5fbc4c2bd18989827ac941879"
TREE = "d5179262d349a9779680d2514a209969eee9da93"
BLOB = "cf22b126f31ad20bbbf206c58215be6f04ef0917"
SIZE = 994342
URL = ("https://raw.githubusercontent.com/the-wise-lab/volatility-generalisation-public/"
       + COMMIT + "/data/behavioural_data.csv.zip")
CAP = 32 * 1024 * 1024
HEADER_CAP = 8192
RECEIPT_CAP = 65536
OUT_RE = re.compile(r"genesis-vt-a01\.[A-Za-z0-9]{8}\Z")
MEMBER_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}\.csv\Z")
FIELD_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,63}\Z")
FIELDS = frozenset(("subject_id", "trial_num", "choice", "exploded",
                    "task_version", "block", "ball_color"))
# Pre-data deny rule, not a privacy classifier: unknown safe names still need
# source documentation before even a single row may be read.
SENSITIVE = re.compile(
    r"(subject|participant|person|patient|prolific|user|identifier|name|email|mail|"
    r"phone|address|birth|demograph|gender|ethnic|race|medical|diagnos|health|"
    r"question|survey|freetext|comment|response|answer|occupation|income|"
    r"password|credential|token|location|zipcode|timestamp|dob|contact)")
SENSITIVE_TOKEN = frozenset(("id", "age", "sex", "ip", "link", "date", "note", "notes", "text"))
LEASE_NAMES = ("quarantine.zip", "header-audit.json")


class GateError(Exception):
    """Only fixed labels; no file names, URL bytes or header/rows in errors."""


def need(ok, reason):
    if not ok:
        raise GateError(reason)


def encoded(obj):
    raw = (json.dumps(obj, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=True) + "\n").encode("ascii")
    need(len(raw) <= RECEIPT_CAP, "receipt cap")
    return raw


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def write_new(fd, name, raw):
    child = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                    0o600, dir_fd=fd)
    with os.fdopen(child, "wb") as f:
        f.write(raw)


def progress(fd, receipt):
    write_new(fd, "progress.tmp", encoded(receipt))
    os.replace("progress.tmp", "progress.json", src_dir_fd=fd, dst_dir_fd=fd)


def retire(fd):
    # Exact inherited directory identity; no recursive removal or other cache.
    for name in LEASE_NAMES:
        try:
            os.unlink(name, dir_fd=fd)
        except FileNotFoundError:
            pass


def private_dir(fd):
    s = os.fstat(fd)
    return stat.S_ISDIR(s.st_mode) and (s.st_mode & 0o777) == 0o700 and s.st_uid == os.getuid()


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_args, **_kwargs):
        return None


def acquire(receipt):
    request = urllib.request.Request(URL, headers={"Accept": "application/zip",
                                                   "Accept-Encoding": "identity"})
    try:
        with urllib.request.build_opener(NoRedirect()).open(request, timeout=20) as r:
            receipt["http_status"] = r.status
            need(r.status == 200 and r.geturl() == URL, "unexpected HTTP response")
            need(r.headers.get("Content-Encoding", "identity").strip().casefold() in ("", "identity"),
                 "unexpected content encoding")
            length = r.headers.get("Content-Length")
            if length is not None:
                need(length.isdecimal() and int(length) == SIZE, "announced size mismatch")
            raw = r.read(SIZE + 1)
        receipt.update(request_completion="received_bytes", received_bytes=len(raw))
        need(len(raw) == SIZE, "immutable size mismatch")
        receipt["source_sha256"] = sha(raw)
        receipt["received_git_blob_sha1"] = hashlib.sha1(
            b"blob " + str(len(raw)).encode("ascii") + b"\0" + raw).hexdigest()
        need(receipt["received_git_blob_sha1"] == BLOB, "immutable Git blob mismatch")
        receipt["authenticated"] = True
        return raw
    except urllib.error.HTTPError as exc:
        receipt.update(http_status=exc.code, request_completion="http_error")
        raise GateError("official HTTP failure") from None


def local_header(raw, info):
    # Small ordinary ZIP, no ZIP64 placeholders. zipfile.open additionally
    # validates the member local name, compressed bounds and supported method.
    offset = info.header_offset
    need(0 <= offset <= len(raw) - 30, "local header offset")
    sig, _, flags, method, _, _, crc, comp, plain, n, extra = struct.unpack_from(
        "<4s5H3I2H", raw, offset)
    start = offset + 30
    need(sig == b"PK\x03\x04" and flags == info.flag_bits and method == info.compress_type
         and start + n + extra + info.compress_size <= len(raw),
         "incompatible local header")
    need(raw[start:start+n] == info.filename.encode("ascii"), "incompatible local member name")
    if flags & 8:
        need(crc in (0, info.CRC) and comp in (0, info.compress_size)
             and plain in (0, info.file_size), "incompatible deferred ZIP sizes")
    else:
        need((crc, comp, plain) == (info.CRC, info.compress_size, info.file_size),
             "incompatible ZIP sizes or CRC metadata")


def safe_header(raw, receipt):
    with zipfile.ZipFile(io.BytesIO(raw), "r") as archive:
        entries = archive.infolist()
        receipt["zip_member_count"] = len(entries)
        need(len(entries) == 1, "ZIP must contain exactly one member")
        item = entries[0]
        # orig_filename detects embedded NUL truncation by ZipInfo.
        need(item.orig_filename == item.filename and MEMBER_RE.fullmatch(item.filename) is not None,
             "ZIP unsafe member name")
        kind = stat.S_IFMT(item.external_attr >> 16)
        need(not item.is_dir() and not item.external_attr & 0x10
             and kind in (0, stat.S_IFREG), "ZIP not a regular file")
        # Allow descriptor, UTF-8 and normal DEFLATE level bits only.
        need(not item.flag_bits & ~0x080e and item.compress_type in
             (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED), "ZIP unsupported flags or compression")
        receipt.update(zip_compressed_bytes=item.compress_size, zip_declared_expanded_bytes=item.file_size)
        need(0 < item.compress_size <= SIZE and 0 < item.file_size <= CAP
             and item.file_size <= 50 * item.compress_size, "ZIP expansion or ratio cap")
        local_header(raw, item)
        receipt["zip_local_metadata_compatible"] = True
        # This is the sole decompression read. ZipExtFile may internally
        # buffer opaque bytes beyond LF; they are not decoded or inspected.
        with archive.open(item, "r") as member:
            head = member.readline(HEADER_CAP + 1)
    receipt["header_bytes_read"] = len(head)
    need(0 < len(head) <= HEADER_CAP and head.endswith(b"\n"), "header size or line termination")
    head = head[:-1]
    if head.endswith(b"\r"):
        head = head[:-1]
    need(b"\x00" not in head and b"\r" not in head and b"\n" not in head, "invalid header characters")
    line = head.decode("utf-8-sig", errors="strict")
    names = next(csv.reader([line], strict=True))
    receipt["header_field_count"] = len(names)
    receipt["header_checked_names_known"] = sum(x in FIELDS for x in names)
    need(1 <= len(names) <= 64 and len(set(names)) == len(names), "header fields missing or repeated")
    unsafe = sum(FIELD_RE.fullmatch(x) is None for x in names)
    receipt["unsafe_name_count"] = unsafe
    need(not unsafe, "unsafe header field format")
    receipt["required_field_count"] = len(FIELDS.intersection(names))
    receipt["missing_required_count"] = len(FIELDS.difference(names))
    receipt["extra_field_count"] = len(set(names).difference(FIELDS))
    sensitive = 0
    for name in names:
        if name in FIELDS:
            continue
        # Split camelCase, then remove separator for compound patterns.
        split = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", name).lower()
        pieces = set(split.split("_"))
        if SENSITIVE.search(split.replace("_", "")) or pieces & SENSITIVE_TOKEN:
            sensitive += 1
    receipt["sensitive_extra_name_count"] = sensitive
    need(not sensitive, "sensitive or linking header name")
    need(FIELDS.issubset(names), "missing documented required header fields")
    return names


def expiry(fd, ready, deadline):
    """Detached deletion-only watchdog; no source access or network."""
    need(private_dir(fd), "expiry custody mismatch")
    left = deadline - time.monotonic()
    need(0 < left <= 1800, "expiry deadline mismatch")
    os.write(ready, b"1")
    os.close(ready)
    while (left := deadline - time.monotonic()) > 0:
        time.sleep(left)
    retire(fd)
    os.close(fd)


def lease(fd):
    # Schedule before writing raw. Use exact directory FD, never a path
    # re-resolved by the watcher. Private tmpfs also vanishes on reboot.
    deadline = time.monotonic() + 1800
    read_fd, write_fd = os.pipe()
    try:
        watcher = subprocess.Popen(
            [sys.executable, "-I", "-B", str(Path(__file__).resolve()),
             "--expiry", str(fd), str(write_fd), repr(deadline)],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            pass_fds=(fd, write_fd), start_new_session=True)
    finally:
        os.close(write_fd)
    try:
        ready, _, _ = select.select([read_fd], [], [], 3)
        need(ready and os.read(read_fd, 1) == b"1" and watcher.poll() is None,
             "expiry watcher unavailable")
    finally:
        os.close(read_fd)
    return watcher, int(time.time() + max(0, deadline - time.monotonic()))


def run(out):
    # Launcher creates a uniquely named mode-0700 volatile tmpfs directory.
    need(out.is_absolute() and out.parent == Path("/dev/shm")
         and OUT_RE.fullmatch(out.name), "unexpected output directory")
    fd = os.open(out, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        need(private_dir(fd), "private output directory required")
        need(not set(os.listdir(fd)).difference(("stdout.txt", "stderr.txt", "time.txt")),
             "output directory not newly created")
        receipt = dict(prereg=PRE, commit=COMMIT, tree=TREE, expected_git_blob=BLOB,
                       expected_bytes=SIZE, stage="fetch", request_completion="unconfirmed",
                       scheduled_requests=1, authenticated=False, status="STOP",
                       row_values_decoded=0, full_stream_crc_verified=False,
                       protocol_source_admitted=False, private_source_retained=False)
        progress(fd, receipt)
        ok = False
        try:
            raw = acquire(receipt)
            receipt["stage"] = "zip_header"
            progress(fd, receipt)
            names = safe_header(raw, receipt)
            receipt["stage"] = "quarantine"
            watcher, expiration = lease(fd)
            receipt.update(expiry_guard_installed=True, expires_unix_s=expiration)
            audit = dict(exact_header=names, source_sha256=receipt["source_sha256"],
                         private_expiry_guard_pid=watcher.pid, private_expiry_guard_dirfd=fd,
                         expires_unix_s=expiration)
            write_new(fd, "header-audit.json", encoded(audit))
            write_new(fd, "quarantine.zip", raw)
            need(watcher.poll() is None, "expiry watcher lost")
            receipt.update(stage="header_pending", status="HEADER_PENDING",
                           private_source_retained=True, header_decoded=True)
            ok = True
        except Exception as exc:
            receipt["error"] = str(exc) if isinstance(exc, GateError) else type(exc).__name__
        finally:
            if not ok:
                retire(fd)
            try:
                write_new(fd, "receipt.json", encoded(receipt))
            except Exception:
                retire(fd)
                raise
        return 0 if ok else 1
    finally:
        os.close(fd)


if __name__ == "__main__":
    # Only A, or the deletion-only expiry helper. There is no row reader.
    os.umask(0o077)
    try:
        if len(sys.argv) == 5 and sys.argv[1] == "--expiry":
            expiry(int(sys.argv[2]), int(sys.argv[3]), float(sys.argv[4]))
            raise SystemExit(0)
        need(len(sys.argv) == 2, "usage")
        raise SystemExit(run(Path(sys.argv[1])))
    except Exception:
        # Outer rc and aggregate progress remain; never print source content.
        raise SystemExit(1) from None
