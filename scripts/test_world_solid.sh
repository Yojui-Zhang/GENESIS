#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p build/world workspace/wf
out=$(mktemp -d workspace/wf/solid-XXXXXXXX)
echo "$out"
g++ -std=c++17 -O3 -Wall -Wextra -Wno-deprecated-copy -fPIC -Inative/world -Inative/runtime tests/world_solid.cpp $(pkg-config --cflags --libs Qt5Core sqlite3 jsoncpp) -o build/world/solid
timeout 600 build/world/solid "$out" > "$out/native.jsonl" || { cat "$out/native.jsonl"; exit 1; }
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 timeout 180 .venv/bin/python scripts/check_world_solid.py "$out" | tee "$out/check.log"
