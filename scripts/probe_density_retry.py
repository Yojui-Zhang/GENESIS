"""B20. Run the fixed development policy on the earlier B11 validation batch."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
from time import monotonic

from compare_density import accept, change, evidence_digest, retry, summary
from genesis_lite.gre.data import digest
from genesis_lite.io import atomic_bytes
from probe_density_cohort import measure
from probe_rim_clearance import cohort, VALIDATION
from probe_sheets import EXE


def attempt(job):
    row, seed, root, model, sha, old = job

    def run(side):
        return measure((row, seed, side, root, model, sha), data_dir=VALIDATION)

    low = run(64)
    for key in ("source", "payload", "predicted", "mesh", "rejected", "pieces", "f5", "reference"):
        if low.get(key) != old.get(key):
            raise ValueError(f"B11 mismatch {row['id']} {seed} {key}")
    if low["reference_pieces"] != 1:
        raise ValueError("outside single-component task")
    if not retry(low, single=True, rescan=True, unlocked=True):
        return low, None
    high = run(128)
    if any(high[k] != low[k] for k in ("source", "reference", "reference_pieces", "model")):
        raise ValueError("different source or model")
    return low, high


def report(pairs):
    low = [a for a, _ in pairs]
    extra = [b for _, b in pairs if b is not None]
    selected = [b if b is not None and accept(b) else a for a, b in pairs]
    base = summary(low, low)
    final = summary(selected, low+extra)
    changes = change(low, selected)
    passed = (not changes["losses"] and not changes["new_rejects"] and not changes["new_intersections"]
              and final["clean"] > base["clean"] and final["clear_clean"] > base["clear_clean"]
              and final["nonmanifold"] <= base["nonmanifold"]
              and final["clear_f5"] >= .98 and final["clear_rejects"] == 0)
    return dict(A=base, C=final, quality=passed, cost=final["total_ms"] <= 2*base["total_ms"],
                retries=len(extra), fallback=[b["id"] for b in extra if not accept(b)], **changes)


def main():
    p = argparse.ArgumentParser()
    for key in ("train", "weights", "b11", "development", "out"):
        p.add_argument(key, type=Path)
    args = p.parse_args()
    development_sha = digest(args.development)
    dev = json.loads(args.development.read_text())
    if (digest(args.train) != "925fee1d08b08bbb07a1a575830a9a1d58837b2f7e82cc2e2ca3bbf388c9e1a4"
            or evidence_digest(dev) != "28a95c2b1b2b05495d03149184094ecff6f13ba01400410166aea961796a1038"):
        p.error("expected original training and B18 manifests")
    start = monotonic()
    data, index = cohort("batch01", json.loads(args.train.read_text())["cases"])
    if any({r[k] for r in data} & {r[k] for r in dev["cases"]} for k in ("id", "source")):
        p.error("development overlap")
    inputs = {EXE: dev["binary"], args.train: digest(args.train), args.development: development_sha}
    jobs = []
    for seed in (17, 29, 43):
        path = args.b11/f"batch{seed}/tips/scores.json"
        model = args.weights/f"energy{seed}/links.bin"
        inputs[path] = digest(path)
        old = json.loads(path.read_text())
        if (old["binary"] != dev["binary"] or old["cohort"] != index or old["seed"] != seed
                or not old["rim_contour"] or old["model"] != next(r["model"] for r in dev["cases"] if r["seed"] == seed)):
            p.error("B11 mismatch")
        inputs[model] = old["model"]
        before = {r["id"]: r for r in old["cases"]}
        for row in data:
            jobs.append((row, seed, args.out, model, old["model"], before[row["id"]]))
    if any(digest(k) != v for k, v in inputs.items()):
        p.error("changed files")
    args.out.mkdir(parents=True)
    for seed in (17, 29, 43):
        for side in (64, 128):
            (args.out/f"{seed}-{side}").mkdir()
    results, scans = {}, {}
    with ProcessPoolExecutor(4) as pool:
        for low, high in pool.map(attempt, jobs):
            for r in (low, high):
                if r and scans.setdefault((r["id"], r["grid"]), r["payload"]) != r["payload"]:
                    raise ValueError("different scans across seeds")
            group = results.setdefault(low["seed"], [])
            group.append((low, high))
            if len(group) % 50 == 0 or len(group) == len(data):
                print(low["seed"], len(group), round(monotonic()-start, 2), flush=True)
    if any(digest(k) != v for k, v in inputs.items()):
        raise ValueError("input drift")
    runs = [dict(seed=s, pairs=pairs, **report(pairs)) for s, pairs in results.items()]
    doc = dict(inputs={str(k): v for k, v in inputs.items()}, cohort=index, seconds=monotonic()-start, runs=runs)
    atomic_bytes(args.out/"audit.json", json.dumps(doc, indent=2, allow_nan=False).encode())


if __name__ == "__main__":
    main()
