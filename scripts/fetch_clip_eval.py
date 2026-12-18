"""Pinned, local-only evaluation dependency. Neither runtime nor training uses CLIP."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from genesis_lite.gre.data import digest

ROOT = Path("models/clip-vit-base-patch32")
LOCK = Path("configs/clip_eval.lock.json")


def verify(path: Path, row: dict) -> None:
    if path.stat().st_size != row["size"]:
        raise ValueError("unexpected size")
    if row["sha256"]:
        if digest(path) != row["sha256"]:
            raise ValueError("changed checkpoint")
    else:
        head = f"blob {row['size']}\0".encode()
        if hashlib.sha1(head + path.read_bytes()).hexdigest() != row["oid"]:
            raise ValueError("changed file")


def inspect(fetch: bool = False) -> dict:
    meta = json.loads(LOCK.read_text())
    if meta["model"] != "openai/clip-vit-base-patch32" or len(meta["revision"]) != 40:
        raise ValueError("bad evaluation model")
    if fetch:
        ROOT.mkdir(parents=True, exist_ok=True)
    for name, row in meta["files"].items():
        target = ROOT / name
        if Path(name).name != name or target.resolve().parent != ROOT.resolve():
            raise ValueError("invalid model file")
        if fetch and not target.exists():
            with TemporaryDirectory(dir=ROOT) as tmp:
                path = Path(tmp) / name
                url = f"https://huggingface.co/{meta['model']}/resolve/{meta['revision']}/{name}"
                subprocess.run(["curl", "-fsSL", "--retry", "4", "--max-time", "800",
                                "--proto", "=https", "--output", path, url], check=True)
                verify(path, row)
                target.hardlink_to(path)
                print(name, row["size"], flush=True)
        verify(target, row)
    return meta


if __name__ == "__main__":
    inspect(True)
