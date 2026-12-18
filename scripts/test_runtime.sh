#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
unset PYTHONPATH
run=${1:?production run directory}
exe=build/runtime/bin/genesis-run
dir=$(mktemp -d workspace/runtime-check-XXXXXXXX)
echo "$dir"
.venv/bin/python scripts/verify_native.py "$run"
"$exe" "$run/deploy" "round ring with a central hole" "$dir/initial" --heun --iterations 0 --views 1
.venv/bin/python -c 'import numpy as np; np.ones(24**3,dtype=np.uint8).tofile("'"$dir"'/all.u8")'
"$exe" "$run/deploy" "round ring with a central hole" "$dir/locked" --heun --iterations 8 --lock "$dir/all.u8" --views 1
cmp "$dir/initial/field.f32" "$dir/locked/field.f32"
"$exe" "$run/deploy" "four legged creature with head and tail" "$dir/story" --story configs/native_shots.json --size 128
.venv/bin/python - "$dir/story" <<'PY'
from pathlib import Path
import json,sys
p=Path(sys.argv[1])
r=json.loads((p/'report.json').read_text())
assert len(list(p.glob('frame_*.png')))==len(r['poses'])==60
assert r['poses'][35][:3]==r['poses'][36][:3]
assert r['poses'][35][3:]!=r['poses'][36][3:]
PY
cp -r "$run/deploy" "$dir/corrupt"
printf X >> "$dir/corrupt/decode.onnx"
if "$exe" "$dir/corrupt" "ring" "$dir/invalid"; then exit 1; fi
test ! -e "$dir/invalid"
echo 'runtime checks passed'
