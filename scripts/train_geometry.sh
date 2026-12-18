#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
unset PYTHONPATH
mkdir -p workspace
run=$(mktemp -d workspace/geometry-XXXXXXXX)
echo "$run"
exec > >(tee "$run/train.log") 2>&1
geometry() {
  .venv/bin/python -u -m genesis_lite geometry --deterministic --config "${CONFIG:-configs/train_cuda.json}" "$@"
}
data=${DATA:-$run/data}
if [[ -z "${DATA:-}" ]]; then
  geometry demo-data --data "$data" --count 100 --resolution 24 --seed 300
fi
geometry train --data "$data" --out "$run/base.pt" --codec-epochs "${CODEC:-35}" --flow-epochs "${FLOW:-60}"
geometry train-expected --checkpoint "$run/base.pt" --data "$data" --out "$run/expected.pt" --epochs "${EPOCHS:-20}"
geometry benchmark-ranked --data "$data" --checkpoint "$run/base.pt" --expected "$run/expected.pt" --iterations 1 2 4 8 --seeds 42 43 --audit --out "$run/evaluation.json"
.venv/bin/python scripts/geometry_report.py "$run/evaluation.json" | tee "$run/summary.json"
geometry generate --checkpoint "$run/base.pt" --expected "$run/expected.pt" --prompt "round ring with a central hole" --refinement-iterations 4 --out "$run/ring"
geometry preview --field "$run/ring/field.npy" --out "$run/clay"
