"""An improved mean cannot hide lost geometry or an unresolved case."""
from pathlib import Path

import pytest


def test_resolution_tradeoff(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    from study_ed import summary

    def valid(score, match=True):
        return dict(status="valid", match=match, f025=score, f05=score,
                    silhouette=score, degrees=1, mean_pct=.1, p95_pct=.2)

    def case(name, before, after):
        return dict(id=name, methods={"32": dict(status="reject"), "64": before, "128": after})

    cases = [case("gain", valid(.1), valid(1)), case("lost", valid(.1), valid(.9, False)),
             case("timeout", valid(.3), dict(status="unknown")),
             case("unsafe", valid(.1), dict(status="invalid", f025=1, silhouette=1))]
    report = summary(cases)
    high = report["128"]
    assert high["f025"] == pytest.approx(1.9/4)
    assert report["32"]["paired"] == 0 and report["32"]["f025"] == 0
    assert high["paired"] == 2 and high["new_unknown"] == ["timeout"]
    assert high["lost"] == ["timeout", "unsafe"]
    assert high["topology_losses"] == ["lost", "timeout", "unsafe"]
    assert not high["reference"]
    assert summary(cases[:1])["128"]["reference"]
    assert not summary(cases[:2])["128"]["reference"]


def test_shape_conditions_are_independent(monkeypatch):
    import trimesh
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    from study_shape import evaluate

    column = trimesh.creation.cylinder(radius=1, height=3)
    assert evaluate("column", column)["hit"]
    assert evaluate("sphere", column)["failures"] == ["proportions"]
    assert evaluate("ring", column)["failures"] == ["euler"]
    disk = trimesh.creation.cylinder(radius=1, height=1)
    assert evaluate("disk", disk)["hit"]
    assert evaluate("ring", trimesh.creation.torus(1, .2))["hit"]
    assert evaluate("sphere", trimesh.creation.icosphere())["hit"]
    split = trimesh.util.concatenate([column, disk.apply_translation([4, 0, 0])])
    assert "solid" in evaluate("column", split)["failures"]


def test_probe_failures_and_incomplete_pairs(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    from study_refinement import SEEDS, summarize

    rows = [dict(kind="sphere", seed=s, status="static_pass", hit=True, total_ms=1,
                 xyz=[i, 1, 1], mesh=str(i)) for i, s in enumerate(SEEDS)]
    controls = {("sphere", s, 8):dict(hit=s==17) for s in SEEDS}
    result = summarize(rows, controls)
    assert result["improved"] and result["prompts"]["sphere"]["spread"] == pytest.approx(4/3)
    rows[0].update(hit=False, status="unknown")
    unknown = summarize(rows, controls)
    assert unknown["prompts"]["sphere"]["spread"] is None
    assert not unknown["improved"] and unknown["losses"] == [["sphere", 17]]
    rows[0]["status"] = "static_pass"
    assert not summarize(rows, controls)["improved"]


def test_isolated_probe_requires_strict(tmp_path):
    import subprocess

    folder = Path("build/ed/runtime")
    if not all((folder / name).is_file() for name in ("genesis-run", "genesis-refine-probe")):
        pytest.skip("requires isolated E2b build")
    dest = tmp_path / "output"
    for exe, options, error in [
        ("genesis-run", ["--probe", "half"], "unknown argument"),
        ("genesis-refine-probe", ["--probe", "half"], "requires --strict"),
        ("genesis-refine-probe", ["--strict", "--probe", "other"], "unknown probe"),
    ]:
        p = subprocess.run([folder/exe, "missing", "prompt", dest, *options],
                           capture_output=True, text=True, timeout=10)
        assert p.returncode == 1 and error in p.stderr and not dest.exists()


def test_condition_checks_and_split_integrity(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    from study_conditions import target_checks, verify
    from genesis_lite.gre.data import digest

    source = tmp_path/"manifest"
    source.write_text("original")
    pin = {str(source):digest(source)}
    verify(pin)
    source.write_text("changed")
    with pytest.raises(ValueError, match="input changed"):
        verify(pin)
    targets = dict(coarse=dict(rejected="no surface"),
                   fine=dict(euler=[0], xyz=[1,1,.3]),
                   critic=dict(euler=[0,0], xyz=[1,1,.3]))
    checks = target_checks("ring", targets)
    assert not checks["coarse"]["hit"] and checks["fine"]["hit"]
    assert not checks["critic"]["hit"]


def test_condition_direction_does_not_imply_hits(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    from study_conditions import summarize, VARIANTS, SEEDS

    rows = [dict(variant=v, kind=k, seed=s, budget=b, hit=k=="ring" and v=="original",
                 status="static_pass", ratio=1.1 if k=="column" else .9)
            for v, group in VARIANTS.items() for b in (0,8) for k in group for s in SEEDS]
    summary = summarize(rows)
    assert summary[8]["directional"] == 3 and summary[8]["both"] == 0
    assert summary[8]["stable"] == 0 and summary[8]["hits"]["original"]["ring"] == 3
    rows[-1].update(status="unknown")
    del rows[-1]["ratio"]
    assert summarize(rows)[8]["directional"] == 2
    with pytest.raises(ValueError, match="duplicate"):
        summarize(rows[:-1]+rows[:1])
