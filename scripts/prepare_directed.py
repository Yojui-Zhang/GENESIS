"""Prepare training-only GXD1 targets. Never expose source triangles to inference."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from functools import partial
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np

from form_quality import BIN, DATA, source_mesh
from genesis_lite.gre.data import digest
from genesis_lite.gre.layers.directed import DirectedEdges
from genesis_lite.gre.layers.forms import records
from genesis_lite.gre.layers.subsets import selection
from genesis_lite.io import atomic_bytes

EXE = BIN/"genesis-crossings"
AUDIT = Path("workspace/p2/reference/results.json")


def encode(row, *, out):
    name = row["source"]["id"]
    target = dict(id=name, mesh=row["hashes"]["mesh.npz"])
    with TemporaryDirectory(dir=out) as tmp:
        path = Path(tmp)/"triangles"
        source_mesh(row).triangles.astype("<f4").tofile(path)
        folder = Path(tmp)/"encoded"
        proc = subprocess.run([EXE, "scan", path, folder, "--directed", "--side", "64"],
                              capture_output=True, text=True, timeout=120)
        if proc.returncode:
            if proc.returncode == 1 and proc.stderr.strip():
                return dict(target, rejected=proc.stderr.strip())
            raise RuntimeError(proc)
        payload = folder/"crossings.bin"
        data = DirectedEdges.read(payload)
        if data.side != 64:
            raise ValueError("wrong resolution")
        target.update(shifted_bins=json.loads((folder/"report.json").read_text())["shifted_bins"],
                      sha256=digest(payload), edges=len(data.edges), events=len(data.fraction),
                      multiple=int(np.count_nonzero(np.diff(data.offsets)>1)))
        payload.rename(out/(name+".gxd"))
    return target


def main():
    p = argparse.ArgumentParser()
    p.add_argument("out", type=Path)
    a = p.parse_args()
    sources = [DATA/"manifest.json", AUDIT, EXE]
    hashes = [digest(path) for path in sources]
    train = records(DATA, "train")
    rows = [train[i] for i in selection(DATA, AUDIT, "clean")]
    a.out.mkdir(parents=True)
    with ThreadPoolExecutor(4) as pool:
        cases = list(pool.map(partial(encode, out=a.out), rows))
    if hashes != [digest(path) for path in sources]:
        raise ValueError("input changed")
    manifest = dict(format="directed-targets-v1", split="train", subset="clean", side=64,
                    data=hashes[0], audit=hashes[1], binary=hashes[2], records=cases)
    atomic_bytes(a.out/"manifest.json", json.dumps(manifest, indent=2, allow_nan=False).encode())
    print(len(cases), "training assets,", sum("rejected" in r for r in cases), "rejected")


if __name__ == "__main__":
    main()
