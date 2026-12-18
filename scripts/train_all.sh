#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
unset PYTHONPATH
export USE_TF=0 HF_HUB_OFFLINE=1 TOKENIZERS_PARALLELISM=false CUBLAS_WORKSPACE_CONFIG=:4096:8
mkdir -p workspace
run=$(mktemp -d workspace/production-XXXXXXXX)
echo "$run"
exec > >(tee "$run/run.log") 2>&1
.venv/bin/python -u -m genesis_lite.production --out "$run/train" "$@"
.venv/bin/python scripts/export_native.py --production "$run/train/production.pt" --out "$run/deploy"
