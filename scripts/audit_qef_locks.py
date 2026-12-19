"""B35. Compare locked native QEF proposals with the frozen B33 replay."""
import argparse
import json
from pathlib import Path
import struct
import subprocess
from time import monotonic

from audit_qef_samples import B33, replay
from genesis_lite.gre.data import digest
from genesis_lite.io import atomic_bytes
from probe_patch_qef import EXE, apply, measured_positions


def encode(link_digest, cells):
    return b"GQL1"+bytes.fromhex(link_digest)+b"".join(struct.pack("<3H", *c) for c in sorted(cells))


def main():
    parser = argparse.ArgumentParser()
    for key in ("base", "control", "out"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    args.out.mkdir()
    binary, start = digest(EXE), monotonic()
    cases = []
    for row, case, payload, links, top, mesh, moves in replay(args.base, args.control):
        if top.edges.side != 64:
            raise ValueError("unexpected lattice")
        cells = {tuple(m["cell"]) for m in moves if m["cell"][0] < 32}
        expected = [m for m in moves if m["cell"][0] >= 32]
        name = f'{row["seed"]}-{row["id"]}'
        mask, dest = args.out/(name+".gql"), args.out/name
        atomic_bytes(mask, encode(row["predicted"], cells))
        sha = digest(mask)
        subprocess.run([EXE, "decode", payload, dest, "--directed", "--sheet", "--links", links,
                        "--rim-tips", "--rim-contour", "--probe-qef", "--no-preview",
                        "--qef-lock", mask, "--qef-lock-sha", sha], check=True, timeout=120)
        log = json.loads((dest/"report.json").read_text())
        if (digest(dest/"mesh.obj") != case["mesh"] or log["qef_lock_sha256"] != sha
                or log["qef_locked_cells"] != len(cells) or log["qef_proposals"] != expected):
            raise ValueError("lock or replay mismatch")
        new, status = apply(mesh, expected, measured_positions(top), 2/63)
        if any((new.vertices[m["vertex"]] != mesh.vertices[m["vertex"]]).any()
               for m in moves if tuple(m["cell"]) in cells):
            raise ValueError("locked center drift")
        cases.append(dict(id=row["id"], seed=row["seed"], locked=len(cells), remaining=len(expected),
                          status=status, mask=sha, report=digest(dest/"report.json")))
    if digest(EXE) != binary:
        raise ValueError("changed decoder")
    atomic_bytes(args.out/"audit.json", json.dumps(dict(binary=binary, control=B33, cases=cases,
                 seconds=monotonic()-start), indent=2, allow_nan=False).encode())


if __name__ == "__main__":
    main()
