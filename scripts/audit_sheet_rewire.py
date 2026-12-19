"""B14. Offline oracle only. Never pass source labels to a learned selector."""
import argparse
from collections import Counter
from itertools import combinations, islice
import json
from pathlib import Path
import subprocess
from time import monotonic

import numpy as np
import trimesh

from genesis_lite.gre.data import digest
from genesis_lite.gre.layers.face_links import read_topology, write_links
from genesis_lite.io import atomic_bytes
if __package__:
    from .audit_sheet_errors import arc_flags, graph
else:
    from audit_sheet_errors import arc_flags, graph


def candidates(top, labels, locked=()):
    first, flags = arc_flags(top)
    bridge = labels[top.hit[first]] != labels[top.mate[first]]
    invalid = top.face[first[~flags["legal"]]]
    return sorted(set(map(int, top.face[first[bridge]])) - set(invalid) - set(locked))


def proposals(ids):
    ids = tuple(ids)
    yield from combinations(ids, 1)
    yield from combinations(ids, 2)
    if len(ids) > 2:
        yield ids


def outcome(top, mate, labels, sizes):
    new, counts = graph(top.hit, mate, len(labels))
    # Every originally visible component must map to exactly one component.
    low = np.full(len(sizes), len(labels))
    high = np.full(len(sizes), -1)
    np.minimum.at(low, labels, new)
    np.maximum.at(high, labels, new)
    split = int(np.count_nonzero(low != high))
    lost = int(np.count_nonzero((sizes[labels] > 1) & (counts[new] == 1)))
    return dict(split=split, lost=lost, pieces=int(np.sum(counts > 1)))


def replay(folder, payload, links, ref, row, top):
    from probe_sheets import EXE, audit, sample
    from probe_rim_clearance import measured_positions, positions

    dest = folder/"output"
    proc = subprocess.run([EXE, "decode", payload, dest, "--directed", "--sheet",
                           "--no-preview", "--links", links, "--rim-tips", "--rim-clearance"],
                          capture_output=True, text=True, timeout=120)
    if proc.returncode:
        if proc.returncode != 1 or not proc.stderr.strip() or dest.exists():
            raise RuntimeError(proc)
        return dict(rejected=proc.stderr.strip())
    log = json.loads((dest/"report.json").read_text())
    if not log["explicit_links"]:
        raise ValueError("missing explicit replay")
    positions(dest, measured_positions(top))
    mesh = trimesh.load_mesh(dest/"mesh.obj", process=False)
    mesh.vertices = mesh.vertices*row["scale"] + row["center"]
    r = float(np.mean(sample(ref, mesh)[0] <= 5))
    p = float(np.mean(sample(mesh, ref)[0] <= 5))
    return dict(reference_pieces=1, pieces=int(mesh.body_count), f5=2*p*r/max(p+r, 1e-15),
                ms=log["ms"], peak_kib=log["peak_kib"], **audit(mesh))


def inspect(root, row, out):
    from wear_samples import DATA

    name = row["id"]
    if not name.isascii() or not name.replace("_", "").isalnum():
        raise ValueError("invalid case ID")
    folder = root/name
    payload = folder/"scan/crossings.bin"
    predicted = folder/"output/predicted.gxl"
    source = DATA/(name+".npz")
    if digest(source) != row["source"]:
        raise ValueError("changed reference")
    out.mkdir()
    with np.load(source, allow_pickle=False) as data:
        ref = trimesh.Trimesh(data["v"], data["f"], process=False)
    if ref.body_count != 1:
        raise ValueError("single-component sources only")
    original = read_topology(payload, predicted, payload_sha=row["payload"], links_sha=row["predicted"])
    target = out/"oracle.gxl"
    write_links((ref.vertices-row["center"])/row["scale"], ref.faces, payload, target)
    top = read_topology(payload, target, payload_sha=row["payload"], links_sha=digest(target))
    labels, sizes = graph(top.hit, original.mate, len(top.edges.fraction))
    if np.sum(sizes > 1) != row["pieces"]:
        raise ValueError("baseline connectivity mismatch")
    ids = candidates(top, labels)
    raw = predicted.read_bytes()
    oracle = np.frombuffer(target.read_bytes(), np.uint8, offset=36)
    trials = []
    replays = 0
    for faces in islice(proposals(ids), 513):
        if len(trials) == 512:
            break
        change = np.isin(top.face, faces)
        mate = np.where(change, top.mate, original.mate)
        trial = dict(faces=faces, **outcome(top, mate, labels, sizes))
        trials.append(trial)
        if trial["split"] or trial["lost"] or trial["pieces"] != 1 or replays >= 8:
            continue
        replays += 1
        dest = out/str(replays)
        dest.mkdir()
        links = dest/"trial.gxl"
        ranks = np.frombuffer(raw, np.uint8, offset=36).copy()
        ranks[change] = oracle[change]
        atomic_bytes(links, raw[:36]+ranks.tobytes())
        test = read_topology(payload, links, payload_sha=row["payload"], links_sha=digest(links))
        if not np.array_equal(test.mate, mate):
            raise ValueError("replay mismatch")
        trial["native"] = replay(dest, payload, links, ref, row, test)
    n = len(ids)
    return dict(id=name, clear=not row["reference"]["intersection_pairs"], pieces=row["pieces"],
                f5=row["f5"], candidates=ids, trials=trials,
                truncated=n*(n+1)//2 + int(n > 2) > len(trials))


def main():
    from probe_sheets import EXE
    from compare_sheet_fans import clean
    p = argparse.ArgumentParser()
    p.add_argument("out", type=Path)
    p.add_argument("scores", type=Path, nargs=3)
    args = p.parse_args()
    start = monotonic()
    binary = digest(EXE)
    manifests = [digest(path) for path in args.scores]
    args.out.mkdir(parents=True)
    reports = []
    models = {17: '2bbca6574a453edef6a5f7a69ab689a58e398d40a96b8cac084204bc1e3c7c7e', 29: 'c246593a43f8a61fe13a6e98c00d7b1ee94b85d69be9d6bd0b4d4e3e0482690f', 43: '61cb7484af47c435327fb08c85cc700b48cc80b1aeccb349d0d62d81e3408e32'}
    cohort = None
    for seed, path in zip((17, 29, 43), args.scores):
        doc = json.loads(path.read_text())
        keys = [(r["id"], r["source"], r["payload"]) for r in doc["cases"]]
        if cohort is None:
            cohort = keys
        if (doc["model"] != models[seed] or doc["cohort"] != "09bd764b4cad926fcb1778fadc7223db9fd22ba7d0cdfb4ae920c6644f502985"
                or keys != cohort or len(set(keys)) != 20 or len(keys) != 20 or doc["binary"] != binary
                or not all(doc[k] for k in ("fan_guard", "rim_tips", "rim_clearance"))
                or doc["links"] or doc["rescan"] or doc["boundary"] or doc["side"] != 64):
            p.error("expected matched B12 baseline scores")
        counts = Counter()
        results = []
        for row in doc["cases"]:
            if "rejected" in row:
                counts["rejected"] += 1
            elif row["reference_pieces"] != 1 or row["pieces"] <= 1:
                counts["untouched"] += 1
            else:
                result = inspect(path.parent, row, args.out/f'{seed}-{row["id"]}')
                results.append(result)
                native = [t["native"] for t in result["trials"] if "native" in t]
                result["reachable"] = any(clean(r) and r["f5"] >= .98 for r in native)
                counts["reachable"] += int(result["reachable"])
                counts["split"] += 1
        reports.append(dict(seed=seed, model=doc["model"], counts=counts, results=results))
        print(seed, counts, flush=True)
    if digest(EXE) != binary or manifests != [digest(path) for path in args.scores]:
        raise ValueError("inputs changed")
    atomic_bytes(args.out/"audit.json", json.dumps(dict(binary=binary, scores=manifests, runs=reports,
                 seconds=monotonic()-start), allow_nan=False, indent=2).encode())


if __name__ == "__main__":
    main()
