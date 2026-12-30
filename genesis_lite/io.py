import json
import hashlib
from contextlib import contextmanager
import os
from pathlib import Path
import tempfile
from typing import BinaryIO, Iterator


@contextmanager
def _writer(path: Path, *, replace: bool = True) -> Iterator[BinaryIO]:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent, suffix='.tmp')
    try:
        with os.fdopen(fd, 'wb') as f:
            yield f
            f.flush()
            os.fsync(f.fileno())
        if replace:
            os.replace(name, path)
        else:
            os.link(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def atomic_bytes(path: Path, data: bytes, *, replace: bool = True) -> None:
    with _writer(path, replace=replace) as stream:
        stream.write(data)


def save_checkpoint(payload: dict, path: Path) -> None:
    """Stream large tensor storages directly to the same filesystem as the destination."""
    import torch
    with _writer(path) as stream:
        torch.save(payload, stream)
    if hasattr(os, "O_DIRECTORY"):
        directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)


def digest(path: Path) -> str:
    with path.open('rb') as f:
        h = hashlib.sha256()
        for chunk in iter(lambda: f.read(1024*1024), b''): h.update(chunk)
    return h.hexdigest()


def publish(path: Path, data: dict):
    """Link a complete JSON file once. Never replace a prior receipt or follow its link."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as folder:
        tmp = Path(folder) / "data.json"
        tmp.write_text(json.dumps(data, allow_nan=False, sort_keys=True, indent=2) + "\n")
        path.hardlink_to(tmp)


def verify(path: Path, root: Path, expected: str, limit: int = 64 << 20):
    if (not path.resolve(strict=True).is_relative_to(root.resolve()) or path.is_symlink()
            or not path.is_file() or path.stat().st_size > limit or digest(path) != expected):
        raise ValueError(f"untrusted input {path}")
