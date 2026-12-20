"""Offline boundary, volume and mesh quality checks for WF3b."""
import json
from pathlib import Path
import sys

import numpy as np
import trimesh


def check(folder, row):
    name = row["id"]
    mesh = trimesh.load_mesh(Path("workspace/ed/e4b") / name / "support/candidate/mesh.obj",
                             process=False)
    with (folder / (name + ".bin")).open("rb") as f:
        n, m = np.fromfile(f, ">u4", 2)
        if not (0 < n < 200000 and 0 < m < 1000000):
            raise ValueError("invalid size")
        x = np.fromfile(f, ">f8", 3*int(n)).reshape(n, 3)
        t = np.fromfile(f, ">i4", 4*int(m)).reshape(m, 4)
        if f.read(1) or t.min() < 0 or t.max() >= n or m != row["cells"]:
            raise ValueError("invalid volume data")
    np.testing.assert_array_equal(x[:len(mesh.vertices)], mesh.vertices)
    # Orient each opposite face geometrically, independent of local tet order.
    p = x[t]
    vol = np.linalg.det(p[:, 1:] - p[:, :1])/6
    if not np.all(vol > 0):
        raise ValueError("nonpositive tet")
    faces = t[:, [[1, 2, 3], [0, 2, 3], [0, 1, 3], [0, 1, 2]]].reshape(-1, 3)
    sides = x[faces]
    normals = np.cross(sides[:, 1]-sides[:, 0], sides[:, 2]-sides[:, 0])
    inward = np.einsum("ij,ij->i", normals, p.reshape(-1, 3)-sides[:, 0]) > 0
    faces[inward] = faces[inward, ::-1]
    ordered = np.sort(faces, axis=1)
    _, first, inv, counts = np.unique(ordered, axis=0, return_index=True,
                                        return_inverse=True, return_counts=True)
    # An even permutation of the sorted vertices preserves orientation.
    i, j, k = faces.T
    positive = ((i < j).astype(int) + (j < k) + (k < i)) == 2
    balance = np.bincount(inv.ravel(), weights=np.where(positive, 1, -1))
    if counts.max() > 2 or np.any(balance[counts == 2]):
        raise ValueError("invalid interior incidence")

    def canonical(a):
        a = np.take_along_axis(a, (a.argmin(axis=1)[:, None]+np.arange(3)) % 3, axis=1)
        return a[np.lexsort(a.T[::-1])]

    np.testing.assert_array_equal(canonical(faces[first[counts == 1]]), canonical(mesh.faces))
    np.testing.assert_allclose(vol.sum(), mesh.volume, rtol=1e-9, atol=0)
    np.testing.assert_allclose(.1*np.average(p.mean(axis=1), axis=0, weights=vol),
                               .1*mesh.center_mass, rtol=0, atol=1e-9)
    length2 = sum(((p[:, i]-p[:, j])**2).sum(1) for i in range(4) for j in range(i))
    q = 12*(3*vol)**(2/3)/length2
    np.testing.assert_allclose(q.min(), row["qmin"], rtol=1e-7, atol=0)
    if np.sum(q < .01) != row["thin"]:
        raise ValueError("quality mismatch")
    # For a fixed face the optimum apex lies above its centroid, h²=2S/9.
    s = np.sum((mesh.triangles-np.roll(mesh.triangles, 1, axis=1))**2, axis=(1, 2))
    upper = 6*(mesh.area_faces*np.sqrt(2*s/9))**(2/3)/s
    print(name, "elements", m, "q_min", q.min(), "thin", row["thin"],
          "worst_face_bound", upper.min(), "infeasible_faces", np.flatnonzero(upper < .01).tolist())


def main(folder):
    rows = [json.loads(s) for s in (folder / "native.jsonl").read_text().splitlines()]
    manifest = json.loads(Path("workspace/ed/e4b/scores.json").read_text())
    if ([r["id"] for r in rows] != [r["id"] for r in manifest["rows"]] or len(rows) != 54
            or any(r["geometry"] != "PASS" for r in rows)):
        raise ValueError("incomplete geometry audit")
    primary = [r for r in rows if r["id"].endswith("-flat-0")]
    if len(primary) != 3:
        raise ValueError("missing primary case")
    for row in primary:
        check(folder, row)
    print("geometry PASS", len(rows), "volume_error", max(r["volume_error"] for r in rows),
          "quality_failures", sum(r["thin"] > 0 for r in rows))
    print("unconditioned linear tets:", "HOLD" if any(r["thin"] for r in primary) else "eligible")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
