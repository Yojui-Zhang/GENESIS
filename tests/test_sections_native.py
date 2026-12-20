"""CPU integration checks with the locally exported frozen research bundle."""
import json
from pathlib import Path
import shutil
import subprocess

import pytest


@pytest.fixture
def native(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]/"scripts"))
    import check_sections as api
    if not api.BIN.exists() or not api.BUNDLE.exists():
        pytest.skip("run build_sections.sh and export_sections.py with the E2k–m checkpoints")
    api.bundle()
    return api


def raw(api, work, req, *, model=None, sha=None):
    path = work/"input.json"
    path.write_text(req if isinstance(req, str) else json.dumps(req))
    return subprocess.run([api.BIN, model or api.BUNDLE, sha or api.bundle(), path, work/"out"],
                          timeout=20, text=True, capture_output=True)


def test_live_seeded_static_replay_and_protection(native, tmp_path):
    req = native.request(17, 9, (2, 1.1))
    a = native.run(tmp_path/"first", req)
    b = native.run(tmp_path/"again", req)
    assert a["mesh_sha256"] == b["mesh_sha256"] and a["field_sha256"] == b["field_sha256"]
    assert a["components"] == [0] and abs(a["span"][2]-9) < .5
    assert a["static"]["status"] == "PASS" and a["world_commit"] is False
    assert raw(native, tmp_path, req).returncode == 0
    receipt = (tmp_path/"out/report.json").read_bytes()
    assert raw(native, tmp_path, native.request(43, "flat")).returncode == 1
    assert (tmp_path/"out/report.json").read_bytes() == receipt
    assert not list(tmp_path.glob("*.stage-*"))


def test_topology_reject_and_budget_unknown(native, tmp_path):
    r = native.run(tmp_path/"leak", native.request(17, "tall", (2.9, 1.2), (1, 0)))
    assert r["status"] == "FAIL" and not r["topology"] and r["static"]["status"] == "PASS"
    u = native.run(tmp_path/"limit", native.request(17, "tall", (2, 1.1), max_tests=1))
    assert u["status"] == "UNVERIFIED" and u["static"]["unverified"]
    assert not list(tmp_path.rglob("*.obj"))


def test_manifest_before_use(native, tmp_path):
    req = native.request(29, "flat", (1.1, 2))
    assert raw(native, tmp_path, req, sha="0"*64).returncode == 1
    model = tmp_path/"broken"
    shutil.copytree(native.BUNDLE, model)
    bad = model/"scaled-29.onnx"
    bad.write_bytes((model/"scaled-17.onnx").read_bytes())
    result = raw(native, tmp_path, req, model=model)
    assert result.returncode == 1 and "digest mismatch" in result.stderr
    assert not (tmp_path/"out").exists() and not list(tmp_path.glob("*.stage-*"))


def test_invalid_or_ambiguous_requests(native, tmp_path):
    req = native.request(17, "flat", (1.6, 1.6))
    for bad in (dict(seed=1), dict(height=19), dict(axes=[0, 2]), dict(center=[2, 1]),
                dict(format="next"), dict(profile="fixed"), dict(height=True), dict(max_tests=0),
                dict(command="ignored"), dict(axes=[2, "1"]), dict(height=float("nan"))):
        assert raw(native, tmp_path, req | bad).returncode == 1
    assert raw(native, tmp_path, '{"seed": 17,'+json.dumps(req)[1:]).returncode == 1
    assert not (tmp_path/"out").exists()


def test_detail_has_fixed_queries_shared_field_and_shared_edges(native, tmp_path):
    from study_sections import section_radii
    import numpy as np
    import trimesh
    paths = ("coarse", "uniform", "adaptive")
    logs = [native.run(tmp_path/k, native.request(17, "flat", (2.3, 2.3), detail=k)) for k in paths]
    assert len({r["field_sha256"] for r in logs}) == 1
    assert len({r["mesh_sha256"] for r in logs}) == 3
    assert [r["detail_queries"] for r in logs] == [0, 576, 576]
    assert logs[1]["blocks"] == logs[2]["blocks"]
    for k, log in zip(paths, logs):
        assert log["static"]["status"] == "PASS" and log["components"] == [0]
        mesh = trimesh.load_mesh(tmp_path/k/"candidate/mesh.obj", process=False)
        rays = section_radii(mesh, (0, 0), 64)
        assert rays.shape == (64, 2) and np.all(rays[:, 1] > rays[:, 0])
        if k == "adaptive":
            assert rays[56, 0] == pytest.approx(2.292902, abs=1e-5)
            # Cyclic re-indexing of each triangle cannot create a hole in the section.
            mesh.faces = np.roll(mesh.faces, 1, 1)
            np.testing.assert_array_equal(section_radii(mesh, (0, 0), 64), rays)


def test_detail_cannot_override_coarse_or_reset_contact_limit(native, tmp_path):
    r = native.run(tmp_path/"wall", native.request(17, "tall", (2.9, 1.2), (1, 0), detail="adaptive"))
    assert r["detail_queries"] == 0 and r["status"] == "FAIL"
    before = native.run(tmp_path/"old", native.request(17, "tall", (2, 1.1)))
    limited = native.request(17, "tall", (2, 1.1), detail="adaptive", max_tests=before["static"]["triangle_tests"])
    r = native.run(tmp_path/"limited", limited)
    assert r["status"] == "UNVERIFIED" and r["coarse_check"]["status"] == "PASS"
    assert raw(native, tmp_path, native.request(17, "tall", detail="adaptive")).returncode == 1


def test_pin_pair_is_verified_and_locked_radius_never_relaxes(native, tmp_path):
    import numpy as np
    import trimesh
    from study_gauge import check_receipt
    pin = dict(radius=1.67, gap=.06, growth=.35, guide=True)
    params = native.request(17, "flat", (1.6, 1.6), (0, 0), detail="adaptive")
    def probe(name, **overrides):
        req = params | {"pin": pin | overrides}
        receipt = native.run(tmp_path/name, req)
        check_receipt(receipt, req)
        return receipt
    no = probe("none", guide=False)
    a = probe("guided")
    locked = probe("locked", growth=0)
    far = probe("large", radius=2.2)
    assert no["status"] == locked["status"] == far["status"] == "FAIL"
    assert no["field_sha256"] == locked["field_sha256"]
    assert no["pin_check"]["pairs"][0]["witness"]["classification"] == "penetration"
    assert a["status"] == "PASS" and a["effective_axes"][0] <= 1.95
    path = tmp_path/"guided/candidate/gauge/mesh.obj"
    gauge = trimesh.load_mesh(path, process=False)
    assert gauge.is_volume and gauge.bounds[0, 2] < -1 and gauge.bounds[1, 2] > 1
    loop = gauge.vertices[:48, :2]
    apothem = np.linalg.norm((loop+np.roll(loop, -1, axis=0))*.5, axis=-1)/a["grid_pitch"]
    np.testing.assert_allclose(apothem, pin["radius"]+pin["gap"], atol=1e-9)
    # Only the gauge check exhausts this limit. The earlier static checks cannot grant clearance.
    limit = a["coarse_check"]["static"]["triangle_tests"] + a["static"]["triangle_tests"] + 1
    u = native.run(tmp_path/"limited", params | dict(pin=pin, max_tests=limit))
    assert u["pin_check"]["max_tests"] == 1 and u["status"] == "UNVERIFIED"
    for bad in (dict(growth=1), dict(guide="true"), dict(gap=-.01), dict(radius=0.), dict(loose=True)):
        assert raw(native, tmp_path, params | {"pin": pin | bad}).returncode == 1


@pytest.mark.parametrize(("seed", "height"), [(17, "tall"), (29, "flat"), (43, "tall")])
def test_wall_support_requires_outside_permission(native, tmp_path, seed, height):
    from study_wall import check_region, read_field
    pin = dict(radius=.7, gap=.06, growth=0, guide=False)
    spec = native.request(seed, height, (2.9, 1.2), (1, 0), detail="adaptive", pin=pin)
    def check(name, limit, guide):
        return native.run(tmp_path/name, spec | dict(wall=dict(guide=guide, minimum=.75, allowance=limit)))
    original, locked, new = check("verify", 1, False), check("locked", 0, True), check("support", 1, True)
    assert original["status"] == locked["status"] == "FAIL"
    assert original["field_sha256"] == locked["field_sha256"] != new["field_sha256"]
    assert new["status"] == new["section"]["status"] == new["pin_check"]["status"] == "PASS"
    assert new["effective_axes"] == spec["axes"] and new["request"]["center"] == spec["center"]
    assert new["section"]["min_wall"] >= .75 and 0 < new["support"]["max_shift"] <= 1
    before, after = [read_field(tmp_path/k) for k in ("verify", "support")]
    assert check_region(before, after, spec["axes"], spec["center"]) > 0
    for bad in (dict(minimum=0), dict(allowance=1.1), dict(guide=2), dict(overwrite=True)):
        wall = dict(minimum=.75, allowance=1, guide=True) | bad
        assert raw(native, tmp_path, spec | {"wall": wall}).returncode == 1


def test_original_first_budget_and_lock(native, tmp_path):
    from study_original_first import budget

    req = native.request(17, 'flat', (2.9, 1.2), (1, 0), detail='adaptive', original_first=True,
                         wall=dict(guide=True, minimum=.75, allowance=1),
                         pin=dict(guide=True, growth=.35, radius=1.15, gap=.06))
    result = native.run(tmp_path/'full', req)
    first = result['original_attempt']
    assert result['status']=='PASS' and first['confirmed_conflict']
    total = budget(result)
    used = 80000000-result['coarse_check']['static']['max_tests']
    assert 0 < used < total
    for cap in (1, used, used+1, total-1):
        limited = native.run(tmp_path/f'limit-{cap}', req | dict(max_tests=cap))
        assert limited['status']=='UNVERIFIED' and budget(limited)==cap
        assert ('original_attempt' in limited) == (cap>used)
    locked = native.run(tmp_path/'locked', req | dict(pin=req['pin'] | dict(growth=0)))
    assert locked['status']=='FAIL' and 'original_attempt' not in locked
    assert locked['field_sha256']==first['field_sha256']
    # Positive circular clearance, but smaller than the 96-side vertex overshoot.
    tight = first['channel_radius']/result['grid_pitch']-.06-.0001
    unknown = native.run(tmp_path/'unknown', req | dict(pin=req['pin'] | dict(radius=tight)))
    assert unknown['status']=='UNVERIFIED' and unknown['reason']=='insufficient gauge resolution'
    assert 'original_attempt' not in unknown and 'pin_check' not in unknown


def test_original_first_preserves_tight_bore(native, tmp_path):
    from study_original_first import budget

    req = native.request(29, 'flat', (2.9, 1.2), (1, 0), detail='adaptive',
                         wall=dict(guide=True, minimum=.75, allowance=1),
                         pin=dict(guide=True, growth=.35, radius=1.15, gap=.06))
    original = native.run(tmp_path/'base', req | dict(pin=req['pin'] | dict(radius=.7)))
    kept = native.run(tmp_path/'preserved', req | dict(original_first=True))
    assert kept['status']=='PASS' and kept['gauge_sides']==96 and 'original_attempt' not in kept
    assert kept['mesh_sha256']==original['mesh_sha256'] and budget(kept)>0
    assert raw(native, tmp_path, req | dict(original_first='yes')).returncode==1
