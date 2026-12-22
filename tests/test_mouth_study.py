from pathlib import Path

import numpy as np
import pytest
import trimesh


@pytest.fixture
def study(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]/"scripts"))
    import study_mouth
    return study_mouth


def test_known_meridian_and_shifted_rays(study):
    mesh = trimesh.creation.annulus(r_min=1, r_max=2, height=2.5, sections=128)
    rays, counts, bounds = study.trace(mesh.vertices, mesh.faces)
    np.testing.assert_allclose(rays[1:4], np.tile([1., 2.], (3, 128, 1)))
    assert (counts[1:4] == 2).all() and (counts[::4] == 0).all()
    np.testing.assert_allclose(bounds[::4], .25)


def test_tangent_vertex_contributes_to_limit(study):
    points = np.array([[1., 0., 2.], [2., -1., 0.], [2., -1., 1.]])
    low, high, lines = study.meridian(points, np.array([[0, 1, 2]]), 0.)
    assert low == high == 2 and not len(lines)


def test_blocked_axis_rejected(study):
    with pytest.raises(ValueError, match="open bore"):
        study.analyze(trimesh.creation.box(), [0., 0.], [1., 1.], [None]*5)
