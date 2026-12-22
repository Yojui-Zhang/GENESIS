from pathlib import Path

import numpy as np
import pytest


@pytest.fixture
def depth(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]/"scripts"))
    import study_depth
    return study_depth


def test_first_wall_and_open_ends(depth):
    values = np.array([[1, -1, 1, -1, 1], [1, 1, 1, 1, 1],
                       [-1, 1, 1, 1, 1], [1, 1, 1, 1, -1]], float)
    np.testing.assert_allclose(depth.first_width(values, .5), [.5, 0, np.nan, np.nan])


def test_stop_at_first_thin_layer_and_preserve_uncertainty(depth):
    m = np.ones((25, 128))
    m[10, 1] = .749
    m[20, 2] = 0
    s = np.ones((2, *m.shape))
    e = s.copy()
    s[0, 10, 1] = .74
    e[:, 20, 2] = .74
    result = depth.compare(s, e, m)
    assert result["depths"][2] == [.125, .875, .25]
    assert result["flips"] == [1, 0]
    assert [w["source"] for w in result["witnesses"]] == ["unknown", "E"]
    m[12, 0] = np.nan
    assert "unknown" in depth.compare(s, e, m)


def test_analytic_flat_wall(depth):
    # Along +X an ideal radius 2 bore in a box ending at X=3 leaves one pitch.
    axis = abs(np.arange(24)-11.5)
    field = np.maximum(axis[:, None, None]-3., axis[None, None, :]-1.25)
    field = np.maximum(field, axis[None, :, None]-3.)
    widths = depth.field_widths(field, [0., 0.], [2., 2.])
    np.testing.assert_allclose(widths[:, 12, 0], 1.)
    np.testing.assert_allclose(widths[:, 0, 0], 0.)
