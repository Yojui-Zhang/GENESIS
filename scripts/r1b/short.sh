#!/usr/bin/env bash
set -euo pipefail
unset PYTHONPATH
export OMP_NUM_THREADS=4 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=4
root=$1
mkdir "$root"
py=.venv/bin/python
"$py" -E -m scripts.r1b.data "$root/split.json"
echo "404dca5f527bb47a977fb903bc51ad91b8386c15294987126c7d8ccbf9266db1  $root/split.json" | sha256sum -c -
train() {
  local name=$1 seed=$2 end=$3
  shift 3
  /usr/bin/time -v -o "$root/$name-$end.time" timeout 300 "$py" -E scripts/train_forms.py workspace/p2/form_data "$root/$name" \
    --codec workspace/p4/patches17/best.pt --fine workspace/p2/fields64 --subset clean --device cpu \
    --region-attention --seed "$seed" --epochs 320 --batch 16 --stop-after "$end" "$@" > "$root/$name-$end.log"
  tail -1 "$root/$name-$end.log"
}
train resume17 17 2 --region-swiglu
train resume17 17 5 --region-swiglu --resume
for seed in 17 29 43; do
  train base"$seed" "$seed" 5
  train swiglu"$seed" "$seed" 5 --region-swiglu
  train plain"$seed" "$seed" 5 --region-variant plain
  train modulated"$seed" "$seed" 5 --region-variant modulated
done
