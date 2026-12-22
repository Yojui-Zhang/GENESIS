"""Offline Linux recovery of a stopped trainer's two-file generation, never a live snapshot.

The caller provides a trusted digest of the canonical identity computed outside
this package, after the single writer has exited. A package cannot establish
its own provenance. The identity is compact, sorted-key ASCII JSON plus LF:
{format, members:[{name, sha256, size}, ...]}, in last.pt / best.pt role order.
Neither role is deserialized. Requires a local filesystem with RENAME_NOREPLACE.
"""
import argparse
import ctypes
import errno
import hashlib
import json
import os
from pathlib import Path
import stat
import tempfile

from . import checkpoint_shards as shards

FORMAT = "genesis-training-generation-v1"
ROLES = ("last.pt", "best.pt")
IDENTITY = "generation.json"
MAX_IDENTITY = 2048


def _canonical(rows):
    return (json.dumps({"format": FORMAT, "members": rows}, sort_keys=True,
                       separators=(",", ":"), allow_nan=False) + "\n").encode("ascii")


def _locations(source, destination, expected, budget):
    if not shards._digest(expected):
        raise ValueError("a trusted external generation digest is required")
    shards._limit(budget)
    source, destination = Path(source), Path(destination)
    if source.is_symlink() or not source.is_dir():
        raise ValueError("expected a real source directory")
    if os.path.lexists(destination):
        raise FileExistsError(destination)
    if destination.resolve().is_relative_to(source.resolve(strict=True)):
        raise ValueError("output must be outside the source")
    return source, destination


def _publish(staged, destination):
    """Commit the entire new directory once. Never downgrade to os.rename/replace."""
    if not hasattr(os, "O_DIRECTORY"):
        raise OSError(errno.ENOTSUP, "atomic directory no-replace unavailable")
    try:
        rename = ctypes.CDLL(None, use_errno=True).renameat2
    except AttributeError as error:
        raise OSError(errno.ENOTSUP, "renameat2 unavailable; refusing publication") from error
    rename.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
    rename.restype = ctypes.c_int
    # Linux AT_FDCWD and RENAME_NOREPLACE. Staging has the same parent filesystem.
    if rename(-100, os.fsencode(staged), -100, os.fsencode(destination), 1) != 0:
        n = ctypes.get_errno()
        raise OSError(n, f"atomic directory publication refused: {os.strerror(n)}", str(destination))


def _identity(package, expected, budget):
    allowed = {IDENTITY, *ROLES}
    with os.scandir(package) as entries:
        for entry in entries:
            if entry.name not in allowed:
                raise ValueError("unexpected entry in generation")
            allowed.remove(entry.name)
    if allowed:
        raise ValueError("missing generation member")
    with shards._regular(package/IDENTITY, MAX_IDENTITY) as (f, _):
        raw = f.read(MAX_IDENTITY+1)
    if hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError("generation does not match the external anchor")
    doc = json.loads(raw, object_pairs_hook=shards._unique)
    if (not isinstance(doc, dict) or set(doc) != {"format", "members"} or doc["format"] != FORMAT
            or not isinstance(doc["members"], list) or len(doc["members"]) != len(ROLES)):
        raise ValueError("unrecognized generation identity")
    rows = doc["members"]
    for name, row in zip(ROLES, rows):
        if (not isinstance(row, dict) or set(row) != {"name", "size", "sha256"} or row["name"] != name
                or type(row["size"]) is not int or not 0 < row["size"] <= budget
                or not shards._digest(row["sha256"])):
            raise ValueError("invalid role, order, size or digest")
    if sum(r["size"] for r in rows) > budget or raw != _canonical(rows):
        raise ValueError("noncanonical identity or combined byte budget exceeded")
    return rows


def pack(source, destination, expected_generation, shard_bytes=65536, max_bytes=shards.MAX_BYTES):
    source, destination = _locations(source, destination, expected_generation, max_bytes)
    sizes = []
    for name in ROLES:
        s = (source/name).lstat()
        if not stat.S_ISREG(s.st_mode) or not 0 < s.st_size <= max_bytes:
            raise ValueError("expected regular bounded checkpoint role")
        sizes.append(s.st_size)
    if sum(sizes) > max_bytes:
        raise ValueError("combined generation exceeds byte budget")
    with tempfile.TemporaryDirectory(prefix=".genesis-generation-", dir=destination.parent) as parent:
        staged = Path(parent)/"payload"
        staged.mkdir(mode=0o700)
        rows = []
        for name, size in zip(ROLES, sizes):
            checksum = shards.pack(source/name, staged/name, shard_bytes, max_bytes)
            rows.append(dict(name=name, size=size, sha256=checksum))
        raw = _canonical(rows)
        if hashlib.sha256(raw).hexdigest() != expected_generation:
            raise ValueError("source pair does not match the external generation anchor")
        with (staged/IDENTITY).open("xb") as f:
            f.write(raw); f.flush(); os.fsync(f.fileno())
        _publish(staged, destination)
    return expected_generation


def restore(package, destination, expected_generation, max_bytes=shards.MAX_BYTES):
    package, destination = _locations(package, destination, expected_generation, max_bytes)
    rows = _identity(package, expected_generation, max_bytes)
    with tempfile.TemporaryDirectory(prefix=".genesis-generation-", dir=destination.parent) as parent:
        staged = Path(parent)/"payload"
        staged.mkdir(mode=0o700)
        for name, row in zip(ROLES, rows):
            # Bound each logical length by its externally anchored value before
            # materialization; a part-size setting may exceed a short file's size.
            fd = os.open(package/name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            try:
                header = shards._manifest(fd, row["sha256"], max_bytes)
                if header["size"] != row["size"]:
                    raise ValueError("member length differs from anchored length")
            finally:
                os.close(fd)
            shards.restore(package/name, staged/name, row["sha256"], max_bytes)
        _publish(staged, destination)
    return expected_generation


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="action", required=True)
    for action in ("pack", "restore"):
        cmd = sub.add_parser(action)
        cmd.add_argument("source", type=Path); cmd.add_argument("destination", type=Path)
        cmd.add_argument("--expected-generation", required=True)
        cmd.add_argument("--max-bytes", type=int, default=shards.MAX_BYTES)
        if action == "pack": cmd.add_argument("--shard-bytes", type=int, required=True)
    a = p.parse_args(argv)
    try:
        args = (a.source, a.destination, a.expected_generation)
        value = pack(*args, a.shard_bytes, a.max_bytes) if a.action == "pack" else restore(*args, a.max_bytes)
    except (OSError, ValueError, RecursionError) as error:
        p.exit(1, f"checkpoint generation rejected: {error}\n")
    print(value)


if __name__ == "__main__":
    main()
