"""Reproduce the locked GSO layer split without touching old caches."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from functools import partial
import json
from pathlib import Path

from fetch_gso import fetch
from genesis_lite.io import atomic_bytes

ROOT = Path("workspace/p2/gso")
LOCK = Path("configs/gso_layers.lock.json")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers", type=int, default=6, choices=range(1, 13))
    parser.add_argument("--initialize-lock", action="store_true", help="Only for the first acquisition")
    args = parser.parse_args()
    if LOCK.exists() == args.initialize_lock:
        parser.error("Missing lock, or attempting to reinitialize an existing lock")
    groups = json.loads(Path("configs/gso_layers.json").read_text())
    jobs = [(split, family, name) for split, families in groups.items()
            for family, names in families.items() for name in names]
    names = {job[2] for job in jobs}
    old = [row for tag in ("pilot", "shells")
           for row in json.loads(Path(f"configs/gso_{tag}.lock.json").read_text())]
    if len(names) != len(jobs) or names.intersection(row["id"] for row in old):
        raise ValueError("Duplicate ID or overlap with an older study")
    ROOT.mkdir(parents=True, exist_ok=True)
    results = {}
    errors = {}
    with ThreadPoolExecutor(args.workers) as pool:
        work = {pool.submit(partial(fetch, root=ROOT), job): job for job in jobs}
        for f in as_completed(work):
            name = work[f][2]
            try:
                results[name] = f.result()
            except Exception as exc:
                errors[name] = str(exc)
                print("FAILED", name, exc, flush=True)
    if errors:
        raise ValueError(f"{len(errors)} fetch failures, no manifest written")
    rows = [results[job[2]] for job in jobs]
    if len({r["mesh_sha256"] for r in old + rows}) != len(old) + len(rows):
        raise ValueError("Duplicate OBJ")
    payload = json.dumps(rows, indent=2).encode()
    if args.initialize_lock:
        with LOCK.open("xb") as out:
            out.write(payload)
    elif rows != json.loads(LOCK.read_text()):
        raise ValueError("Snapshot changed")
    atomic_bytes(ROOT / "sources.json", payload)


if __name__ == "__main__":
    main()
