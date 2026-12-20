#!/usr/bin/env bash
set -euo pipefail
unset PYTHONPATH
export OMP_NUM_THREADS=4 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=4
d=$1
mkdir "$d"
py=.venv/bin/python
"$py" -E -c 'from scripts.r1b.data import pinned; pinned()'
for seed in 17 29 43; do
  /usr/bin/time -v -o "$d/$seed.time" timeout 300 "$py" -E scripts/train_forms.py workspace/p2/form_data "$d/$seed" \
    --codec workspace/p4/patches17/best.pt --fine workspace/p2/fields64 --subset clean --device cpu \
    --structure-flow --seed "$seed" --epochs 320 --batch 16 --stop-after 5 > "$d/$seed.log"
  tail -1 "$d/$seed.log"
done
"$py" -E scripts/pack_forms.py "$d/production.pt" --production workspace/production-wtjButX4/train/production.pt \
  --codec workspace/p4/patches17/best.pt --flow "$d/17/best.pt" --cell workspace/p2/study/wide17/best.pt \
  --feedback workspace/p2/study/feedback17/best.pt
"$py" -E scripts/export_native.py --production "$d/production.pt" --out "$d/deploy" > "$d/export.log" 2>&1
timeout 90 "$py" -E scripts/verify_patch_flow.py "$d/production.pt" "$d/deploy" 2>&1 | tee "$d/verify.log"
