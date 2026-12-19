from pathlib import Path

import numpy as np
import pytest
import torch
import trimesh


@pytest.fixture
def sections(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]/"scripts"))
    import study_sections
    return study_sections


def test_distinct_quantized_families(sections, monkeypatch):
    groups = sections.splits()
    assert groups["dev"][0]["group"] == groups["dev"][1]["group"]
    monkeypatch.setattr(sections, "DEV", ((1.6, 1.6), *sections.DEV[1:]))
    with pytest.raises(ValueError, match="overlap"):
        sections.splits()


def test_edit_cannot_modify_solid_exterior_or_escape_box(sections):
    class Positive:
        def __call__(self, uv):
            return torch.ones_like(uv[..., :1])
    field = np.full((24, 24, 24), -1., dtype=np.float32)
    field[:, :, 0] = .1
    field[:, :, 1] = -0.
    out = sections.edit(Positive(), field, (2, 1), (1, -1))
    x, y = np.mgrid[:24, :24]-11.5
    edit = (abs(x-1) <= 3) & (abs(y+1) <= 2)
    assert out[~edit].tobytes() == field[~edit].tobytes()
    assert out[:, :, :2].tobytes() == field[:, :, :2].tobytes()
    assert np.all(out[edit, 2:] > 0)


def test_measurement_uses_mesh_and_request_center(sections):
    mesh = trimesh.creation.annulus(r_min=1, r_max=3, height=5, sections=32)
    mesh.apply_scale([2, 1, 1])
    mesh.apply_translation([1, -1, 0])
    mesh.apply_scale(sections.DX)
    r = sections.section_radii(mesh, (1, -1))
    np.testing.assert_allclose(r, [[2, 6], [1, 3], [2, 6], [1, 3]], atol=1e-6)
    assert sections.section_radii(trimesh.creation.box(), (0, 0)) is None


def test_unknown_cannot_be_removed_from_denominator(sections):
    ok = dict(status="static_pass", hit=True, error=.1)
    failed = dict(status="unknown", hit=False)
    result = sections.summary([dict(id="a", fixed=ok, scaled=ok), dict(id="b", fixed=ok, scaled=failed)])
    assert result["measured"] == 1 and result["n"] == 2
    assert result["lost"] == result["unsafe"] == ["b"]
    assert result["scaled"]["status"]["unknown"] == 1
