#!/usr/bin/env bash
# Train the coarse 32³ conditional generator from a pinned teacher subset.
set -euo pipefail
cd "$(dirname "$0")/.."
unset PYTHONPATH
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 HF_HUB_OFFLINE=1 CUBLAS_WORKSPACE_CONFIG=:4096:8
data=${1:-workspace/p2/form_data}
out=${2:-workspace/p2/metric}
py=.venv/bin/python
test -f "$data/manifest.json"
mkdir "$out"
"$py" -u scripts/train_forms.py "$data" "$out/codec" --epochs 140 --seed 17 >"$out/codec.log" 2>&1
"$py" -u scripts/train_forms.py "$data" "$out/flow17" --codec "$out/codec/best.pt" --epochs 320 --seed 17 >"$out/flow17.log" 2>&1
