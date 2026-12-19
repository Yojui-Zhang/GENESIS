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
