#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p build/world workspace/wf
out=$(mktemp -d workspace/wf/section-XXXXXXXX)
echo "$out"
g++ -std=c++17 -pthread -O3 -Wall -Wextra -Wno-deprecated-copy -fPIC -Inative/world -Inative/runtime tests/world_section.cpp $(pkg-config --cflags --libs Qt5Core sqlite3 jsoncpp) -o build/world/section
timeout 300 build/world/section > "$out/trials.jsonl"
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 timeout 300 .venv/bin/python scripts/check_world_section.py "$out/trials.jsonl" | tee "$out/reference.log"
