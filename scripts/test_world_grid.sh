#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p build/world workspace/wf
out=$(mktemp -d workspace/wf/grid-XXXXXXXX)
echo "$out"
g++ -std=c++17 -O3 -Wall -Wextra -Wno-deprecated-copy -fPIC -Inative/world -Inative/runtime tests/world_elastic3.cpp $(pkg-config --cflags --libs Qt5Core sqlite3 jsoncpp) -o build/world/elastic3-grid
timeout 600 build/world/elastic3-grid "$out" --fixed-grip 2>&1 | tee "$out/native.log"
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 timeout 600 .venv/bin/python scripts/check_world_grid.py "$out" | tee "$out/reference.log"
