#!/usr/bin/env bash
# Real Qt interaction in an isolated display. Only the evidence audit uses Python.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p workspace/studio
root=$(mktemp -d workspace/studio/check-XXXXXXXX)
echo "$root"
timeout 180 xvfb-run -a -s '-screen 0 1500x960x24' env LIBGL_ALWAYS_SOFTWARE=1 \
    bash scripts/studio.sh --check "$root/screens" | tee "$root/actions.log"
world=$(awk '$1=="create"{print $2"/world"}' "$root/actions.log")
build/runtime/bin/genesis-outfit verify "$world" | tee "$root/history.log"
build/runtime/bin/genesis-glb "$world/r000002" "$root/edited.glb"
python3 - "$root" <<'PY'
from pathlib import Path
from collections import Counter
import json, hashlib, sys

root = Path(sys.argv[1])
cases = {}
for line in (root / "actions.log").read_text().splitlines():
    action, run, asset = line.split()
    result = json.loads((Path(run) / "result.json").read_text())
    assert result["exit"] == {"reject": 2, "unknown": 3}.get(action, 0)
    assert (root / "screens" / (action + ".png")).stat().st_size > 10000
    if result["observed"]:
        for name in ["mesh.obj", "report.json"]:
            assert hashlib.sha256((Path(asset) / name).read_bytes()).hexdigest() == result[name.split(".")[0]+"_sha256"]
    cases[action] = (Path(asset), result)
assert (root / "screens/wire.png").read_bytes() != (root / "screens/object.png").read_bytes()
assert list(cases) == "create color pose reject object reopen unknown".split()
assert len({cases[k][0] for k in ("pose", "reject", "reopen", "unknown")}) == 1
assert (root / "history.log").read_text().startswith("3 revisions,")
assert (root / "edited.glb").read_bytes()[:4] == b"glTF"
assert json.loads(cases["reject"][1]["stderr"])["status"] == "FAIL"
assert json.loads(cases["unknown"][1]["stdout"])["status"] == "UNVERIFIED"
assert cases["create"][1]["mesh_sha256"] == cases["color"][1]["mesh_sha256"]
def links(action):
    return {row["id"]: row for row in json.loads((cases[action][0]/"report.json").read_text())["links"]}
before, after = links("create"), links("color")
assert before.keys() == after.keys()
assert [k for k in before if before[k]["color_sha256"] != after[k]["color_sha256"]] == ["dress"]
# Part hashes cover rest geometry. Verify the articulated vertices in world space.
posed = links("pose")
assert all(posed[k]["geometry_sha256"] == after[k]["geometry_sha256"] for k in after)
def vertices(action):
    return [line for line in (cases[action][0]/"mesh.obj").read_text().splitlines() if line.startswith("v ")]
v1, v2 = vertices("color"), vertices("pose")
moved = set()
for k, row in after.items():
    i = row["first_vertex"]
    j = i + row["vertices"]
    if v1[i:j] != v2[i:j]:
        moved.add(k)
assert moved == {"head", "glasses", "hat"}, moved
edges = Counter()
points = faces = 0
for line in (cases["object"][0]/"mesh.obj").read_text().splitlines():
    if line.startswith("v "):
        points += 1
    if line.startswith("f "):
        a,b,c = line.split()[1:]
        edges.update(tuple(sorted(edge)) for edge in [(a,b), (b,c), (c,a)])
        faces += 1
assert set(edges.values()) == {2} and points - len(edges) + faces == 0
print(f"Studio PASS · {points} vertices, {len(edges)} edges, {faces} faces · Euler 0")
PY
