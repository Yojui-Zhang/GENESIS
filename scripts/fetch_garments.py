"""Fetch and verify a pinned GarmentCodeData v2 subset, without loading remote code."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess

ROOT = Path("workspace/p3/garments")
LOCK = Path("configs/garments.lock.json")
EXTRA = Path("configs/garments.extra.lock.json")
REPO = "chibifire/datasource-garmentcodedata-v2-parquet"


def batch_paths(batch: int) -> tuple[str, str]:
    return (f"default_body/batch-{batch:02d}.parquet",
            f"upstream/batch_properties/garments_5000_{batch}/default_body/dataset_properties_default_body.yaml")


def pinned(batch: int) -> dict:
    """Additional archives inherit the same verified source, license, split and neutral body."""
    raw = LOCK.read_bytes()
    config = json.loads(raw)
    if (config["repo"] != REPO or config["license"] != "cc-by-4.0" or
            not re.fullmatch("[a-f0-9]{40}", config["revision"])):
        raise ValueError("garment source mismatch")
    if batch:
        extra = json.loads(EXTRA.read_text())
        files = extra["batches"].get(str(batch), {})
        if (extra["base_sha256"] != hashlib.sha256(raw).hexdigest()
                or batch < 0 or set(files) != set(batch_paths(batch))):
            raise ValueError("unverified garment batch")
        for path in batch_paths(0):
            del config["files"][path]
        config["files"].update(files)
    return config


def verify(path: Path, item: dict) -> str:
    size = item["bytes"]
    if path.is_symlink() or not path.is_file() or path.stat().st_size != size:
        raise ValueError(f"unexpected size of {path}")
    sha = hashlib.sha256()
    git = hashlib.sha1(f"blob {size}\0".encode())
    with path.open("rb") as handle:
        while block := handle.read(2**20):
            sha.update(block)
            if "git_sha1" in item:
                git.update(block)
    if not (item.get("sha256") == sha.hexdigest() or
            ("sha256" not in item and item.get("git_sha1") == git.hexdigest())):
        raise ValueError(f"hash mismatch for {path}")
    return sha.hexdigest()


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--batch", type=int, default=0)
    config = pinned(p.parse_args().batch)
    revision = config["revision"]
    ROOT.mkdir(parents=True, exist_ok=True)
    for name, item in config["files"].items():
        target = ROOT / name
        tmp = target.with_suffix(target.suffix + ".part")
        if (not re.fullmatch(r"[a-zA-Z0-9_.-]+(/[a-zA-Z0-9_.-]+)*", name)
                or ".." in name or not target.resolve().is_relative_to(ROOT.resolve())
                or target.is_symlink() or tmp.is_symlink() or not 0 < item["bytes"] <= 4 * 10**9):
            raise ValueError("garment cache path or size")
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists():
            if not tmp.exists() or tmp.stat().st_size < item["bytes"]:
                url = f"https://huggingface.co/datasets/{REPO}/resolve/{revision}/{name}"
                subprocess.run(["curl", "-fsSL", "--proto", "=https", "--retry", "6",
                                "--connect-timeout", "25", "--speed-limit", "1024",
                                "--speed-time", "90", "--max-time", "5400", "-C", "-",
                                "--max-filesize", str(item["bytes"]), "-o", tmp, url], check=True)
            sha = verify(tmp, item)
            target.hardlink_to(tmp)
            tmp.unlink()
        else:
            sha = verify(target, item)
        print(sha, name, flush=True)


if __name__ == "__main__":
    main()
