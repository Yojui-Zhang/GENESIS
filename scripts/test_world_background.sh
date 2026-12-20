#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p build/world workspace/wf
out=$(mktemp -d workspace/wf/background-XXXXXXXX)
echo "$out"
g++ -std=c++17 -O3 -Wall -Wextra -Wno-deprecated-copy -fPIC -Inative/world -Inative/runtime tests/world_background.cpp $(pkg-config --cflags --libs Qt5Core sqlite3 jsoncpp) -o build/world/background
timeout 60 build/world/background > "$out/boxes.jsonl" 2> "$out/isolation.log" || { cat "$out/isolation.log"; exit 1; }
cat "$out/isolation.log"
OPENBLAS_NUM_THREADS=1 timeout 60 .venv/bin/python scripts/check_world_background.py "$out/boxes.jsonl" | tee "$out/condition.log"
timeout 600 build/world/background --fixtures | tee "$out/fixtures.jsonl"
