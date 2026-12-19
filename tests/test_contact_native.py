"""Actual native BVH, solid and motion checks. Build with scripts/build_runtime.sh."""
import json
from pathlib import Path
import subprocess

import numpy as np
import pytest
import trimesh

BIN = Path("build/runtime/bin/genesis-check")
pytestmark = pytest.mark.skipif(not BIN.is_file(), reason="build native contact runtime first")


def box(point, side=1):
    return trimesh.creation.box(extents=np.broadcast_to(side, 3)).apply_translation(point)


def asset(folder, parts, angle=None):
    links, v, f = [], 0, 0
    for i, part in enumerate(parts):
        links.append(dict(id=f"part{i}", first_vertex=v, first_face=f,
                          vertices=len(part.vertices), faces=len(part.faces)))
        v += len(part.vertices)
        f += len(part.faces)
    pose = {}
    if angle is not None:
        links[1].update(parent=links[0]["id"], joint=dict(type="revolute", axis=[0, 0, 1],
                        pivot=[0, 0, 0], limit=[-np.pi, np.pi]))
        pose[links[1]["id"]] = angle
    data = dict(links=links, pose=pose, meters_per_unit=.1)
    mesh = trimesh.util.concatenate(parts)
    with (folder / "mesh.obj").open("w") as out:
        for p in mesh.vertices:
            print("v", *p, file=out)
        for t in mesh.faces:
            print("f", *(t + 1), file=out)
    (folder / "report.json").write_text(json.dumps(data))
    return data


def check(folder, status, *args):
    p = subprocess.run([BIN, folder, *args], capture_output=True, text=True)
    assert p.returncode == dict(PASS=0, FAIL=2, UNVERIFIED=3, invalid=1)[status], (p.stdout, p.stderr)
    if status == "invalid":
        assert p.stderr
        return
    report = json.loads(p.stdout)
    assert report["status"] == status
    return report


@pytest.mark.parametrize("offset,status", [
    ((2, 0, 0), "PASS"), ((1, 0, 0), "PASS"), ((1, 1, 0), "PASS"), ((1, 1, 1), "PASS"),
    ((.999999, 0, 0), "FAIL"), ((0, 0, 0), "FAIL"), ((.03, .4, .45), "FAIL"),
])
def test_contact_vs_penetration(tmp_path, offset, status):
    asset(tmp_path, [box([0]*3), box(offset)])
    r = check(tmp_path, status)
    assert r["self_intersecting_links"] == 0
    if max(offset) == 1:
        assert r["pairs"][0]["touch"]["classification"] == "contact"


def test_contained_and_hollow(tmp_path):
    shell = box([0]*3, 4)
    cavity = box([0]*3, 2)
    cavity.invert()
    small = box([0]*3)
    asset(tmp_path, [shell, small])
    w = check(tmp_path, "FAIL")["pairs"][0]["witness"]
    assert w["inside_samples"] and not w["crossing_triangle_pairs"]
    assert w["sample_depth_mm"] == pytest.approx(150)
    asset(tmp_path, [trimesh.util.concatenate([shell, cavity]), small])
    check(tmp_path, "PASS")


def test_crossing_without_inside_vertices_and_self(tmp_path):
    x, y = box([0]*3, (5, .05, .1)), box([0]*3, (.07, 5, .08))
    asset(tmp_path, [x, y])
    assert check(tmp_path, "FAIL")["pairs"][0]["witness"]["crossing_triangle_pairs"] > 0
    asset(tmp_path, [trimesh.util.concatenate([x, y])])
    assert check(tmp_path, "FAIL")["self_intersecting_links"] == 1


def test_motion_intermediate_and_budget(tmp_path):
    # At t=0 and t=1 and t=1/2 this thin rotating link is clear.
    theta = np.pi/4
    fixed = box([np.cos(theta), np.sin(theta), 0], .02)
    asset(tmp_path, [fixed, box([-1, 0, 0], .01)], np.pi)
    check(tmp_path, "PASS")
    report = check(tmp_path, "FAIL", "--sweep")
    assert report["pairs"][0]["witness"]["t"] == pytest.approx(.25)
    check(tmp_path, "UNVERIFIED", "--sweep", "--max-depth", "0")
    check(tmp_path, "UNVERIFIED", "--sweep", "--max-probes", "1")
    check(tmp_path, "UNVERIFIED", "--max-tests", "1")
    asset(tmp_path, [fixed, box([-1, 0, .3], .01)], np.pi)
    result = check(tmp_path, "PASS", "--sweep")
    assert result["pairs"][0]["certified_intervals"] > 0


def test_unit_invalid_pose_range_and_open_mesh(tmp_path):
    a, b = box([0]*3), box([2, 0, 0])
    data = asset(tmp_path, [a, b], 0.)
    check(tmp_path, "UNVERIFIED", "--clearance", "1.2")
    check(tmp_path, "invalid", "--clearance", "nan")
    for key, value in [("pose", {"part1": 4}), ("pose", {"unknown": 1}), ("meters_per_unit", 0)]:
        (tmp_path / "report.json").write_text(json.dumps({**data, key: value}))
        check(tmp_path, "invalid")
    data["links"][1]["first_vertex"] -= 1
    (tmp_path / "report.json").write_text(json.dumps(data))
    check(tmp_path, "invalid")
    b.update_faces(np.arange(10))
    asset(tmp_path, [a, b])
    check(tmp_path, "invalid")


def test_pinched_vertex_and_contact_budget(tmp_path):
    m = trimesh.util.concatenate([box([0, 0, 0]), box([1, 1, 1])])
    m.merge_vertices()
    asset(tmp_path, [m])
    check(tmp_path, "invalid")
    asset(tmp_path, [box([0]*3), box([1, 0, 0])])
    check(tmp_path, "UNVERIFIED", "--max-contact-samples", "1")
    check(tmp_path, "PASS", "--max-contact-samples", "500")


def test_qef_native_locks_and_hinge_sweep(tmp_path, monkeypatch):
    """B35/B36: native centers before and after a committed-frame hinge rotation."""
    import hashlib
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    from audit_qef_locks import encode
    from genesis_lite.gre.data import digest
    from genesis_lite.gre.layers.face_links import read_topology, write_links
    from probe_patch_qef import EXE, apply, measured_positions
    sphere = trimesh.creation.icosphere(subdivisions=2, radius=.73)
    raw, links = tmp_path/"raw", tmp_path/"links"
    sphere.triangles.astype("<f4").tofile(raw)
    subprocess.run([EXE, "scan", raw, tmp_path/"scan", "--directed", "--side", "16"],
                   check=True, timeout=20)
    payload = tmp_path/"scan/crossings.bin"
    write_links(sphere.vertices, sphere.faces, payload, links)
    top = read_topology(payload, links, payload_sha=digest(payload), links_sha=digest(links))
    mask = tmp_path/"lock.gql"

    def decode(name, data=None, bad=False, sha=None, omit=False):
        dest = tmp_path/name
        args = [EXE, "decode", payload, dest, "--directed", "--sheet", "--links", links,
                "--rim-tips", "--rim-contour", "--probe-qef", "--no-preview"]
        if data is not None:
            mask.write_bytes(data)
            args.extend(["--qef-lock", mask])
            if not omit:
                args.extend(["--qef-lock-sha", sha or digest(mask)])
        process = subprocess.run(args, capture_output=True, timeout=20)
        if bad:
            assert process.returncode == 1 and not dest.exists()
            return
        assert process.returncode == 0, process.stderr
        assert digest(dest/"mesh.obj") == digest(tmp_path/"plain/mesh.obj")
        return json.loads((dest/"report.json").read_text())["qef_proposals"]

    moves = decode("plain")
    assert moves
    cells = [m["cell"] for m in moves]
    empty = encode(digest(links), [])
    assert decode("empty", empty) == moves
    assert decode("full", encode(digest(links), cells)) == []
    decode("wrong", encode(hashlib.sha256(b"foreign").hexdigest(), []), bad=True)
    decode("stale", empty, bad=True, sha="0"*64)
    decode("missing", empty, bad=True, omit=True)
    decode("short", empty+b"x", bad=True)
    decode("format", b"oops"+empty[4:], bad=True)
    decode("range", encode(digest(links), [(0, 0, 15)]), bad=True)
    decode("duplicate", encode(digest(links), [cells[0]]*2), bad=True)

    original = trimesh.load_mesh(tmp_path/"plain/mesh.obj", process=False)
    refined, status = apply(original, moves, measured_positions(top), 2/15)
    assert status == "measured" and not np.array_equal(original.vertices, refined.vertices)
    for mesh in (original, refined):
        # Center of the moving sphere sweeps from (2,0,0) through (0,2,0) to (-2,0,0).
        moving = mesh.copy().apply_translation([-2., 0., 0.])
        obstacle = box([0., 2., 0.], .1)
        asset(tmp_path, [obstacle, moving], np.pi)
        check(tmp_path, "PASS")
        collision = check(tmp_path, "FAIL", "--sweep")
        assert collision["pairs"][0]["witness"]["t"] == pytest.approx(.5)
        check(tmp_path, "UNVERIFIED", "--sweep", "--max-tests", "1")
        asset(tmp_path, [box([0., 2., 2.], .1), moving], np.pi)
        check(tmp_path, "PASS", "--sweep")
        moving.update_faces(np.arange(len(moving.faces)-1))
        asset(tmp_path, [obstacle, moving], np.pi)
        check(tmp_path, "invalid", "--sweep")


def sheet(z, reverse=False):
    mesh = trimesh.Trimesh([[-1, -1, z], [1, -1, z], [1, 1, z], [-1, 1, z]],
                           [[0, 1, 2], [0, 2, 3]], process=False)
    if reverse:
        mesh.invert()
    return mesh


def interval(folder, start, end, gap=.01):
    asset(folder, start)
    path = folder/"start.obj"
    (folder/"mesh.obj").rename(path)
    asset(folder, end)
    return "--sheet-from", path, "--clearance", str(gap)


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("z,status", [(0., "FAIL"), (.005, "FAIL"), (.01, "UNVERIFIED"), (.02, "PASS")])
def test_two_sided_sheet_gap(tmp_path, reverse, z, status):
    parts = [sheet(0.), sheet(z, reverse)]
    args = interval(tmp_path, parts, parts)
    check(tmp_path, "invalid")  # solids still require watertight input
    result = check(tmp_path, status, *args)
    assert result["scope"] == "inter-layer-only"
    if status == "FAIL":
        assert result["pairs"][0]["witness"]["distance_upper_bound"] < .01


def test_sheet_motion_between_sparse_samples(tmp_path):
    args = interval(tmp_path, [sheet(0), sheet(-1)], [sheet(0), sheet(3)])
    report = check(tmp_path, "FAIL", *args)
    assert report["pairs"][0]["witness"]["t"] == .25
    for flag, limit in [("--max-depth", "0"), ("--max-tests", "1"), ("--max-probes", "2")]:
        check(tmp_path, "UNVERIFIED", *args, flag, limit)
    check(tmp_path, "invalid", *args, "--sweep")
    check(tmp_path, "invalid", *args[:2])
    for z in [-1, 1, 3]:
        parts = [sheet(0), sheet(z)]
        check(tmp_path, "PASS", *interval(tmp_path, parts, parts))


def test_sheet_edges_crossing_and_deformation(tmp_path):
    # Closest points are interior to two skew edges, far from every vertex.
    a = trimesh.Trimesh([[-1, 0, 0], [1, 0, 0], [0, 0, -1]], [[0, 1, 2]], process=False)
    b = trimesh.Trimesh([[0, -1, .003], [0, 1, .003], [0, 0, 1]], [[0, 1, 2]], process=False)
    report = check(tmp_path, "FAIL", *interval(tmp_path, [a, b], [a, b]))
    assert report["pairs"][0]["witness"]["distance_upper_bound"] == pytest.approx(.003)
    b.apply_translation([0., 0., -.4])
    check(tmp_path, "FAIL", *interval(tmp_path, [a, b], [a, b]))
    before = [sheet(0.), sheet(.1), sheet(.2)]
    after = [x.copy() for x in before]
    after[1].vertices[2, 2] = .17
    assert len(check(tmp_path, "PASS", *interval(tmp_path, before, after))["pairs"]) == 3
    after[1].vertices[2, 2] = .22
    check(tmp_path, "FAIL", *interval(tmp_path, before, after))


def test_sheet_rejects_topology_drift_and_degeneracy(tmp_path):
    start = [sheet(0), sheet(1)]
    check(tmp_path, "invalid", *interval(tmp_path, start, [sheet(0), sheet(1, True)]))
    bad = sheet(0)
    bad.vertices[1] = bad.vertices[2]
    check(tmp_path, "invalid", *interval(tmp_path, start, [bad, sheet(1)]))
    pinch = trimesh.Trimesh([[0, 0, 0], [1, 0, 0], [0, 1, 0], [-1, 0, 0], [0, -1, 0]],
                            [[0, 1, 2], [0, 3, 4]], process=False)
    parts = [pinch, sheet(1)]
    check(tmp_path, "invalid", *interval(tmp_path, parts, parts))


@pytest.mark.parametrize("travel", [1., 16.])
def test_sheet_shape_validation_independent_of_probe_travel(tmp_path, travel):
    small = trimesh.Trimesh([[0., 0., 0.], [5e-6, 0., 0.], [0., 5e-6, 0.]],
                            [[0, 1, 2]], process=False)
    args = interval(tmp_path, [small, sheet(-.25*travel)], [small, sheet(.75*travel)])
    hit = check(tmp_path, "FAIL", *args)
    assert hit["pairs"][0]["witness"]["t"] == .25


@pytest.mark.parametrize("same", [False, True])
def test_sheet_short_window_and_common_motion(tmp_path, same):
    def layers(z):
        parts = [sheet(z), sheet(z+.000002)]
        return [trimesh.util.concatenate(parts)] if same else parts

    start, end = layers(0.), layers(2.)
    args = interval(tmp_path, start, end, .000001)
    if same:
        args += ("--sheet-self",)
    assert check(tmp_path, "PASS", *args)["probes"] == 3
    start[-1].vertices[-4:, 2] = -1/3
    end[-1].vertices[-4:, 2] = 2+2/3
    args = interval(tmp_path, start, end, .000001)
    if same:
        args += ("--sheet-self",)
    report = check(tmp_path, "FAIL", *args)
    witness = report["self" if same else "pairs"][0]["witness"]
    assert abs(witness["t"]-1/3) < 1e-6
    assert witness["distance_upper_bound"] < 1e-6
    check(tmp_path, "UNVERIFIED", *args, "--max-probes", "3")


def test_nonincident_fold_and_adjacent_exclusion(tmp_path):
    strip = trimesh.Trimesh([[-1, -1, 0], [1, -1, 0], [0, 1, 0], [2, 1, 1],
                             [2, -1, 1], [0, 0, .5]],
                            [[0, 1, 2], [2, 1, 3], [2, 3, 4], [4, 3, 5]], process=False)
    args = interval(tmp_path, [strip], [strip])
    check(tmp_path, "invalid", *args)
    check(tmp_path, "invalid", "--sheet-self")
    check(tmp_path, "PASS", *args, "--sheet-self")
    folded = strip.copy()
    folded.vertices[-1, 2] = -.5
    args = interval(tmp_path, [strip], [folded])
    result = check(tmp_path, "FAIL", *args, "--sheet-self")
    assert result["scope"] == "inter-layer-and-nonincident-self" and not result["pairs"]
    hit = result["self"][0]["witness"]
    assert {hit["face_a"], hit["face_b"]} == {0, 3}
    parts = [sheet(0.), sheet(.001)]
    args = interval(tmp_path, parts, parts)
    result = check(tmp_path, "FAIL", *args, "--sheet-self")
    assert [s["status"] for s in result["self"]] == ["PASS", "PASS"]
    assert result["pairs"][0]["status"] == "FAIL"
