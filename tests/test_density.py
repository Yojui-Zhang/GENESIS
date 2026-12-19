import pytest

from scripts.compare_density import accept, compare, retry


def sample(**kw):
    return dict(dict(id="a", source="src", model="m", seed=17, grid=64,
                     reference={"intersection_pairs": 0}, reference_pieces=1,
                     nonmanifold_vertices=0, intersection_pairs=0, pieces=2,
                     f5=.99, scan_wall_ms=1, decode_wall_ms=2, peak_kib=9), **kw)


def test_requires_explicit_permission_and_single_surface():
    low = {"pieces": 2}
    assert not retry(low)
    for flags in [dict(single=None), dict(single=False), dict(rescan=False), dict(unlocked=False)]:
        assert not retry(low, **dict(dict(single=True, rescan=True, unlocked=True), **flags))
    for change in [{"pieces": 1}, {"rejected": "over budget"}]:
        assert not retry(dict(low, **change), single=True, rescan=True, unlocked=True)
    assert retry(low, single=True, rescan=True, unlocked=True)
    with pytest.raises(ValueError):
        compare([sample(reference_pieces=2)], [sample(reference_pieces=2, grid=128)])


@pytest.mark.parametrize("change", [dict(rejected="intersection", f5=0), dict(pieces=2),
                                    dict(nonmanifold_vertices=1), dict(intersection_pairs=1)])
def test_fallback_charges_both_attempts(change):
    high = dict(sample(grid=128, pieces=1), **change)
    assert not accept(high)
    r = compare([sample()], [high])
    assert r["fallback"] == ["a"] and r["C"]["total_ms"] == 6
    assert r["C"]["clean"] == 0 and r["C"]["f5"] == .99


def test_keep_clean_output_and_ignore_reference_quality():
    low = [sample(), sample(id="b", pieces=1)]
    high = [sample(grid=128, pieces=1, f5=.8), sample(id="b", grid=128)]
    r = compare(low, high)
    assert r["retries"] == ["a"] and r["C"]["clean"] == 2
    assert r["C"]["losses"] == [] and r["B"]["losses"] == ["b"]
    assert r["C"]["attempts"] == 3 and not r["C"]["passes"]
    with pytest.raises(ValueError):
        compare(low, high[::-1])


def test_retention_protects_small_component_and_orientation():
    import numpy as np
    import trimesh
    from scripts.audit_density_retention import retention

    mesh = trimesh.Trimesh([[0, 0, 0], [1, 0, 0], [0, 1, 0]], [[0, 1, 2]], process=False)
    points = np.array([[.1, .1, 0], [.2, .1, 0], [.1, .3, .004], [.1, .4, .004]])
    normals = np.tile([0., 0., 1.], (4, 1))
    groups = np.array([1, 1, 2, 2])
    assert retention(points, normals, groups, mesh, 1)["keep"]
    lost = retention(points, normals, groups, mesh, 2)
    assert not lost["keep"] and lost["parts"][1]["distant"] == 2
    normals[2:] *= -1
    flipped = retention(points, normals, groups, mesh, 1)
    assert not flipped["keep"] and flipped["parts"][1]["reversed"] == 2
    with pytest.raises(ValueError):
        retention(points, normals, groups, mesh, float("nan"))


def test_frozen_geometry_allows_only_cost_drift():
    from scripts.compare_density import evidence_digest
    doc = dict(binary="exe", cases=[sample()])
    original = evidence_digest(doc)
    doc["cases"][0].update(scan_wall_ms=8, peak_kib=100)
    assert evidence_digest(doc) == original
    doc["cases"][0]["pieces"] = 1
    assert evidence_digest(doc) != original


def test_support_checks_distance_to_triangle_and_orientation():
    import numpy as np
    import trimesh
    from scripts.audit_density_retention import support

    v = np.array([[0., 0., 0.], [1., 0., 0.], [0., 1., 0.]])
    mesh = trimesh.Trimesh(np.vstack((v, v+[0, 0, .004])), [[0, 2, 1], [3, 4, 5]], process=False)
    points = np.array([[.2, .2, 0.], [.9, .9, 0.]])
    normals = np.tile([0., 0., 1.], (2, 1))
    assert support(points, normals, mesh, 1).tolist() == [True, False]
    assert not support(points, normals, mesh, 2).any()
