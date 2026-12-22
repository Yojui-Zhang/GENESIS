import json
from pathlib import Path

import pytest
import trimesh


@pytest.fixture
def study(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]/"scripts"))
    import study_offset
    return study_offset


@pytest.mark.parametrize("extra,safe", [(0., False), (.01, True), (-.01, False)])
def test_parallel_wall_limit(study, extra, safe):
    pitch = 2/23
    mesh = trimesh.creation.box(extents=[2*pitch]*3)
    mesh.apply_translation([(2.09+extra)*pitch, 0, 0])
    result = study.offset(mesh, [0., 0.], 1., pitch)
    assert result["safe"] is safe and result["bound_ok"]
    assert result["lower_mm"] == pytest.approx(extra*pitch*1000)
    assert result["sampled_mm"] == pytest.approx(result["lower_mm"])


def test_recheck_offset_gates(study):
    report = json.loads(Path("docs/results_reuse/r8_offset.json").read_bytes())
    groups, controls = report["groups"], report["controls"]
    assert study.checks(groups, controls) == report["checks"]
    assert not study.checks(groups[:-1]+groups[:1], controls)["native"]
    candidate = groups[2][2]
    candidate["safe"] = False
    assert not study.checks(groups, controls)["safety"]
    candidate.pop("q_mm")
    assert not study.checks(groups, controls)["native"]
