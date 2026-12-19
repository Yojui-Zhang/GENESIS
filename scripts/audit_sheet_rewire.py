"""B14–B16. Offline oracle only. Never pass source labels to a learned selector."""
import argparse
from collections import Counter
from itertools import combinations, islice
import hashlib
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
    from .audit_sheet_errors import arc_flags, graph, perimeter
else:
    from audit_sheet_errors import arc_flags, graph, perimeter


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


def replay(folder, payload, links, ref, row, top, contour=False):
    from probe_sheets import EXE, audit, sample
    from probe_rim_clearance import measured_positions, positions

    dest = folder/"output"
    proc = subprocess.run([EXE, "decode", payload, dest, "--directed", "--sheet",
                           "--no-preview", "--links", links, "--rim-tips", "--rim-contour" if contour else "--rim-clearance"],
                          capture_output=True, text=True, timeout=120)
    if proc.returncode:
        if proc.returncode != 1 or not proc.stderr.strip() or dest.exists():
            raise RuntimeError(proc)
        return dict(rejected=proc.stderr.strip())
    log = json.loads((dest/"report.json").read_text())
    if not log["explicit_links"] or (contour and "rim_contour" not in log):
        raise ValueError("missing explicit replay")
    positions(dest, measured_positions(top))
    mesh = trimesh.load_mesh(dest/"mesh.obj", process=False)
    mesh.vertices = mesh.vertices*row["scale"] + row["center"]
    r = float(np.mean(sample(ref, mesh)[0] <= 5))
    p = float(np.mean(sample(mesh, ref)[0] <= 5))
    return dict(contour=log.get("rim_contour"), reference_pieces=1, pieces=int(mesh.body_count), f5=2*p*r/max(p+r, 1e-15),
                ms=log["ms"], peak_kib=log["peak_kib"], **audit(mesh))


def swap_options(top, labels, locked=()):
    first, flags = arc_flags(top)
    use = (labels[top.hit[first]] != labels[top.mate[first]]) & ~flags["orientation"] & ~flags["blocked"]
    return [int(a) for a in first[use] if top.face[a] not in locked]


def swap(top, predicted, order, selected):
    """Selected keys are incidence rows of distinct legal source arcs."""
    result = predicted.copy()
    protected = set()
    for a in selected:
        lo, hi = np.searchsorted(top.face, [top.face[a], top.face[a]+1])
        local = top.hit[lo:hi]
        b = lo + np.searchsorted(local, top.mate[a])
        left, right = sorted((order[a], order[b]))
        for i in range(lo, hi):
            if result[i] <= top.hit[i]:
                continue
            j = lo + np.searchsorted(local, result[i])
            crosses = (left < order[i] < right) != (left < order[j] < right)
            if crosses or i in (a, b) or j in (a, b):
                if i in protected or j in protected:
                    return None
                result[i] = result[j] = -1
        result[a], result[b] = top.hit[b], top.hit[a]
        protected.update((a, b))
    return result


def inspect(root, row, out, partial, contour):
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
    baseline = {}
    if contour:
        replay(out, payload, predicted, ref, row, original)
        if digest(out/"output/mesh.obj") != digest(folder/"output/mesh.obj"):
            raise ValueError("baseline replay mismatch")
        control = out/"control"
        control.mkdir()
        baseline = replay(control, payload, predicted, ref, row, original, True)
        if baseline.get("pieces") != row["pieces"]:
            raise ValueError("control connectivity changed")
    ids = swap_options(top, labels) if partial else candidates(top, labels)
    edge = np.repeat(np.arange(len(top.edges.edges)), np.diff(top.edges.offsets))
    order, _ = perimeter(top, edge, top.edges.normal)
    raw = predicted.read_bytes()
    oracle = np.frombuffer(target.read_bytes(), np.uint8, offset=36)
    trials, ready = [], []
    for selection in islice(proposals(ids), 512):
        if partial and len(selection) > 2:
            break
        if partial:
            mate = swap(top, original.mate, order, selection)
            if mate is None:
                trials.append(dict(selection=selection, conflict=True))
                continue
        else:
            mate = np.where(np.isin(top.face, selection), top.mate, original.mate)
        trial = dict(selection=selection, **outcome(top, mate, labels, sizes))
        trials.append(trial)
        if not trial["split"] and not trial["lost"] and trial["pieces"] < (row["pieces"] if partial else 2):
            ready.append(trial)
    for replays, trial in enumerate(sorted(ready, key=lambda t: t["pieces"] != 1)[:8], 1):
        selection = trial["selection"]
        mate = (swap(top, original.mate, order, selection) if partial else
                np.where(np.isin(top.face, selection), top.mate, original.mate))
        change = mate != original.mate
        dest = out/str(replays)
        dest.mkdir()
        links = dest/"trial.gxl"
        ranks = np.frombuffer(raw, np.uint8, offset=36).copy()
        ranks[change] = np.where(mate[change] < 0, 255, oracle[change])
        atomic_bytes(links, raw[:36]+ranks.tobytes())
        test = read_topology(payload, links, payload_sha=row["payload"], links_sha=digest(links))
        if not np.array_equal(test.mate, mate):
            raise ValueError("replay mismatch")
        native = replay(dest, payload, links, ref, row, test)
        if "rejected" not in native and native["pieces"] != trial["pieces"]:
            raise ValueError("graph and mesh disagree")
        trial["native"] = native
        if contour:
            detail = dest/"detail"
            detail.mkdir()
            comparison = replay(detail, payload, links, ref, row, test, True)
            if comparison.get("pieces") != native.get("pieces"):
                raise ValueError("contour connectivity changed")
            trial["detail"] = comparison
    n = len(ids)
    return dict(control=baseline, id=name, clear=not row["reference"]["intersection_pairs"], pieces=row["pieces"],
                f5=row["f5"], candidates=ids, trials=trials,
                truncated=n*(n+1)//2 + int(not partial and n > 2) > len(trials))


def main():
    from probe_sheets import EXE
    from compare_sheet_fans import clean
    p = argparse.ArgumentParser()
    p.add_argument("out", type=Path)
    p.add_argument("scores", type=Path, nargs=3)
    p.add_argument("--partial", action="store_true", help="B15 atomic swaps")
    p.add_argument("--contour", action="store_true", help="B16 paired clear-source diagnostic")
    args = p.parse_args()
    if args.contour and not args.partial:
        p.error("B16 requires --partial")
    start = monotonic()
    binary = digest(EXE)
    manifests = [digest(path) for path in args.scores]
    args.out.mkdir(parents=True)
    reports = []
    models = {
        17: '2bbca6574a453edef6a5f7a69ab689a58e398d40a96b8cac084204bc1e3c7c7e',
        29: 'c246593a43f8a61fe13a6e98c00d7b1ee94b85d69be9d6bd0b4d4e3e0482690f',
        43: '61cb7484af47c435327fb08c85cc700b48cc80b1aeccb349d0d62d81e3408e32'}
    cohort = None
    for seed, path in zip((17, 29, 43), args.scores):
        doc = json.loads(path.read_text())
        keys = [(r["id"], r["source"], r["payload"]) for r in doc["cases"]]
        fingerprint = hashlib.sha256(json.dumps([(k, src) for k, src, _ in keys],
                                                separators=(",", ":")).encode()).hexdigest()
        if fingerprint != doc["cohort"]:
            p.error("changed validation cohort")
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
            elif args.contour and row["reference"]["intersection_pairs"]:
                counts["excluded_source_intersections"] += 1
            elif row["reference_pieces"] != 1 or row["pieces"] <= 1:
                counts["untouched"] += 1
            else:
                result = inspect(path.parent, row, args.out/f'{seed}-{row["id"]}', args.partial, args.contour)
                results.append(result)
                native = [t["native"] for t in result["trials"] if "native" in t]
                result["reachable"] = any(clean(r) and r["f5"] >= .98 for r in native)
                counts["reachable"] += int(result["reachable"])
                counts["split"] += 1
        reports.append(dict(seed=seed, model=doc["model"], counts=counts, results=results))
        print(seed, counts, flush=True)
    if digest(EXE) != binary or manifests != [digest(path) for path in args.scores]:
        raise ValueError("inputs changed")
    atomic_bytes(args.out/"audit.json", json.dumps(dict(contour=args.contour, partial=args.partial, binary=binary, scores=manifests, runs=reports,
                 seconds=monotonic()-start), allow_nan=False, indent=2).encode())


if __name__ == "__main__":
    main()
