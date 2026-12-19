"""B34. Separate fixed correspondence, area weighting and resampling in B33."""
import argparse
import json
from pathlib import Path
from time import monotonic

import igl
import numpy as np
import trimesh

from genesis_lite.gre.data import digest
from genesis_lite.gre.layers.face_links import read_topology
from genesis_lite.io import atomic_bytes
from probe_patch_qef import apply, measured_positions, VALIDATION

B33 = "a4b480a3f7e6ec10120e27f307a2c023f766c5df6f2a9ae7001d9d27253bf283"


def replay(base, control):
    if digest(control) != B33:
        raise ValueError("changed B33")
    doc = json.loads(control.read_text())
    if digest(base) != doc["inputs"][0]:
        raise ValueError("changed B20")
    rows = {(x["seed"], x["id"]): x for r in json.loads(base.read_text())["runs"] for x, _ in r["pairs"]}
    for case in doc["cases"]:
        seed, name = case["seed"], case["id"]
        row = rows.pop((seed, name))
        path = control.parent/f"{seed}-{name}"
        folder = base.parent/f"{seed}-64"/name
        payload, links = folder/"scan/crossings.bin", folder/"output/predicted.gxl"
        if (case["status"] != "measured" or digest(path/"mesh.obj") != case["mesh"]
                or digest(path/"report.json") != case["report"] or row["source"] != case["source"]):
            raise ValueError("invalid B33 replay")
        top = read_topology(payload, links, payload_sha=row["payload"], links_sha=row["predicted"])
        mesh = trimesh.load_mesh(path/"mesh.obj", process=False)
        moves = json.loads((path/"report.json").read_text())["qef_proposals"]
        yield row, case, payload, links, top, mesh, moves


def within(points, mesh):
    sq = igl.point_mesh_squared_distance(points, mesh.vertices, mesh.faces)[0]
    if not np.isfinite(sq).all() or (sq < 0).any():
        raise ValueError("invalid distances")
    return np.sqrt(sq)*1000 <= 5


def transport(old, new, points, faces):
    if not np.array_equal(old.faces, new.faces):
        raise ValueError("changed face identity")
    bary = trimesh.triangles.points_to_barycentric(old.triangles[faces], points, method="cross")
    restored = np.einsum("ij,ijk->ik", bary, old.triangles[faces])
    if not np.allclose(points, restored, atol=1e-10, rtol=0):
        raise ValueError("unstable barycentric coordinates")
    return (np.einsum("ij,ijk->ik", bary, new.triangles[faces]),
            new.area_faces[faces]/old.area_faces[faces])


def compare(old, new, ref):
    def sample(mesh):
        return trimesh.sample.sample_surface(mesh, 8192, seed=291)

    def f5(r, p):
        return float(2*r*p/max(r+p, 1e-15))

    def changes(a, b):
        return dict(lost=int((a & ~b).sum()), recovered=int((~a & b).sum()))

    source, _ = sample(ref)
    points, faces = sample(old)
    moved, weights = transport(old, new, points, faces)
    r0, r1 = within(source, old), within(source, new)
    p0, p1 = within(points, ref), within(moved, ref)
    p2 = within(sample(new)[0], ref)
    return dict(before=f5(r0.mean(), p0.mean()), fixed=f5(r1.mean(), p1.mean()),
                weighted=f5(r1.mean(), np.average(p1, weights=weights)), after=f5(r1.mean(), p2.mean()),
                forward=changes(r0, r1), reverse=changes(p0, p1))


def main():
    parser = argparse.ArgumentParser()
    for key in ("base", "control", "out"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("new report required")
    start = monotonic()
    cases = []
    for row, case, _, _, top, old, moves in replay(args.base, args.control):
        new, status = apply(old, moves, measured_positions(top), 2/(top.edges.side-1))
        source = VALIDATION/(row["id"]+".npz")
        if status != "measured" or digest(source) != row["source"]:
            raise ValueError("changed candidate or reference")
        with np.load(source, allow_pickle=False) as data:
            ref = trimesh.Trimesh(data["v"], data["f"], process=False)
        for mesh in (old, new):
            mesh.vertices = mesh.vertices*row["scale"]+row["center"]
        result = compare(old, new, ref)
        if any(abs(result[k]-case[k]["f5"]) > 1e-12 for k in ("before", "after")):
            raise ValueError("changed F5")
        cases.append(dict(id=row["id"], seed=row["seed"], **result))
    atomic_bytes(args.out, json.dumps(dict(control=B33, cases=cases, seconds=monotonic()-start),
                                      indent=2, allow_nan=False).encode())


if __name__ == "__main__":
    main()
