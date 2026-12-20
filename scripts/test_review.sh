#!/usr/bin/env bash
# Exercise real Qt controls in an isolated display. Only the evidence audit uses Python.
set -euo pipefail
cd "$(dirname "$0")/.."
sha256sum --quiet -c configs/studio_sections.sha256 configs/studio_review.sha256
mkdir -p workspace/studio
out=$(mktemp -d workspace/studio/e5-XXXXXXXX)
echo "$out"
timeout 300 xvfb-run -a -s '-screen 0 1500x960x24' env LIBGL_ALWAYS_SOFTWARE=1 VTK_SMP_MAX_THREADS=2 \
    bash scripts/studio.sh --check-review "$out/screens" | tee "$out/actions.log"
python3 -E - "$out" <<'PY'
import hashlib, json, sys
from pathlib import Path

out = Path(sys.argv[1])
paths = dict(line.split() for line in (out/"actions.log").read_text().splitlines())
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
assert set(paths) == {f"pair-{i}" for i in range(17)} | {"wire", "section"}
screens = [out/"screens"/(key+".png") for key in paths]
assert all(p.stat().st_size > 10000 for p in screens)
assert len({sha(p) for p in screens}) >= 11
results = []
for i, expected in enumerate(["PP", "PP", "PP", "FP", "FP", "FF", "FF", "OO", "UU", "PP", "PP", "FP", "FF", "FF", "PP", "PP", "UU"]):
    folder = Path(paths[f"pair-{i}"])
    if i == 7:
        assert folder.parent == Path("workspace/ed/e3a")
        continue
    data = json.loads((folder/"comparison.json").read_bytes())
    assert data["world_commit"] is False
    assert data["binary"] == sha(Path("build/ed/runtime/genesis-sections"))
    pair = []
    for j, status in enumerate(expected):
        d = folder/str(j)
        assert sha(d/"report.json") == data["reports"][j]
        r = json.loads((d/"report.json").read_bytes())
        assert r["manifest_sha256"] == data["manifest"]
        assert r["request"] == json.loads((folder/f"{j}.json").read_bytes())
        if i >= 14 and j == 1:
            assert r["request"]["original_first"] is True
            if i in (14, 15):
                assert r["gauge_sides"] == (96 if i == 14 else 48)
                assert ("original_attempt" in r) == (i == 15)
        if i == 10:
            req = r["request"]
            assert req["height"] == 11.5 and req["seed"] == 43
            assert req["axes"] == [2.35, 1.45] and req["center"] == [.35, -.25]
        assert not r["world_commit"] and r["status"] == dict(P="PASS", F="FAIL", U="UNVERIFIED")[status]
        assert sha(d/"coarse.f32") == r["field_sha256"]
        if status == "P":
            assert sha(d/"mesh.obj") == r["mesh_sha256"]
            if "pin" in r["request"]:
                assert sha(d/"gauge/mesh.obj") == r["gauge_sha256"]
        else:
            assert not list(d.rglob("*.obj"))
        pair.append(r.get("mesh_sha256"))
    results.append(pair)
assert results[0] == results[8] and results[0][0] != results[0][1]
assert results[9] != results[2]
print("E5 OK: 16 native pairs, one offline pair, 19 captures")
PY
