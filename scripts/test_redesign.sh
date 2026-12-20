#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p workspace/phase2
out=$(mktemp -d workspace/phase2/redesign-XXXXXXXX)
echo "$out"
g++ -std=c++17 -O2 -Wall -Wextra -Wno-deprecated-copy -fPIC -Inative/world -Inative/runtime tests/world_redesign.cpp $(pkg-config --cflags --libs Qt5Core sqlite3 jsoncpp) -o "$out/redesign"
timeout 180 "$out/redesign" > "$out/trials.json"
.venv/bin/python -m scripts.study_redesign "$out"
