"""Fetch immutable upstream checkpoints and notices, without loading any remote code."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess

ROOT = Path("models")
LOCK = Path("configs/tripo.lock.json")
NAMES = ("TripoSR", "TripoSG")


def verified(path: Path, spec: dict) -> str:
    if path.is_symlink() or not path.is_file() or path.stat().st_size != spec["bytes"]:
        raise ValueError("incomplete or untrusted file " + str(path))
    with path.open("rb") as stream:
        sha = hashlib.file_digest(stream, "sha256").hexdigest()
    if spec.get("sha256"):
        if sha != spec["sha256"]:
            raise ValueError("changed weights " + str(path))
    else:
        if spec["bytes"] > 16 * 1024**2:
            raise ValueError("git metadata file too large")
        header = f"blob {spec['bytes']}\0".encode()
        if hashlib.sha1(header + path.read_bytes()).hexdigest() != spec["git_oid"]:
            raise ValueError("changed metadata " + str(path))
    return sha


def fetch(key: str, *, download: bool = False) -> dict:
    if key not in NAMES:
        raise ValueError("unexpected model")
    meta = json.loads(LOCK.read_text())[key]
    root = ROOT / key
    for rev in ("revision", "source_revision"):
        if not re.fullmatch("[a-f0-9]{40}", meta[rev]):
            raise ValueError("expected immutable revision")
    urls = [
        ("notices", f"https://raw.githubusercontent.com/{meta['source']}/{meta['source_revision']}"),
        ("files", f"https://huggingface.co/{meta['repository']}/resolve/{meta['revision']}"),
    ]
    hashes = {}
    for group, base in urls:
        for filename, spec in meta[group].items():
            path = root / filename
            if (root.is_symlink() or not path.resolve().is_relative_to(root.resolve()) or
                    not re.fullmatch(r"[a-zA-Z0-9./_-]+", filename)):
                raise ValueError("invalid model path")
            if download and not path.exists():
                path.parent.mkdir(parents=True, exist_ok=True)
                temp = path.with_name(path.name + ".part")
                if temp.is_symlink():
                    raise ValueError("untrusted staging path")
                if not temp.exists() or temp.stat().st_size < spec["bytes"]:
                    subprocess.run(["curl", "-fsSL", "--retry", "5", "--connect-timeout", "30",
                                    "--proto", "=https", "--speed-limit", "512", "--speed-time", "100",
                                    "--continue-at", "-", "--output", temp, f"{base}/{filename}"], check=True)
                sha = verified(temp, spec)
                path.hardlink_to(temp)
                temp.unlink()
            else:
                sha = verified(path, spec)
            hashes[filename] = sha
            if download:
                print(key, filename, spec["bytes"], sha, flush=True)
    return dict(**meta, hashes=hashes)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("model", choices=NAMES)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    info = fetch(args.model, download=not args.verify)
    print("verified", info["repository"], info["revision"], len(info["hashes"]))
