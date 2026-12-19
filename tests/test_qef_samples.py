"""Paired F5 diagnostics must preserve face identity and local losses."""
from pathlib import Path

import numpy as np
import pytest
import trimesh


def test_qef_transport_preserves_correspondence(monkeypatch):
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    from audit_qef_samples import compare, transport
    faces = [[0, 1, 2]]
    old = trimesh.Trimesh([[0., 0, 0], [1., 0, 0], [0., 1., 0]], faces, process=False)
    new = old.copy()
    new.vertices[2] *= 2
    moved, ratio = transport(old, new, np.array([[.3, .2, 0]]), [0])
    np.testing.assert_allclose(moved, [[.3, .4, 0]])
    np.testing.assert_allclose(ratio, [2.])
    new.faces = [[1, 2, 0]]
    with pytest.raises(ValueError, match="identity"):
        transport(old, new, np.array([[.3, .2, 0]]), [0])
    shifted = old.copy().apply_translation([0., 0., .006])
    report = compare(old, shifted, old)
    assert report["before"] == 1 and report["fixed"] == report["weighted"] == report["after"] == 0
    assert report["forward"]["lost"] == report["reverse"]["lost"] == 8192
