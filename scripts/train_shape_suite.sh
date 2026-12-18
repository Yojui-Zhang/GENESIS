#!/usr/bin/env bash
# Match 64³, optimizer budget, seeds and validation across the two 241-asset cohorts.
set -euo pipefail
cd "$(dirname "$0")/.."
unset PYTHONPATH
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 USE_TF=0 HF_HUB_OFFLINE=1 CUBLAS_WORKSPACE_CONFIG=:4096:8
base=${1:-workspace/p2}
out=${2:-$base/metric}
seed=${3:-17}
mkdir -p "$out"
for group in clean matched; do
  common=(.venv/bin/python -u scripts/train_forms.py "$base/form_data")
  data=(--fine "$base/fields64" --seed "$seed" --subset "$group" --audit "$base/reference/results.json")
  codec="$out/${group}codec$seed"
  flow="$out/$group$seed"
  "${common[@]}" "$codec" "${data[@]}" --batch 16 --epochs 280 >"$codec.log" 2>&1
  "${common[@]}" "$flow" "${data[@]}" --codec "$codec/best.pt" --batch 64 --epochs 1800 >"$flow.log" 2>&1
done
