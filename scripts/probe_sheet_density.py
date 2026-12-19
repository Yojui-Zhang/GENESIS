"""B17. Additional observation cost on the frozen B16 development failure."""
import argparse
import json
from pathlib import Path

from genesis_lite.gre.data import digest
from genesis_lite.gre.layers.directed import DirectedEdges
from genesis_lite.io import atomic_bytes
from probe_sheets import CACHE, EXE, probe, records


def main():
    p = argparse.ArgumentParser()
    p.add_argument("out", type=Path)
    p.add_argument("control", type=Path, help="B16 audit.json")
    p.add_argument("weights", type=Path, help="Parent of energy{seed}/links.bin")
    args = p.parse_args()
    sha = digest(args.control)
    control = json.loads(args.control.read_text())
    if not control["contour"] or control["binary"] != digest(EXE):
        p.error("expected B16 and matching decoder")
    name = "rand_1LEED0NHXS"
    row, = (r for r in records(CACHE, "val")[1] if r["id"] == name)
    args.out.mkdir(parents=True)
    cases = []
    scans = {}
    for seed, run in zip((17, 29, 43), control["runs"], strict=True):
        original, = run["results"]
        model = args.weights/f"energy{seed}/links.bin"
        if run["seed"] != seed or original["id"] != name or digest(model) != run["model"]:
            p.error("changed control or weights")
        for side in (64, 96, 128):
            folder = args.out/f"{seed}-{side}"
            folder.mkdir()
            data = probe(row, out=folder, side=side, links=False, boundary=False, model=model,
                         sha=run["model"], fan=True, rims=True, rescan=False,
                         rim_condition=lambda *_: ["--rim-contour"])
            if data["payload"] != scans.setdefault(side, data["payload"]):
                raise ValueError("different scans across seeds")
            if side == 64 and any(data.get(k) != original["control"][k] for k in
                                  ("pieces", "f5", "intersection_pairs", "nonmanifold_vertices")):
                raise ValueError("changed B16 baseline")
            if data["payload"]:
                payload = folder/name/"scan/crossings.bin"
                data["hits"] = len(DirectedEdges.read(payload, sha256=data["payload"]).fraction)
            if "rejected" not in data:
                data["fp"] = data["wrong_pairs"] + (data["open_truth"]-data["open_pred"])//2
            cases.append(dict(seed=seed, grid=side, model=run["model"], **data))
            print(seed, side, data.get("pieces"), data["f5"], data.get("rejected"), flush=True)
    if digest(args.control) != sha or digest(EXE) != control["binary"]:
        raise ValueError("changed experiment inputs")
    atomic_bytes(args.out/"audit.json", json.dumps(dict(control=sha, binary=control["binary"],
                 cases=cases), indent=2, allow_nan=False).encode())


if __name__ == "__main__":
    main()
