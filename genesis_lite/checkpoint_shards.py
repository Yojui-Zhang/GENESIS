"""Opt-in, offline byte sharding for an existing checkpoint (Linux/local filesystem).

The generation is usable only once manifest.json appears. A killed pack can
leave an unpublished directory; use a fresh destination, never reuse it.
The restore caller supplies the independently trusted digest of the original.
No tensors, pickles, paths from the manifest, or model definitions are executed.
"""
import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import tempfile

FORMAT = "genesis-offline-byte-shards-v1"
MAX_BYTES = 128 << 20
MAX_PARTS = 32768
MAX_MANIFEST = 8 << 20
BLOCK = 1 << 20


def _part(i):
    return f"part-{i:05d}.bin"


def _digest(value):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def _limit(value):
    if type(value) is not int or not 1 <= value <= MAX_BYTES:
        raise ValueError("invalid byte budget")
    return value


@contextmanager
def _regular(name, limit, *, dir_fd=None):
    fd = os.open(name, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW, dir_fd=dir_fd)
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or not 0 < st.st_size <= limit:
            raise ValueError("invalid regular file or byte budget exceeded")
        with os.fdopen(fd, "rb", closefd=False) as stream:
            yield stream, st
    finally:
        os.close(fd)


def _transfer(src, dst, length, whole):
    section = hashlib.sha256()
    remaining = length
    while remaining:
        block = src.read(min(remaining, BLOCK))
        if not block:
            raise ValueError("truncated input")
        section.update(block)
        whole.update(block)
        dst.write(block)
        remaining -= len(block)
    return section.hexdigest()


def _publish_manifest(folder, value):
    data = json.dumps(value, separators=(",", ":"), sort_keys=True).encode() + b"\n"
    if len(data) > MAX_MANIFEST:
        raise ValueError("manifest exceeds budget")
    with tempfile.NamedTemporaryFile(dir=folder.parent) as temp:
        temp.write(data)
        temp.flush()
        os.fsync(temp.fileno())
        os.link(temp.name, folder/"manifest.json")  # no replacement


def pack(source, folder, shard_bytes, max_bytes=MAX_BYTES):
    source, folder = Path(source), Path(folder)
    _limit(max_bytes)
    if type(shard_bytes) is not int or not 1 <= shard_bytes <= max_bytes:
        raise ValueError("invalid shard size")
    with _regular(source, max_bytes) as (src, before):
        count = (before.st_size + shard_bytes - 1) // shard_bytes
        if count > MAX_PARTS:
            raise ValueError("too many shards")
        folder.mkdir(mode=0o700)  # exclusive; an older/incomplete generation is never reused
        parts, created, whole = [], [], hashlib.sha256()
        try:
            for i in range(count):
                name = _part(i)
                size = min(shard_bytes, before.st_size - i*shard_bytes)
                with (folder/name).open("xb") as dst:
                    created.append(name)
                    checked = _transfer(src, dst, size, whole)
                    dst.flush()
                    os.fsync(dst.fileno())
                parts.append(dict(name=name, size=size, sha256=checked))
            after = os.fstat(src.fileno())
            if (src.read(1) or before.st_size != after.st_size or before.st_mtime_ns != after.st_mtime_ns
                    or before.st_ctime_ns != after.st_ctime_ns):
                raise ValueError("checkpoint changed while being packed")
            info = dict(format=FORMAT, size=before.st_size, shard_bytes=shard_bytes,
                        sha256=whole.hexdigest(), parts=parts)
            _publish_manifest(folder, info)
        except BaseException:
            # Only known names in our own new, private generation. SIGKILL can
            # leave orphaned parts, but no reader accepts them without a manifest.
            if not (folder/"manifest.json").exists():
                for name in created:
                    (folder/name).unlink(missing_ok=True)
                # Preserve any unexpected concurrent files in our unpublished directory.
                if not any(folder.iterdir()):
                    folder.rmdir()
            raise
    return info["sha256"]


def _unique(pairs):
    result = {}
    for key, val in pairs:
        if key in result:
            raise ValueError("duplicate manifest key")
        result[key] = val
    return result


def _manifest(fd, expected, limit):
    with _regular("manifest.json", MAX_MANIFEST, dir_fd=fd) as (stream, _):
        m = json.loads(stream.read(MAX_MANIFEST+1), object_pairs_hook=_unique)
    if (not isinstance(m, dict) or set(m) != {"format", "size", "shard_bytes", "sha256", "parts"}
            or m["format"] != FORMAT or m["sha256"] != expected):
        raise ValueError("unexpected checkpoint format or digest")
    size, unit, parts = m["size"], m["shard_bytes"], m["parts"]
    if (type(size) is not int or not 1 <= size <= limit or type(unit) is not int
            or not 1 <= unit <= limit or not isinstance(parts, list)
            or not len(parts) == (size+unit-1)//unit <= MAX_PARTS):
        raise ValueError("invalid declared dimensions or byte budget")
    for i, entry in enumerate(parts):
        if (not isinstance(entry, dict) or set(entry) != {"name", "size", "sha256"}
                or entry["name"] != _part(i) or type(entry["size"]) is not int
                or entry["size"] != min(unit, size-i*unit) or not _digest(entry["sha256"])):
            raise ValueError("invalid shard name, order, length, or digest")
    allowed = {"manifest.json", *(_part(i) for i in range(len(parts)))}
    with os.scandir(fd) as entries:
        for e in entries:
            if e.name not in allowed:
                raise ValueError("unexpected file in checkpoint generation")
            allowed.remove(e.name)
    if allowed:
        raise ValueError("incomplete checkpoint generation")
    return m


def restore(folder, destination, expected_sha256, max_bytes=MAX_BYTES):
    folder, destination = Path(folder), Path(destination)
    _limit(max_bytes)
    if not _digest(expected_sha256):
        raise ValueError("a trusted SHA-256 digest of the original checkpoint is required")
    if destination.parent.resolve().is_relative_to(folder.resolve()):
        raise ValueError("restore outside the immutable generation")
    if os.path.lexists(destination):
        raise FileExistsError(destination)
    fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        m = _manifest(fd, expected_sha256, max_bytes)
        whole = hashlib.sha256()
        with tempfile.NamedTemporaryFile(dir=destination.parent) as temp:
            for i, entry in enumerate(m["parts"]):
                with _regular(_part(i), entry["size"], dir_fd=fd) as (src, st):
                    if st.st_size != entry["size"]:
                        raise ValueError("shard size mismatch")
                    checked = _transfer(src, temp, entry["size"], whole)
                    if src.read(1) or checked != entry["sha256"]:
                        raise ValueError("shard changed or digest mismatch")
            if whole.hexdigest() != expected_sha256 or temp.tell() != m["size"]:
                raise ValueError("reassembled checkpoint does not match the trusted original")
            temp.flush()
            os.fsync(temp.fileno())
            os.link(temp.name, destination)  # complete, commit once in the same filesystem
    finally:
        os.close(fd)
    return expected_sha256


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="action", required=True)
    a = sub.add_parser("pack")
    a.add_argument("source", type=Path)
    a.add_argument("folder", type=Path)
    a.add_argument("--shard-bytes", required=True, type=int)
    b = sub.add_parser("restore")
    b.add_argument("folder", type=Path)
    b.add_argument("destination", type=Path)
    b.add_argument("--expected-sha256", required=True)
    for cmd in (a, b):
        cmd.add_argument("--max-bytes", type=int, default=MAX_BYTES)
    args = p.parse_args(argv)
    try:
        if args.action == "pack":
            value = pack(args.source, args.folder, args.shard_bytes, args.max_bytes)
        else:
            value = restore(args.folder, args.destination, args.expected_sha256, args.max_bytes)
    except (ValueError, OSError, RecursionError) as error:
        p.exit(1, f"checkpoint rejected: {error}\n")
    print(value)


if __name__ == "__main__":
    main()
