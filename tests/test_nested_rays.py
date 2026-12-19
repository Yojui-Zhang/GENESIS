from pathlib import Path
import subprocess

import numpy as np
import pytest

from genesis_lite.gre.data import digest
from scripts.probe_nested_rays import EXE, HIT, mask, sample

SCAN = Path("build/runtime/bin/genesis-crossings")
pytestmark = pytest.mark.skipif(not (EXE.exists() and SCAN.exists()), reason="build native runtime first")


@pytest.fixture
def source(tmp_path):
    v = np.array([[-.7, -.7, 0], [.7, -.7, 0], [.7, .7, 0], [-.7, .7, 0]], dtype="<f4")
    f = [[0, 1, 2], [0, 2, 3]]
    raw = tmp_path/"raw"
    np.concatenate((v[f], v[f][:, ::-1]+np.float32(.01))).tofile(raw)
    dest = tmp_path/"base"
    subprocess.run([SCAN, "scan", raw, dest, "--directed", "--side", "16"], check=True)
    return raw, dest/"crossings.bin"


def test_nested_mask_and_layers(tmp_path, source):
    n = 16
    ids = mask(n)
    assert len(ids) == 3*(29**2-14**2)
    sub = mask(n, np.array([[7.5, 7.5, 7.5]]))
    assert set(sub) < set(ids)
    _, full = sample(tmp_path/"all", *source, n, ids)
    report, local = sample(tmp_path/"local", *source, n, sub)
    assert len(local) == len(sub) > report["occupied"] > 0
    for k, raw in local.items():
        assert raw == full[k]
        if raw:
            hits = np.frombuffer(raw, HIT)
            assert hits["normal"][:, 2].tolist() == [1, -1]
            np.testing.assert_allclose(hits["t"], np.array([7.5, 7.575])-.00004377, atol=1e-8, rtol=0)
    assert all(not (k//31 % 31 % 2 == k % 31 % 2 == 0) for k in ids)


@pytest.mark.parametrize("error", ["duplicate", "inherited", "parent", "changed", "budget", "mask", "outer"])
def test_refuse_invalid_request(tmp_path, source, error):
    raw, parent = source
    ids = {"duplicate": [32, 32], "inherited": [64], "outer": [31]}.get(error, [32])
    keys = tmp_path/"keys"
    np.array(ids, "<u4").tofile(keys)
    if error == "changed":
        triangles = np.fromfile(raw, "<f4").reshape(-1, 3)
        triangles[:, 2] += .1
        triangles.tofile(raw)
    dest = tmp_path/"out"
    run = subprocess.run([EXE, raw, digest(raw), parent, "0"*64 if error == "parent" else digest(parent),
                          keys, "0"*64 if error == "mask" else digest(keys), dest,
                          "1" if error == "budget" else "100000"], capture_output=True)
    assert run.returncode == 1 and not dest.exists() and not list(tmp_path.glob("out.stage-*"))


def test_paths_are_not_layer_authority():
    from scripts.audit_nested_paths import path_counts
    old = np.array([[0., 0, 0], [1., 0, 0]])
    new = np.array([[.5, 0, 0]])
    up = np.array([[0., 0, 1]])
    def check():
        return path_counts(old, np.vstack((up, up)), np.array([0, 1]), 0, new, up)

    # A real opening and a missing observation on a flat sheet can have
    # identical point samples. This counterexample rules out auto-joining.
    assert check()["paths"] == {"1": 1}
    assert "authorized" not in check()
    old[1, 2] = .05
    assert check()["complete"]  # Independent parallel sheet, false positive.
    assert not path_counts(old, np.vstack((up, -up)), np.array([0, 1]), 0, new, up)["complete"]
    old[1, 2] = .5
    assert not check()["complete"]
    assert "unknown" in path_counts(old, np.vstack((up, up)), np.array([0, 1]), 0,
                                    np.repeat(new, 1000, axis=0), np.repeat(up, 1000, axis=0))


def test_indexed_paths_require_local_shared_edges():
    from scripts.audit_indexed_seams import local_labels, hit_face
    v = np.array([[0., 0, 0], [1, 0, 0], [0, 1, 0], [1, 1, 0]])
    def connected(vertices, faces, high=2.):
        labels = local_labels(vertices, np.array(faces), np.full(3, -.1), np.full(3, high))
        return labels[0] == labels[1]

    pair = [[0, 1, 2], [2, 1, 3]]
    assert connected(v, pair)
    assert not connected(v, pair, .4)
    assert not connected(v, pair + [[1, 2, 0]])
    for dz in [0, .05]:
        vertices = np.vstack((v, v+[0, 0, dz]))
        assert not connected(vertices, [[0, 1, 2], [6, 5, 7]])
        assert not connected(vertices, [[0, 1, 2], [2, 5, 7]])
    p, up = np.array([.25, .25, .5/65536]), np.array([0., 0, 1])
    assert hit_face(v[pair], p, 2, up) == 0
    assert hit_face(v[pair], p, 2, -up) is None
    assert hit_face(v[pair+pair], p, 2, up) is None


def test_layer_proposals_abstain_and_do_not_bind_identity():
    from scripts.audit_layer_matches import propose
    p = np.zeros(3)
    up = np.array([0., 0., 1.])
    points = np.array([[.1, 0., .01], [.4, 0., 0.]])
    normals = np.tile(up, (2, 1))
    assert propose(p, 2, up, points, normals) == dict(A=0, B=1, C=0)
    normals[0] *= -1
    assert propose(p, 2, up, points, normals) == dict(A=0, B=1, C=1)
    points[0] = [-.4, 0., 0.]
    normals[0] = up
    assert all(x is None for x in propose(p, 2, up, points, normals).values())
    # Coplanar accessories can match perfectly. Output indices carry no authority.
    assert propose(p, 2, up, points[:1], normals[:1]) == dict(A=0, B=0, C=0)


def test_interior_split_and_collision_fallback():
    import trimesh
    from scripts.probe_patch_insert import select, subdivide, eligible
    tri = np.array([[0., 0., 0.], [1., 0., 0.], [0., 1., 0.]])
    mesh = trimesh.Trimesh(tri, [[0, 1, 2]], process=False)
    point = np.array([.3, .3, .08])
    up = np.array([0., 0., 1.])
    assert select(mesh, 0, point, up, 1) == (0, "accepted")
    assert select(mesh, 0, point, -up, 1)[0] is None
    assert select(mesh, 0, np.array([.5, .5, .02]), up, 1)[0] is None
    assert eligible(mesh, subdivide(mesh, {0: point}))
    sheets = trimesh.Trimesh(np.vstack((tri, tri+[0, 0, .04])), [[0, 1, 2], [3, 4, 5]], process=False)
    assert not eligible(sheets, subdivide(sheets, {0: point}))


def test_projection_distinguishes_open_rim_and_independent_overlapping_sheet():
    import trimesh
    from scripts.probe_patch_insert import nearest
    square = np.array([[-1., -1., 0.], [1., -1., 0.], [1., 1., 0.], [-1., 1., 0.]])
    vertices = np.vstack([square, square*.5, square+[0, 0, .05]])
    faces = []
    for i in range(4):
        j = (i+1)%4
        faces.extend([[i, j, j+4], [i, j+4, i+4]])
    mesh = trimesh.Trimesh(vertices, faces+[[8, 10, 9], [8, 11, 10]], process=False)
    query, up = np.array([.1, 0., .04]), np.array([0., 0., 1.])
    ring = nearest(mesh, np.arange(8), query, up, 1)
    lid = nearest(mesh, np.arange(8, 10), query, up, 1)
    assert ring["rim"] and ring["dot"] > 0 and ring["distance"] > .4
    assert not lid["rim"] and lid["dot"] < 0 and lid["distance"] < .02


def test_fragment_winding_and_projected_support():
    import trimesh
    from scripts.probe_patch_insert import support, winding
    points = [[0., 0., 0.], [1., 0., 0.], [0., 1., 0.], [1., 1., 0.]]
    ids = np.arange(2)
    mesh = trimesh.Trimesh(points, [[0, 1, 2], [2, 1, 3]], process=False)
    up = np.array([0., 0., 1.])
    q = np.array([.8, .8, 0.])
    assert winding(mesh, ids) == dict(rim=4, conflict=0, nonmanifold=0, fold=0)
    assert not support(mesh, ids[:1], q, up, 1)["covered"]
    assert support(mesh, ids, q, up, 1) == dict(covered=True, aligned=True, opposite=False)
    assert not support(mesh, ids, q+.3*up, up, 1)["covered"]
    mesh.faces[1] = [1, 2, 3]
    assert winding(mesh, ids)["conflict"] == 1 and not winding(mesh, ids)["fold"]
    assert support(mesh, ids, q, up, 1)["opposite"]
    mesh.faces[1] = [2, 1, 3]
    mesh.vertices[3] = [.2, .2, .2]
    assert winding(mesh, ids)["fold"] == 1 and not winding(mesh, ids)["conflict"]


def test_tangent_extent_keeps_holes_and_collapsed_projections():
    from scripts.fragment_extent import extent
    up = np.array([0., 0., 1.])
    origin = np.zeros(3)
    square = np.array([[-1., -1., 0.], [1., -1., 0.], [1., 1., 0.], [-1., 1., 0.]])
    ring = np.vstack((square, square*.5))
    faces = []
    for i in range(4):
        j = (i+1)%4
        faces.extend([[i, j, j+4], [i, j+4, i+4]])
    assert extent(ring[faces], origin, up, .5) == dict(hull=0., union=1., collapsed=0)
    line = np.array([[[1., -1., 1.], [1., 1., 3.], [1., 0., 2.]]])
    assert extent(line, origin, up, 1) == dict(hull=1., union=1., collapsed=1)
    line[:, :, 1] = 0
    assert extent(line, origin, up, 1) == dict(hull=1., union=1., collapsed=1)
    tri = np.array([[[-1., -1., 2.], [1., -1., 0.], [0., 1., 0.]]])
    assert extent(tri, origin, up, 1) == dict(hull=0., union=0., collapsed=0)
    assert extent(tri, origin, np.array([1., 0., 1.]), 1)["union"] == 0.


def test_independent_sample_cannot_prove_identity():
    from scripts.audit_layer_matches import propose
    up = np.array([0., 0., 1.])

    def check(*points):
        return propose(np.zeros(3), 2, up, np.array(points, dtype=float),
                       np.tile(up, (len(points), 1)), triangle=True)

    a = [.2, 0, 0]
    b = [0, .4, 0]
    assert check(a)["reason"] == "missing_second"
    assert check(a, [.4, 0, 0])["reason"] == "geometry"
    assert check(a, b, [0, -.4, 0])["reason"] == "tie"
    assert check(a, [0, .4, .01])["reason"] == "missing_second"
    # The third point could be an unrelated coplanar accessory.
    assert check(a, b, [0, .5, 0]) == dict(first=0, second=2, reason="triangle")
