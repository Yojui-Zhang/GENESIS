import json
from pathlib import Path
import subprocess

import pytest


@pytest.fixture
def study(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]/"scripts"))
    import study_selective
    return study_selective


def test_recheck_selective(study):
    report = json.loads(Path("docs/results_reuse/r12_selective.json").read_bytes())
    rows, controls = report["rows"], report["controls"]
    old = study.baseline()
    assert study.assess(rows, controls, old) == report["checks"]
    # Keep the R12 counterexample pinned. Isolate retention on a copy in memory.
    failed = [x for x in rows if not x["delta"]["quality"]]
    assert len(failed) == 1
    case = failed[0]
    assert (case["group"], case["A"]["seed"], case["A"]["radius"]) == ("south", 29, 1.26)
    assert case["A"]["support"]["columns"] == 49
    assert case["C"]["mesh"] == case["B"]["mesh"] != case["A"]["mesh"]
    assert case["delta"]["volume_delta"] > .05
    case["C"]["mesh"] = case["A"]["mesh"]
    assert study.assess(rows, controls, old)["retention"]
    probe = next(x["C"]["probes"][0] for x in rows if x["C"]["probes"])
    probe["wall"] = .75
    assert not study.assess(rows, controls, old)["evidence"]
    preserved = next(x for x in rows if x["A"].get("deep"))
    preserved["C"]["mesh"] = "changed"
    assert not study.assess(rows, controls, old)["retention"]
    controls[1]["probes"] = [probe]
    assert not study.assess(rows, controls, old)["controls"]


@pytest.mark.parametrize("change", [{"measure_first": 1}, {"measure_first": False}, {"guide": False}])
def test_invalid_selective_request(study, change, tmp_path):
    if not study.BIN.exists() or not study.support.base.MODEL.exists():
        pytest.skip("requires R12 build and section bundle")
    base = study.support.base
    req = study.request(17, .81, "known-C")
    req["wall"].update(change)
    path, out = tmp_path/"input.json", tmp_path/"output"
    path.write_text(json.dumps(req))
    p = subprocess.run([study.BIN, base.MODEL, base.R6["manifest"], path, out],
                       text=True, capture_output=True, timeout=10)
    assert p.returncode == 1 and "expected guided measure_first" in p.stderr and not out.exists()
