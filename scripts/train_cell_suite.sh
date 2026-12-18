#!/usr/bin/env bash
# Runs the third-stage controls sequentially on a single device.
set -euo pipefail
cd "$(dirname "$0")/.."
unset PYTHONPATH
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=2 HF_HUB_OFFLINE=1 CUBLAS_WORKSPACE_CONFIG=:4096:8
root=${1:-workspace/p2/data}
out=${2:-workspace/p2/study}
py=.venv/bin/python
test -f "$root/manifest.json"
mkdir -p "$out"
for seed in 17 31 47; do
    echo "Training cells $seed"
    "$py" -u scripts/train_layers.py "$root" "$out/cell$seed" --seed "$seed" --epochs 100 > "$out/cell$seed.log" 2>&1
    echo "Training control $seed"
    "$py" -u scripts/train_surface.py --root "$root" --layers --out "$out/base$seed" --seed "$seed" --epochs 100 > "$out/base$seed.log" 2>&1
    "$py" scripts/export_native.py --production workspace/production-wtjButX4/train/production.pt \
        --surface-detail "$out/base$seed/best.pt" --out "$out/control$seed" > "$out/export$seed.log" 2>&1
done
echo "Training without extrema"
"$py" -u scripts/train_layers.py "$root" "$out/no_extrema" --seed 17 --epochs 100 --extrema 0 > "$out/no_extrema.log" 2>&1
echo "Training compact variant"
"$py" -u scripts/train_layers.py "$root" "$out/compact" --seed 17 --epochs 100 --hidden 64 > "$out/compact.log" 2>&1
