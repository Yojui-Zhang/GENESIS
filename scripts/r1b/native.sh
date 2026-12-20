#!/usr/bin/env bash
set -euo pipefail
unset PYTHONPATH
export OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1
root=$1
out=$2
mkdir "$out"
py=.venv/bin/python
for arm in base swiglu plain modulated; do
  test -f "$root/${arm}17/best.pt"
  folder="$out/$arm"
  mkdir "$folder"
  "$py" -E scripts/pack_forms.py "$folder/production.pt" --production workspace/production-wtjButX4/train/production.pt \
    --codec workspace/p4/patches17/best.pt --flow "$root/${arm}17/best.pt" --cell workspace/p2/study/wide17/best.pt \
    --feedback workspace/p2/study/feedback17/best.pt
  "$py" -E scripts/export_native.py --production "$folder/production.pt" --out "$folder/deploy" > "$folder/export.log" 2>&1
  timeout 90 "$py" -E scripts/verify_patch_flow.py "$folder/production.pt" "$folder/deploy" > "$folder/verify.log" 2>&1 || { tail -10 "$folder/verify.log"; exit 1; }
  tail -4 "$folder/verify.log"
done
