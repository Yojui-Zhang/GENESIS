"""Fetch local, revision-pinned semantic models and verify Hub object hashes."""
import hashlib
import json
import subprocess
import sys
import shutil
import time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor


def ranges(url, tmp, size, curl, workers=6):
    block = 64 * 1024**2
    start = tmp.stat().st_size if tmp.exists() else 0
    def part(offset):
        path = tmp.with_suffix(f".part-{offset}")
        length = min(block, size-offset)
        for attempt in range(20):
            done = path.stat().st_size if path.exists() else 0
            if done == length:
                return path
            with path.open("ab") as stream:
                subprocess.run(curl[:2] + ["--max-time","100","--speed-limit","350000",
                    "--speed-time","20","--range",f"{offset+done}-{offset+length-1}",
                    "--max-filesize",str(length-done),url], stdout=stream)
            if path.stat().st_size == length:
                return path
            time.sleep(2)
        raise RuntimeError(path)
    with ThreadPoolExecutor(workers) as pool:
        for path in pool.map(part, range(start, size, block)):
            with tmp.open("ab") as dst, path.open("rb") as src:
                shutil.copyfileobj(src,dst)
            path.unlink()


def fetch(size):
    if size not in ("0.6B", "8B", "1.7B", "4B"):
        raise ValueError(size)
    repo = "Qwen/Qwen3-" + size
    root = Path("models") / repo.split("/")[1].lower()
    root.mkdir(parents=True, exist_ok=True)
    manifest = root / "snapshot.json"
    curl = ["curl", "-fsSL", "--retry", "4", "--connect-timeout", "20"]
    if not manifest.exists():
        meta = json.loads(subprocess.check_output(curl + ["https://huggingface.co/api/models/" + repo + "?blobs=true"]))
        manifest.write_text(json.dumps(meta, indent=2))
    meta = json.loads(manifest.read_text())
    if meta["id"] != repo or len(meta["sha"]) != 40:
        raise ValueError("invalid snapshot metadata")
    def download(item):
        name = item["rfilename"]
        if "/" in name or not name.endswith((".json",".safetensors",".txt","LICENSE","README.md")):
            return
        path = root / name
        tmp = path.with_name(name + ".partial")
        if not path.exists() and (not tmp.exists() or tmp.stat().st_size < item["size"]):
            url = f'https://huggingface.co/{repo}/resolve/{meta["sha"]}/{name}'
            if item["size"] > 100000000:
                ranges(url,tmp,item["size"],curl)
            else:
                subprocess.run(curl + ["-C", "-", "-o", str(tmp), url], check=True)
        src = path if path.exists() else tmp
        h = hashlib.sha256() if "lfs" in item else hashlib.sha1(f'blob {item["size"]}\0'.encode())
        with src.open("rb") as f:
            for block in iter(lambda: f.read(4194304), b""):
                h.update(block)
        expected = item["lfs"]["sha256"] if "lfs" in item else item["blobId"]
        if h.hexdigest() != expected or src.stat().st_size != item["size"]:
            raise ValueError(f"hash mismatch {src}")
        if src == tmp:
            tmp.rename(path)
        print(path, "verified", flush=True)
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(download, meta["siblings"]))


if __name__ == "__main__":
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(fetch, sys.argv[1:] or ["0.6B","8B"]))
