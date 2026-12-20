#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
unset PYTHONPATH
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=2 MKL_NUM_THREADS=2
mkdir -p workspace/phase1
out=$(mktemp -d workspace/phase1/run-XXXXXXXX)
echo "$out"
g++ -std=c++17 -O2 -Wall -Wextra -Wno-deprecated-copy -fPIC -Inative/world -Inative/runtime tests/world_evidence.cpp $(pkg-config --cflags --libs Qt5Core sqlite3 jsoncpp) -o "$out/fixture"
"$out/fixture" > "$out/events.jsonl"
timeout 180 .venv/bin/python -m genesis_lite.capacity --cpu-probe > "$out/capacity.jsonl"
.venv/bin/python -m scripts.study_phase1 "$out"
