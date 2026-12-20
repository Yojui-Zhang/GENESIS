#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
unset PYTHONPATH
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=2 MKL_NUM_THREADS=2
mkdir -p workspace/phase2
out=$(mktemp -d workspace/phase2/loads-XXXXXXXX)
echo "$out"
g++ -std=c++17 -O2 -Wall -Wextra -Wno-deprecated-copy -fPIC -Inative/world -Inative/runtime tests/world_loads.cpp $(pkg-config --cflags --libs Qt5Core sqlite3 jsoncpp) -o "$out/loads"
timeout 180 "$out/loads" > "$out/traces.json"
.venv/bin/python -m scripts.study_loads "$out"
