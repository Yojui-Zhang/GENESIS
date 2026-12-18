#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
unset PYTHONPATH
export OMP_NUM_THREADS=2 MKL_NUM_THREADS=2
run=${1:?production run directory}
out=$(mktemp -d workspace/bench-native-XXXXXXXX)
echo "$out"
echo '{"memory":{"device":"cpu"}}' > "$out/cpu.json"
prompt='round ring with a central hole'
for i in 1 2 3; do
  /usr/bin/time -a -o "$out/measurements.txt" -f 'python %e %M' .venv/bin/python -m genesis_lite geometry --config "$out/cpu.json" generate --checkpoint "$run/train/base.pt" --expected "$run/train/expected.pt" --seed 42 --geometry-steps 32 --refinement-iterations 4 --prompt "$prompt" --out "$out/py$i"
  /usr/bin/time -a -o "$out/measurements.txt" -f 'cpp %e %M' build/runtime/bin/genesis-run "$run/deploy" "$prompt" "$out/cpp$i" --size 192 --views 4
done
cat "$out/measurements.txt"
