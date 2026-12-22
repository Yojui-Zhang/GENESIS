import json
from pathlib import Path
import subprocess

import pytest


@pytest.fixture
def support(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]/"scripts"))
    import study_support
    return study_support


def test_support_gates(support):
    report = json.loads(Path("docs/results_reuse/r11_support.json").read_bytes())
    rows, controls = report["pairs"], report["controls"]
    source = json.loads(Path("docs/results_reuse/r8_offset.json").read_bytes())
    old = {(c["seed"], c["radius"]): c["mesh"] for _, _, c in source["groups"]}
    assert support.assess(rows, controls, old) == report["checks"]
    rows[0]["b"]["agree"] = False
    assert not support.assess(rows, controls, old)["published"]
    rows[1]["b"]["safe"] = False
    assert not support.assess(rows, controls, old)["known"]
    controls[0]["status"] = "UNVERIFIED"
    assert not support.assess(rows, controls, old)["controls"]


@pytest.mark.parametrize("build,depth", [("r11-default", 1.), ("r11", 0.), ("r11", 1.51), ("r11", True)])
def test_reject_depth_before_generation(support, tmp_path, build, depth):
    binary = Path("build")/build/"runtime/genesis-sections"
    if not binary.exists() or not support.base.MODEL.exists():
        pytest.skip("requires the R11 study and baseline builds plus section bundle")
    req = support.request(17, .81, "known-B")
    req["wall"]["half_depth"] = depth
    path = tmp_path/"req.json"
    path.write_text(json.dumps(req))
    dest = tmp_path/"candidate"
    p = subprocess.run([binary, support.base.MODEL, support.base.R6["manifest"], path, dest],
                       text=True, capture_output=True, timeout=10)
    assert p.returncode == 1 and not dest.exists()
    assert ("expected wall" if build == "r11-default" else "number outside") in p.stderr
