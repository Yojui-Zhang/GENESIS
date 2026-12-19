"""Exercise native directed storage, winding, layer multiplicity and rejection."""
import os
import json
from pathlib import Path
import subprocess

import numpy as np
import pytest
import trimesh

from genesis_lite.gre.layers.directed import DirectedEdges

BIN = Path(os.environ.get("GENESIS_TEST_CROSSINGS", "build/runtime/bin/genesis-crossings"))
pytestmark = pytest.mark.skipif(not BIN.is_file(), reason="build native runtime first")


def run(src, dest, *args, mode="encode", fails=False):
    cmd = [BIN, mode, src, dest, "--directed", "--no-preview", *args]
    if mode not in ("decode", "examples", "structured", "folds"):
        cmd.extend(["--side", "16"])
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
    if fails:
        assert result.returncode == 1 and not dest.exists()
        return result.stderr
    assert not result.returncode, result.stderr
    return json.loads((dest/"report.json").read_text())


def plane(z):
    points = np.array([[-.7, -.7, z], [.7, -.7, z], [.7, .7, z], [-.7, .7, z]], "<f4")
    return points[[0, 1, 2, 0, 2, 3]]


@pytest.mark.parametrize("reverse", [True, False])
def test_directed_open_sheet(tmp_path, reverse):
    src = tmp_path/"raw"
    plane(0)[::-1 if reverse else 1].tofile(src)
    assert "odd directed" in run(src, tmp_path/"solid", fails=True)
    info = run(src, tmp_path/"out", "--sheet")
    assert info["boundary_edges"] > 0 and info["unused_hits"] == 0 and "euler" not in info
    m = trimesh.load_mesh(tmp_path/"out/mesh.obj", process=False)
    assert np.all(m.face_normals[:, 2] * (-1 if reverse else 1) > .999)
    assert not m.is_watertight and m.body_count == 1


def test_scan_rejection_counts_zero_and_remains_auditable(tmp_path, monkeypatch):
    from hashlib import sha256
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    import probe_sheets
    import wear_samples
    from scripts.audit_sheet_errors import audit_case
    from scripts.compare_sheet_models import compare

    monkeypatch.setattr(probe_sheets, "DATA", tmp_path)
    monkeypatch.setattr(wear_samples, "DATA", tmp_path)
    # Two independent copies of the same plane produce coincident scan hits.
    v = np.tile(plane(0)[[0, 1, 2, 5]], (2, 1))
    f = np.array([[0, 1, 2], [0, 2, 3], [4, 5, 6], [4, 6, 7]])
    src = tmp_path/"fixture.npz"
    np.savez(src, v=v, f=f)
    row = dict(id="fixture", category="test", source=sha256(src.read_bytes()).hexdigest())
    case = probe_sheets.probe(row, out=tmp_path, side=16, links=False, boundary=False,
                              model=None, sha=None, fan=False, rims=False, rescan=False)
    assert case["stage"] == "scan" and case["payload"] is None
    assert case["rejected"] == "ambiguous coincident directed events"
    assert probe_sheets.scores([case]) == dict(n=1, rejected=1, clean=0, f5=0., legal_f5=0.)
    assert audit_case([(tmp_path, case)])[0]["rejected"] == case["rejected"]
    doc = dict(format="test", model="x", side=16, offset=0, n=1, fan_guard=False, rim_tips=False,
               links=False, boundary=False, cases=[case])
    assert compare(doc, doc)["before"]["rejected"] == 1
    with pytest.raises(ValueError, match="unmatched"):
        compare(doc, dict(doc, cases=[dict(case, triangles="changed")]))
    (tmp_path/"fixture/output").mkdir()
    with pytest.raises(ValueError, match="invalid scan rejection"):
        audit_case([(tmp_path, case)])


def test_subvoxel_pair_and_replay(tmp_path):
    src = tmp_path/"pair"
    np.concatenate([plane(0), plane(.002)[::-1]]).tofile(src)
    info = run(src, tmp_path/"out", "--sheet")
    assert info["max_events_per_edge"] == 2 and info["multi_crossing_edges"] == 100
    mesh = trimesh.load_mesh(tmp_path/"out/mesh.obj", process=False)
    assert mesh.body_count == 2 and not mesh.is_watertight
    assert np.ptp(mesh.vertices[:, 2]) == pytest.approx(.002, abs=3.e-6)
    payload = tmp_path/"out/crossings.bin"
    assert payload.stat().st_size == 12 + 12*info["events"]
    labels = DirectedEdges.read(payload)
    assert labels.edges.shape == (100, 4)
    assert np.all(labels.edges[:, 2:] == [7, 2])
    assert np.all(np.diff(labels.offsets) == 2)
    assert np.all(labels.normal[:, 2].reshape(-1, 2) == [1, -1])
    src.unlink()
    run(payload, tmp_path/"decoded", "--sheet", mode="decode")
    assert (tmp_path/"decoded/mesh.obj").read_bytes() == (tmp_path/"out/mesh.obj").read_bytes()


def test_directed_solid_and_guards(tmp_path):
    src = tmp_path/"raw"
    tris = trimesh.creation.box(extents=[1, 1, .004]).triangles.astype("<f4")
    tris.tofile(src)
    info = run(src, tmp_path/"out")
    assert info["euler"] == [2] and info["orientation_reconciled"] == 0
    tris[:, ::-1].tofile(src)
    assert "winding" in run(src, tmp_path/"inverted", fails=True)
    assert "budget" in run(src, tmp_path/"limit", "--max-events", "1", fails=True)
    raw = (tmp_path/"out/crossings.bin").read_bytes()
    for i, data in enumerate((raw[:-1], raw+b"x", raw[:12]+raw[12:24]+raw[12:24]+raw[36:],
                              raw[:18]+bytes(6)+raw[24:], raw[:12]+b"\xff"*4+raw[16:])):
        src.write_bytes(data)
        with pytest.raises(ValueError):
            DirectedEdges.read(src)
        assert "invalid" in run(src, tmp_path/f"corrupt{i}", mode="decode", fails=True)


def test_preserve_two_hits_in_one_fraction_bin_with_bounded_shift(tmp_path):
    src = tmp_path/"hits"
    # At side 16 the shifted z coordinate is 7.5 - .00004377.
    z = .00004377/7.5
    np.concatenate([plane(z+1.e-7), plane(z+5.e-7)]).tofile(src)
    info = run(src, tmp_path/"out", mode="scan")
    labels = DirectedEdges.read(tmp_path/"out/crossings.bin")
    assert info["shifted_bins"] == 100
    assert np.all(np.diff(labels.fraction.reshape(-1, 2), axis=1) == 1/65536)
    np.concatenate([plane(z+i*3.e-7) for i in (1, 2, 3)]).tofile(src)
    assert "unresolved" in run(src, tmp_path/"bad", mode="scan", fails=True)


def test_indexed_slice_links_replay_and_reject_wrong_source(tmp_path):
    from genesis_lite.gre.layers.face_links import write_links

    src = tmp_path/"raw"
    vertices = np.vstack([plane(0)[[0, 1, 2, 5]], plane(.002)[[0, 1, 2, 5]]])
    faces = np.array([[0, 1, 2], [0, 2, 3], [4, 6, 5], [4, 7, 6]])
    vertices[faces].tofile(src)
    run(src, tmp_path/"scan", mode="scan")
    payload = tmp_path/"scan/crossings.bin"
    labels = tmp_path/"labels"
    write_links(vertices, faces, payload, labels)
    raw = labels.read_bytes()
    assert len(raw) == 36+800 and raw[36:].count(255) == 80
    src.unlink()
    args = ["--sheet", "--links", labels]
    info = run(payload, tmp_path/"replay", *args, mode="decode")
    assert info["explicit_links"] and info["unpaired_face_hits"] == 80
    assert trimesh.load_mesh(tmp_path/"replay/mesh.obj", process=False).body_count == 2
    for bad in [raw[:-1], raw[:4]+bytes(32)+raw[36:], raw[:36]+bytes(800)]:
        labels.write_bytes(bad)
        run(payload, tmp_path/"refused", *args, mode="decode", fails=True)


def test_training_links_and_verified_energy(tmp_path):
    from hashlib import sha256
    from genesis_lite.gre.layers.face_links import read_topology, write_links

    src = tmp_path/"raw"
    v = np.vstack([plane(0)[[0, 1, 2, 5]], plane(.002)[[0, 1, 2, 5]]])
    f = np.array([[0, 1, 2], [0, 2, 3], [4, 6, 5], [4, 7, 6]])
    v[f].tofile(src)
    run(src, tmp_path/"scan", mode="scan")
    payload = tmp_path/"scan/crossings.bin"
    labels = tmp_path/"labels"
    write_links(v, f, payload, labels)
    args = ["--sheet", "--links", labels]
    info = run(payload, tmp_path/"train", *args, mode="examples")
    pairs = np.fromfile(tmp_path/"train/pairs.f32", "<f4").reshape(-1, 17)
    assert len(pairs) == info["pairs"] == 360 and np.all(pairs[:, 16] == 1)
    assert info["open_ends"] == 80 and info["conflicting_faces"] == 0
    payload_sha = sha256(payload.read_bytes()).hexdigest()

    def read(sha=payload_sha):
        return read_topology(payload, labels, payload_sha=sha,
                             links_sha=sha256(labels.read_bytes()).hexdigest())

    topology = read()
    assert np.count_nonzero(topology.mate == -1) == info["open_ends"]
    z = topology.positions([0, 0, 1], 2)[:, 2].reshape(-1, 2)
    assert np.max(np.abs(z-[1, 1.004])) <= 2*2/15*1.51/65536
    with pytest.raises(ValueError, match="digest"):
        read("0"*64)
    with pytest.raises(ValueError, match="frame"):
        topology.positions([0, 0, 1], 0)
    raw = bytearray(labels.read_bytes())
    # The first boundary face holds two unmatched hits on one edge.
    assert raw[36:38] == b"\xff\xff"
    raw[36:38] = bytes([1, 0])
    labels.write_bytes(raw)
    audit = run(payload, tmp_path/"conflict", *args, mode="examples")
    assert audit["blocked_faces"] == audit["conflicting_faces"] == 1
    raw[37] = 255
    labels.write_bytes(raw)
    with pytest.raises(ValueError, match="reciprocal"):
        read()
    assert "invalid training" in run(payload, tmp_path/"bad", *args, mode="examples", fails=True)

    model = tmp_path/"model"
    weights = np.zeros(577, "<f4")
    weights[-1] = 1
    model.write_bytes(b"GLE1"+weights.tobytes())
    flags = ["--sheet", "--link-model", model, "--link-sha"]
    sha = sha256(model.read_bytes()).hexdigest()
    result = run(payload, tmp_path/"out", *flags, sha, mode="decode")
    assert result["link_model_sha256"] == sha and not result["explicit_links"]
    assert result["unpaired_face_hits"] == 80
    for bad in [flags[:-1], flags+["0"*64], flags+[sha, "--links", labels]]:
        run(payload, tmp_path/"refused", *bad, mode="decode", fails=True)
    weights[0] = np.nan
    model.write_bytes(b"GLE1"+weights.tobytes())
    run(payload, tmp_path/"nan", *flags, sha256(model.read_bytes()).hexdigest(),
        mode="decode", fails=True)


def test_boundary_distinguishes_identical_hits_and_rejects_invalid_masks(tmp_path):
    from hashlib import sha256
    from genesis_lite.gre.layers.face_links import write_boundary

    v = np.vstack([plane(0)[[0, 1, 2, 5]], plane(.002)[[0, 1, 2, 5]]])
    faces = [[0, 1, 2], [0, 2, 3], [4, 6, 5], [4, 7, 6]]
    src = tmp_path/"raw"
    mask = tmp_path/"boundary"
    args = ["--sheet", "--boundary", mask, "--boundary-sha"]
    scans = []
    for name, extra, components in [("open", [], 2), ("fold", [[2, 1, 5], [2, 5, 6]], 1)]:
        f = np.array(faces+extra)
        v[f].tofile(src)
        scan = tmp_path/(name+"-scan")
        run(src, scan, mode="scan")
        payload = scan/"crossings.bin"
        scans.append(payload.read_bytes())
        truth = write_boundary(v, f, payload, mask)
        raw = mask.read_bytes()
        assert len(raw) == 36+100
        dest = tmp_path/name
        info = run(payload, dest, *args, sha256(raw).hexdigest(), mode="decode")
        assert info["explicit_boundary"] and not info["explicit_links"]
        assert (dest/"predicted.gxl").read_bytes() == b"GXL1"+raw[4:36]+truth.tobytes()
        assert trimesh.load_mesh(dest/"mesh.obj", process=False).body_count == components
    assert scans[0] == scans[1]
    bad = tmp_path/"bad"
    run(payload, bad, *args, "0"*64, mode="decode", fails=True)
    for corrupt in [raw[:-1], b"GXB2"+raw[4:], raw[:4]+bytes(32)+raw[36:],
                    raw[:36]+bytes([raw[36]^1])+raw[37:]]:
        mask.write_bytes(corrupt)
        run(payload, bad, *args, sha256(corrupt).hexdigest(), mode="decode", fails=True)


@pytest.mark.parametrize("format_, mode, width", [(b"GLE2", "structured", 24), (b"GLE3", "folds", 28)])
def test_structured_energy_never_connects_opposite_parallel_rims(tmp_path, format_, mode, width):
    from hashlib import sha256
    from genesis_lite.gre.layers.face_links import write_links

    src = tmp_path/"raw"
    v = np.vstack([plane(0)[[0, 1, 2, 5]], plane(.002)[[0, 1, 2, 5]]])
    f = np.array([[0, 1, 2], [0, 2, 3], [4, 6, 5], [4, 7, 6]])
    v[f].tofile(src)
    run(src, tmp_path/"scan", mode="scan")
    payload = tmp_path/"scan/crossings.bin"
    labels = tmp_path/"labels"
    write_links(v, f, payload, labels)
    run(payload, tmp_path/"features", "--sheet", "--links", labels, mode=mode)
    rows = np.fromfile(tmp_path/"features/pairs.f32", "<f4").reshape(-1, width+5)
    assert len(rows) == 360 and np.all(rows[:, width] == 1)
    assert np.all(rows[:, -2] < rows[:, -1]) and np.isfinite(rows).all()
    assert rows[:, 17].max() > 0
    model = tmp_path/"energy"
    weights = np.zeros(width*32+65, "<f4")
    weights[-1] = 1  # Favor every eligible connection.
    model.write_bytes(format_+weights.tobytes())
    args = ["--sheet", "--link-model", model, "--link-sha", sha256(model.read_bytes()).hexdigest()]
    if format_ == b"GLE3":
        args.insert(0, "--fan-guard")
    truth = labels.read_bytes()
    labels.unlink()
    src.unlink()
    run(payload, tmp_path/"out", *args, "--trace-links", mode="decode")
    run(payload, tmp_path/"plain", *args, mode="decode")
    assert (tmp_path/"out/predicted.gxl").read_bytes() == truth
    assert (tmp_path/"out/mesh.obj").read_bytes() == (tmp_path/"plain/mesh.obj").read_bytes()
    assert trimesh.load_mesh(tmp_path/"out/mesh.obj", process=False).body_count == 2
    model.write_bytes(b"GLE1"+weights.tobytes())
    run(payload, tmp_path/"wrong", *args[:-1], sha256(model.read_bytes()).hexdigest(),
        mode="decode", fails=True)


def test_fan_guard_resolves_opposite_incident_arcs(tmp_path):
    from hashlib import sha256

    src = tmp_path/"raw"
    points = plane(0)
    points[:, 2] += .005*points[:, 0]
    points.tofile(src)
    run(src, tmp_path/"scan", mode="scan")
    payload = tmp_path/"scan/crossings.bin"
    # Suppress arcs on X-normal faces. Completing a fan costs less than
    # removing the other arcs. Both axes still have valid measured hits.
    weights = np.zeros(833, "<f4")
    weights[8], weights[800], weights[-1] = 1, -1, .009
    model = tmp_path/"model"
    model.write_bytes(b"GLE2"+weights.tobytes())
    flags = ["--sheet", "--link-model", model, "--link-sha", sha256(model.read_bytes()).hexdigest()]
    # Separate strips cannot be merged or split to remove singularities.
    denied = run(payload, tmp_path/"denied", *flags, "--fan-guard", mode="decode")
    assert denied["fan_rollback"] and denied["fan_added"] == denied["fan_removed"] == 0
    # Now let the first column support a path between all rows.
    raw = bytearray(payload.read_bytes())
    for hit in range(10):
        raw[18+12*hit:24+12*hit] = np.array([0, 0, 32767], "<i2").tobytes()
    payload.write_bytes(raw)
    before = run(payload, tmp_path/"before", *flags, mode="decode")
    after = run(payload, tmp_path/"after", *flags, "--fan-guard", mode="decode")
    assert after["fan_added"] > 0 and not after["fan_removed"] and not after["fan_unresolved"]
    assert before["unpaired_face_hits"]-after["unpaired_face_hits"] == 2*after["fan_added"]
    run(payload, tmp_path/"replay", "--sheet", "--links", tmp_path/"after/predicted.gxl", mode="decode")
    assert (tmp_path/"after/mesh.obj").read_bytes() == (tmp_path/"replay/mesh.obj").read_bytes()
    run(payload, tmp_path/"bad", "--sheet", "--fan-guard", mode="decode", fails=True)


@pytest.mark.parametrize("axis", [0, 1, 2])
def test_singleton_rim_tips_retain_measured_ribbon(tmp_path, axis):
    import igl
    from genesis_lite.gre.layers.face_links import write_links

    # Only one line of grid hits across a narrow open ribbon.
    v = plane(0)[[0, 1, 2, 5]].copy()
    v[:, 1] = np.where(v[:, 1] < 0, .04, .09)
    v[:, 2] = .12*v[:, 1]
    v = np.roll(v, axis, axis=1)
    f = np.array([[0, 1, 2], [0, 2, 3]])
    src = tmp_path/"raw"
    v[f].tofile(src)
    run(src, tmp_path/"scan", mode="scan")
    payload = tmp_path/"scan/crossings.bin"
    labels = tmp_path/"links"
    write_links(v, f, payload, labels)
    flags = ["--sheet", "--links", labels]
    run(payload, tmp_path/"before", *flags, mode="decode")
    info = run(payload, tmp_path/"after", *flags, "--rim-tips", mode="decode")
    assert info["rim_completed"] == 8 and info["rim_unresolved"] == 0
    before, after = [trimesh.load_mesh(tmp_path/name/"mesh.obj", process=False)
                     for name in ("before", "after")]
    assert not igl.is_vertex_manifold(np.asarray(before.faces)).all()
    assert igl.is_vertex_manifold(np.asarray(after.faces)).all()
    assert after.is_winding_consistent and not after.is_watertight and after.body_count == 1
    assert info["unused_hits"] == 0 and info["unpaired_face_hits"] == 22
    run(payload, tmp_path/"bad", "--sheet", "--rim-tips", mode="decode", fails=True)
    run(payload, tmp_path/"budget", *flags, "--rim-tips", "--max-faces", "4", mode="decode", fails=True)


@pytest.mark.parametrize("axis", [0, 1, 2])
def test_clearance_keeps_two_close_open_ribbons_separate(tmp_path, axis):
    from hashlib import sha256
    from genesis_lite.gre.layers.metrics import audit

    def ribbon(z):
        v = plane(z)
        v[:, 1] = np.where(v[:, 1] < 0, .04, .09)
        return np.roll(v, axis, axis=1)

    raw = tmp_path/"raw"
    np.concatenate([ribbon(0), ribbon(.002)[::-1]]).tofile(raw)
    run(raw, tmp_path/"scan", mode="scan")
    payload = tmp_path/"scan/crossings.bin"
    weights = np.zeros(833, "<f4")
    weights[-1] = 1
    model = tmp_path/"model"
    model.write_bytes(b"GLE2"+weights.tobytes())
    args = ["--sheet", "--link-model", model, "--link-sha", sha256(model.read_bytes()).hexdigest(),
            "--fan-guard", "--rim-tips", "--rim-features"]
    before = run(payload, tmp_path/"before", *args, mode="decode")
    after = run(payload, tmp_path/"after", *args, "--rim-clearance", mode="decode")
    assert before["rim_unresolved"] == after["rim_clearance_before"] == 16
    assert after["rim_clearance"] == "selected" and after["rim_unresolved"] == 0
    assert after["sheet_candidate_only"] and not after["explicit_links"] and not after["unused_hits"]
    assert after["unpaired_face_hits"] == before["unpaired_face_hits"]
    labels = tmp_path/"after/predicted.gxl"
    assert labels.read_bytes() == (tmp_path/"before/predicted.gxl").read_bytes()
    mesh = trimesh.load_mesh(tmp_path/"after/mesh.obj", process=False)
    assert audit(mesh) == dict(nonmanifold_vertices=0, intersection_pairs=0)
    assert mesh.body_count == 2 and mesh.is_winding_consistent and not mesh.is_watertight
    assert after["rim_sites"] and len(after["rim_sites"]) == len(before["rim_sites"])
    for site in after["rim_sites"]:
        assert not site["connected"] and len(site["vertices"]) == 2
        assert np.allclose(mesh.vertices[site["vertices"], (axis+2) % 3], [0, .002], atol=3.e-6)
    # The two tips on each ribbon stay within quarter-gap on either side.
    assert np.ptp(mesh.vertices[:, (axis+1) % 3]) == pytest.approx(.001, abs=3e-6)
    replay = ["--sheet", "--links", labels, "--rim-tips", "--rim-clearance"]
    run(payload, tmp_path/"replay", *replay, mode="decode")
    assert (tmp_path/"after/mesh.obj").read_bytes() == (tmp_path/"replay/mesh.obj").read_bytes()
    limited = run(payload, tmp_path/"limited", *replay, "--max-faces", str(before["faces"]), mode="decode")
    assert limited["rim_clearance"] == "fallback" and "budget" in limited["rim_clearance_reason"]
    assert (tmp_path/"limited/mesh.obj").read_bytes() == (tmp_path/"before/mesh.obj").read_bytes()
    run(payload, tmp_path/"invalid", "--sheet", "--links", labels, "--rim-clearance",
        mode="decode", fails=True)
    run(payload, tmp_path/"failed", *replay, "--max-faces", "1", mode="decode", fails=True)


def test_clearance_measures_bent_cap_instead_of_its_endpoint_or_chord(tmp_path):
    import hashlib
    import struct
    from genesis_lite.gre.layers.face_links import SHIFT, incidences
    from genesis_lite.gre.layers.metrics import audit

    # Three longitudinal strips. The two outer ones turn back on +Y,
    # leaving a third, unconnected strip within the bend of that cap.
    payload, labels = tmp_path/"scan", tmp_path/"links"
    hits = b"".join(struct.pack("<IHhhh", ((2*16+x)*16+8)*16+7, t, 0, 0, sign*32767)
                    for x in range(3, 13) for t, sign in [(16384, 1), (32768, 1), (49152, -1)])
    payload.write_bytes(struct.pack("<4sII", b"GXD1", 16, 30)+hits)
    face, hit = incidences(DirectedEdges.read(payload))
    ranks = np.full(len(hit), 255, np.uint8)
    for key in np.unique(face):
        group = np.flatnonzero(face == key)
        if key % 3 == 1 and len(group) == 6:
            ranks[group] = [3, 4, 5, 0, 1, 2]
        if key % 3 == 0 and (key//48) % 16 == 8:
            ranks[group] = [2, 255, 0]
    labels.write_bytes(b"GXL1"+hashlib.sha256(payload.read_bytes()).digest()+ranks.tobytes())
    info = run(payload, tmp_path/"out", "--sheet", "--links", labels, "--rim-tips", "--rim-clearance",
               mode="decode")
    mesh = trimesh.load_mesh(tmp_path/"out/mesh.obj", process=False)
    assert info["rim_clearance"] == "selected" and info["rim_completed"] == 8
    assert mesh.body_count == 2 and audit(mesh) == dict(nonmanifold_vertices=0, intersection_pairs=0)
    grid = (mesh.vertices+1)*7.5-SHIFT
    offsets = np.sort(grid[np.isclose(grid[:, 0], 4), 1]-8)
    # Distance to the nearest sloping leg of this cap, in grid units.
    distance = .25*.12/np.hypot(.25, .12)
    np.testing.assert_allclose(offsets, [-.25/4, 0, 0, 0, distance/4, .12], atol=1e-9)


@pytest.mark.parametrize("axis", [0, 1, 2])
def test_contour_grows_one_open_sheet_with_budget_fallback(tmp_path, axis):
    from genesis_lite.gre.layers.face_links import write_links
    from genesis_lite.gre.layers.metrics import audit, open_boundary_metrics

    v = np.roll(plane(0)[[0, 1, 2, 5]], axis, axis=1)
    f = np.array([[0, 1, 2], [0, 2, 3]])
    v[f].tofile(tmp_path/"raw")
    run(tmp_path/"raw", tmp_path/"scan", mode="scan")
    payload = tmp_path/"scan/crossings.bin"
    labels = tmp_path/"links"
    write_links(v, f, payload, labels)
    args = ["--sheet", "--links", labels, "--rim-tips"]
    before = run(payload, tmp_path/"base", *args, "--rim-clearance", mode="decode")
    after = run(payload, tmp_path/"detail", *args, "--rim-contour", mode="decode")
    assert after["rim_contour"] == "selected" and after["rim_contour_edges"] == after["rim_contour_tips"] == 40
    assert before["unpaired_face_hits"] == after["unpaired_face_hits"]
    mesh = trimesh.load_mesh(tmp_path/"detail/mesh.obj", process=False)
    assert mesh.is_winding_consistent and not mesh.is_watertight and mesh.body_count == 1
    assert audit(mesh) == dict(nonmanifold_vertices=0, intersection_pairs=0)
    metrics = open_boundary_metrics(trimesh.Trimesh(v, f, process=False), mesh, np.zeros(1), np.zeros(1))
    assert metrics["boundaries"] == metrics["reference_boundaries"] == 1 and metrics["irregular"] == 0
    np.testing.assert_allclose(mesh.extents, np.roll([19/15, 19/15, 0], axis), atol=1e-8)
    fallback = run(payload, tmp_path/"capped", *args, "--rim-contour",
                   "--max-faces", str(before["faces"]), mode="decode")
    assert fallback["rim_contour"] == "fallback" and "budget" in fallback["rim_contour_reason"]
    assert (tmp_path/"base/mesh.obj").read_bytes() == (tmp_path/"capped/mesh.obj").read_bytes()


def test_contour_preserves_ambiguous_paired_rims(tmp_path):
    raw = tmp_path/"raw"
    np.concatenate([plane(0), plane(.002)[::-1]]).tofile(raw)
    run(raw, tmp_path/"scan", mode="scan")
    payload = tmp_path/"scan/crossings.bin"
    run(payload, tmp_path/"base", "--sheet", "--trace-links", mode="decode")
    args = ["--sheet", "--links", tmp_path/"base/predicted.gxl"]
    info = run(payload, tmp_path/"out", *args, "--rim-tips", "--rim-contour", mode="decode")
    assert info["rim_contour"] == "not_needed"
    assert (tmp_path/"base/mesh.obj").read_bytes() == (tmp_path/"out/mesh.obj").read_bytes()
    run(payload, tmp_path/"bad", *args, "--rim-contour", mode="decode", fails=True)


def test_guarded_rim_comparison_requires_matching_predictions():
    from scripts.compare_sheet_fans import compare

    row = dict(id="a", source="mesh", payload="hits", reference=dict(intersection_pairs=0),
               reference_pieces=1, pieces=1, intersection_pairs=0, nonmanifold_vertices=1,
               predicted="links", wrong_pairs=0)
    before = dict(model="model", fan_guard=True, n=1, links=False, boundary=False,
                  format="directed-sheet-val-v2", side=64, offset=12, cases=[row])
    candidate = dict(row, nonmanifold_vertices=0, rim_completed=1)
    after = dict(before, rim_tips=True, cases=[candidate])
    result = compare(before, after)
    assert result["gains"] == result["completed"] == 1 and result["losses"] == 0
    candidate["predicted"] = "modified"
    with pytest.raises(ValueError, match="link IDs"):
        compare(before, after)


def test_rescan_preserves_accessory_and_recovers_subgrid_strip(tmp_path):
    from hashlib import sha256

    def rect(left, right, half):
        points = plane(0)
        points[:, 0] = np.where(points[:, 0] < 0, left, right)
        points[:, 1] = np.sign(points[:, 1])*half
        return points

    src = tmp_path/"raw"
    weights = np.zeros(833, "<f4")
    weights[-1] = 1
    model = tmp_path/"model"
    model.write_bytes(b"GLE2"+weights.tobytes())
    flags = ["--sheet", "--link-model", model, "--link-sha", sha256(model.read_bytes()).hexdigest(),
             "--fan-guard", "--rim-tips", "--rescan"]
    parts = [rect(-.8, -.15, .65), rect(.55, .65, .105)]
    np.concatenate(parts).tofile(src)
    separate = run(src, tmp_path/"separate", *flags)
    assert separate["rescan"] == "fallback" and separate["side"] == 16
    assert trimesh.load_mesh(tmp_path/"separate/mesh.obj", process=False).body_count == 2
    np.concatenate(parts+[rect(-.15, .55, .025)]).tofile(src)
    joined = run(src, tmp_path/"joined", *flags)
    assert joined["rescan"] == "selected" and joined["side"] == 31
    assert trimesh.load_mesh(tmp_path/"joined/mesh.obj", process=False).body_count == 1
    assert (tmp_path/"separate/crossings.bin").read_bytes() == (tmp_path/"joined/coarse.bin").read_bytes()
    run(tmp_path/"joined/crossings.bin", tmp_path/"replay", "--sheet", "--rim-tips",
        "--links", tmp_path/"joined/predicted.gxl", mode="decode")
    assert (tmp_path/"joined/mesh.obj").read_bytes() == (tmp_path/"replay/mesh.obj").read_bytes()
    limited = run(src, tmp_path/"limited", *flags, "--max-events", str(joined["coarse_events"]))
    assert limited["rescan"] == "fallback" and "budget" in limited["rescan_reason"]
    assert (tmp_path/"limited/mesh.obj").read_bytes() == (tmp_path/"separate/mesh.obj").read_bytes()
    run(src, tmp_path/"bad", "--sheet", "--rescan", fails=True)


def test_rescan_comparison_binds_coarse_payload():
    from scripts.compare_sheet_fans import compare

    row = dict(id="a", source="mesh", payload="hits", reference=dict(intersection_pairs=0),
               reference_pieces=1, pieces=2, intersection_pairs=0, nonmanifold_vertices=0,
               predicted="links", wrong_pairs=1)
    before = dict(model="model", fan_guard=True, rim_tips=True, n=1, links=False, boundary=False,
                  format="directed-sheet-val-v2", side=64, offset=18, cases=[row])
    fine = dict(row, coarse_payload="hits", payload="fine", predicted="new", pieces=1,
                rescan="selected", side=127)
    after = dict(before, rescan=True, cases=[fine])
    result = compare(before, after)
    assert result["gains"] == result["selected"] == 1
    fine["coarse_payload"] = "mismatch"
    with pytest.raises(ValueError, match="unmatched"):
        compare(before, after)


def test_fold_candidates_require_nonparallel_normals(tmp_path):
    from genesis_lite.gre.layers.face_links import write_links

    # Two sloping surfaces close at x=.7, beyond the last x=.6 hits.
    v = np.vstack([plane(0)[[0, 1, 2, 5]], plane(.005)[[0, 1, 2, 5]]])
    v[4:, 2] += .06*(.7-v[4:, 0])
    f = np.array([[0, 1, 2], [0, 2, 3], [4, 6, 5], [4, 7, 6], [2, 1, 5], [2, 5, 6]])
    src = tmp_path/"raw"
    v[f].tofile(src)
    run(src, tmp_path/"scan", mode="scan")
    payload = tmp_path/"scan/crossings.bin"
    labels = tmp_path/"labels"
    write_links(v, f, payload, labels)
    args = ["--sheet", "--links", labels]
    old = run(payload, tmp_path/"old", *args, mode="structured")
    new = run(payload, tmp_path/"new", *args, mode="folds")
    assert old["blocked_faces"] > 0 and new["blocked_faces"] == 0
    pairs = np.fromfile(tmp_path/"new/pairs.f32", "<f4").reshape(-1, 33)
    turns = pairs[(pairs[:, 10] == 1) & (pairs[:, 28] == 1)]
    assert len(turns) == 10 and np.all(turns[:, 27] > .05)


def test_fold_bridges_cannot_certify_each_other(tmp_path):
    from hashlib import sha256

    low, high = plane(0), plane(.005)[::-1].copy()
    high[:, 2] += .06*(.7-high[:, 0])
    src = tmp_path/"raw"
    np.concatenate([low, high]).tofile(src)
    run(src, tmp_path/"scan", mode="scan")
    payload = tmp_path/"scan/crossings.bin"
    # Prefer straight continuation inside each sheet. Give any remaining
    # pair a positive logit to force several false bridges along the rim.
    weights = np.zeros(961, "<f4")
    weights[11], weights[928], weights[-1] = 1, 4, 1
    model = tmp_path/"model"
    model.write_bytes(b"GLE3"+weights.tobytes())
    args = ["--sheet", "--link-model", model, "--link-sha", sha256(model.read_bytes()).hexdigest()]
    run(payload, tmp_path/"unguarded", *args, mode="decode", fails=True)
    info = run(payload, tmp_path/"guarded", *args, "--fan-guard", mode="decode")
    assert info["fold_proposed"] == info["fold_unsupported"] > 1
    mesh = trimesh.load_mesh(tmp_path/"guarded/mesh.obj", process=False)
    assert mesh.body_count == 2 and mesh.is_winding_consistent


def test_rim_band_resolves_identical_observations_and_preserves_surface_ids(tmp_path):
    from hashlib import sha256

    raw = tmp_path/"raw"
    np.concatenate([plane(0), plane(.002)[::-1]]).tofile(raw)
    run(raw, tmp_path/"scan", mode="scan")
    payload = tmp_path/"scan/crossings.bin"
    model = tmp_path/"links"
    w = np.zeros(833, "<f4")
    w[-1] = 1
    model.write_bytes(b"GLE2"+w.tobytes())
    args = ["--sheet", "--link-model", model, "--link-sha", sha256(model.read_bytes()).hexdigest(),
            "--fan-guard", "--rim-tips"]
    base = run(payload, tmp_path/"base", *args, "--rim-features", mode="decode")
    # A single directive along the right rim. Face id = 3*cell+axis.
    faces = [v["face"] for v in base["rim_sites"] if v["face"]%3 == 1 and v["face"]//(3*16*16) == 12]
    assert len(faces) == 10 and base["rim_eligible"] == 40
    band = dict(first="front", second="lining", faces=faces, relation="must_connect", confidence=1.)
    doc = dict(format="genesis.rim.v1", mode="F", source="user", meters_per_unit=None,
               payload_sha256=sha256(payload.read_bytes()).hexdigest(), bands=[band], regions={
                   "front": dict(part_id="cuff", layer="outer", material_ref="cotton"),
                   "lining": dict(part_id="cuff", layer="inner", material_ref=None)})
    path = tmp_path/"spec.json"

    def decode(name, *, hard=True, bad=False, wrong_hash=False):
        path.write_text(json.dumps(doc))
        sha = sha256(path.read_bytes()).hexdigest()
        return run(payload, tmp_path/name, *args, "--rim-spec", path,
                   "--trusted-rim-sha" if hard else "--rim-sha", "0"*64 if wrong_hash else sha,
                   mode="decode", fails=bad)

    info = decode("fold")
    assert info["sheet_candidate_only"] and info["rim_added"] == 10 and info["rim_spec"] == doc
    mesh = trimesh.load_mesh(tmp_path/"fold/mesh.obj", process=False)
    assert mesh.body_count == 1 and mesh.is_winding_consistent
    for site in info["rim_sites"]:
        assert site["connected"] and not site["supported"] and site["band"] == 0
        assert np.allclose(mesh.vertices[site["vertices"], 2], [0., .002], atol=3e-6)
    run(payload, tmp_path/"replay", "--sheet", "--links", tmp_path/"fold/predicted.gxl",
        "--rim-tips", mode="decode")
    assert (tmp_path/"fold/mesh.obj").read_bytes() == (tmp_path/"replay/mesh.obj").read_bytes()
    decode("no-authority", hard=False, bad=True)
    decode("bad-sha", wrong_hash=True, bad=True)
    doc["source"] = "predicted"
    decode("escalate", bad=True)
    soft = decode("wrong-intent", hard=False)
    assert soft["rim_denied"] == 10 and soft["rim_added"] == 0
    doc["source"] = "user"
    band["relation"] = "must_separate"
    decode("separate")
    band.update(relation="unknown", confidence=0.)
    decode("unknown")
    for name in ("wrong-intent", "unknown", "separate"):
        for file in ("mesh.obj", "predicted.gxl"):
            assert (tmp_path/name/file).read_bytes() == (tmp_path/"base"/file).read_bytes()
    band["faces"] = [faces[0]]*2
    decode("duplicate", bad=True)
    band["faces"] = [0]
    decode("missing", bad=True)
    band["faces"] = faces
    doc["meters_per_unit"] = 0
    decode("zero-scale", bad=True)
    doc["meters_per_unit"] = None
    doc["regions"]["lining"]["dynamic"] = True
    decode("extra-capability", bad=True)
    del doc["regions"]["lining"]["dynamic"]
    band["relation"] = "must_connect"
    decode("untrusted-confidence", bad=True)
    band["confidence"] = 1.
    doc["payload_sha256"] = "1"*64
    decode("stale", bad=True)
    rim = tmp_path/"rim"
    weights = np.zeros(961, "<f4")
    weights[-1] = 8
    rim.write_bytes(b"GRM1"+weights.tobytes())
    flags = ["--rim-model", rim, "--rim-model-sha", sha256(rim.read_bytes()).hexdigest()]
    info = run(payload, tmp_path/"learned", *args, *flags, mode="decode")
    assert info["rim_denied"] == 40 and info["rim_added"] == 0
    run(payload, tmp_path/"bad-rim", *args, *flags[:-1], "0"*64, mode="decode", fails=True)
    run(payload, tmp_path/"no-guard", *args[:-2], *flags, mode="decode", fails=True)
    rim.write_bytes(b"GLE3"+weights.tobytes())
    run(payload, tmp_path/"wrong-model", *args, *flags[:-1], sha256(rim.read_bytes()).hexdigest(),
        mode="decode", fails=True)


@pytest.mark.parametrize("curved", [False, True])
def test_qef_probe_keeps_original_and_only_reports_interior_centers(tmp_path, curved):
    from genesis_lite.gre.layers.face_links import write_links, SHIFT
    mesh = trimesh.creation.icosphere(subdivisions=2, radius=.73) if curved else trimesh.Trimesh(
        plane(0)[[0, 1, 2, 5]], [[0, 1, 2], [0, 2, 3]], process=False)
    raw = tmp_path/"raw"
    mesh.triangles.astype("<f4").tofile(raw)
    run(raw, tmp_path/"scan", mode="scan")
    payload = tmp_path/"scan/crossings.bin"
    links = tmp_path/"links"
    write_links(mesh.vertices, mesh.faces, payload, links)
    args = ["--sheet", "--links", links, "--rim-tips", "--rim-contour"]
    run(payload, tmp_path/"bad", "--sheet", "--probe-qef", mode="decode", fails=True)
    base = run(payload, tmp_path/"base", *args, mode="decode")
    info = run(payload, tmp_path/"probe", *args, "--probe-qef", mode="decode")
    assert "qef_proposals" not in base and info["qef_eligible"] > 0
    assert (tmp_path/"base/mesh.obj").read_bytes() == (tmp_path/"probe/mesh.obj").read_bytes()
    assert bool(info["qef_proposals"]) == curved
    from scipy.spatial import cKDTree
    original = trimesh.load_mesh(tmp_path/"base/mesh.obj", process=False)
    data = DirectedEdges.read(payload)
    edges = np.repeat(data.edges, np.diff(data.offsets), axis=0)
    xyz = edges[:, :3].astype(float)
    xyz[np.arange(len(edges)), edges[:, 3]] += data.fraction.clip(.0003, .9997)
    tree = cKDTree((xyz+SHIFT)/7.5-1)
    for move in info["qef_proposals"]:
        v = move["vertex"]
        target = np.array(move["target"])
        local = (target+1)*7.5-SHIFT-move["cell"]
        assert (local > 0).all() and (local < 1).all() and move["gain"] > 0
        assert 1e-6 < np.linalg.norm(target-original.vertices[v])*7.5 <= .25
        fan = original.faces[(original.faces == v).any(1)]
        assert len(fan) >= 4 and (fan[:, 0] == v).all()
        assert np.array_equal(fan[:, 2], np.roll(fan[:, 1], -1))
        ring = original.vertices[fan[:, 1]]
        dist, idx = tree.query(ring)
        assert dist.max() < 1e-9
        normals = data.normal[idx].astype(float)
        normals /= np.linalg.norm(normals, axis=1, keepdims=True)
        old = original.vertices[v]
        residual = np.sum(normals*(ring-old), axis=1)
        rhs = normals.T @ residual
        step = np.linalg.solve(normals.T @ normals + .01*len(ring)*np.eye(3), rhs)
        np.testing.assert_allclose(target, old+step, atol=1e-8, rtol=0)
        assert move["gain"] == pytest.approx(step @ rhs*7.5**2/len(ring), rel=1e-5, abs=1e-11)


def test_qef_protects_observations_and_falls_back_on_sheet_contact(monkeypatch):
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    from probe_patch_qef import apply
    points = [[.5, .5, .4], [.1, .1, .4], [.9, .1, .4], [.9, .9, .4], [.1, .9, .4],
              [.1, .1, .45], [.9, .1, .45], [.9, .9, .45], [.1, .9, .45]]
    mesh = trimesh.Trimesh(np.array(points)-1, [[0, 1, 2], [0, 2, 3], [0, 3, 4], [0, 4, 1],
                                                 [5, 6, 7], [5, 7, 8]], process=False)
    move = dict(vertex=0, cell=[0, 0, 0], target=[-.5, -.5, -.5])
    with pytest.raises(ValueError, match="protected"):
        apply(mesh, [move], mesh.vertices, 1.)
    with pytest.raises(ValueError, match="protected"):
        apply(mesh, [dict(move, vertex=1)], mesh.vertices[2:], 1.)
    candidate, status = apply(mesh, [move], mesh.vertices[1:], 1.)
    assert candidate is mesh and status == "audit"


def test_qef_confirmation_disjoint_sources_and_complete_seeds(monkeypatch):
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    from probe_patch_qef import confirmation
    clean = dict(nonmanifold_vertices=0, intersection_pairs=0)
    runs = []
    for seed in (17, 29, 43):
        pairs = []
        for name, source in [("old", "a"), ("alias", "b"), ("partial", "c"),
                             ("invalid", "d"), ("keep", "e"), ("copy", "e")]:
            if name == "partial" and seed == 43:
                continue
            row = dict(id=name, source=source, seed=seed, grid=64, mesh="x", reference=clean,
                       pieces=1, reference_pieces=1, **clean)
            if name == "invalid" and seed == 29:
                row["intersection_pairs"] = 1
            pairs.append((row, None))
        runs.append(dict(pairs=pairs))
    previous = [dict(id="old", source="b")]
    chosen = confirmation(runs, previous, count=1)
    assert [(r["id"], r["seed"]) for r in chosen] == [("copy", s) for s in (17, 29, 43)]
    with pytest.raises(ValueError, match="insufficient"):
        confirmation(runs, previous, count=2)
