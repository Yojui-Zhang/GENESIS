import json
from pathlib import Path

import pytest


@pytest.fixture
def study(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]/"scripts"))
    import study_repair
    return study_repair


def test_same_existing_asset_and_recreation_are_distinct(study):
    report = json.loads(Path("docs/results_reuse/r13_repair.json").read_bytes())
    old = json.loads(Path("docs/results_reuse/r12_selective.json").read_bytes())
    rows = old["rows"] + report["fresh"]
    decisions = report["decisions"]
    assert len(rows) == len(decisions) == 36
    assert all(study.verify(r, d) for r, d in zip(rows, decisions))
    index = next(i for i, r in enumerate(rows) if r["group"] == "south"
                 and r["A"]["seed"] == 29 and r["A"]["radius"] == 1.26)
    decision = decisions[index]
    assert decision["decision"] == "KEEP"
    assert decision["fresh_delta"]["volume_delta"] > .05
    assert not study.verify(rows[index], dict(decision, selected=decision["candidate"]))
    assert not study.verify(rows[index], dict(decision, decision="REPLACE"))
    assert not study.verify(rows[0], dict(decisions[0], volume_delta=.051))


def test_native_repair_respects_source_and_budget(study):
    root = Path("workspace/phase3/selective-1q0xju_9")
    if not root.exists() or not study.BIN.exists():
        pytest.skip("requires R12 frozen assets and R13 research build")
    rows = json.loads(Path("docs/results_reuse/r12_selective.json").read_bytes())["rows"]
    a, c = (study.asset(root, rows[0][k]) for k in "AC")
    assert study.select(a)["decision"] == "NEEDS_REPAIR"
    assert study.select(a, c, limit=1)["decision"] == "UNVERIFIED"
    assert study.select(a, c)["selected"] == c[1]
    keep = study.asset(root, rows[6]["A"])
    assert study.select(keep, [root/"not-present", "0"*64])["selected"] == keep[1]
    study.select([a[0], c[1]], reject="asset digest mismatch")
    study.select(a, study.asset(root, rows[1]["C"]), reject="repair condition mismatch")
