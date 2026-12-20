#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p workspace/phase3
out=$(mktemp -d workspace/phase3/gauge-XXXXXXXX)
echo "$out"
g++ -std=c++17 -O2 -Wall -Wextra -Wno-deprecated-copy -fPIC -Inative/world -Inative/runtime tests/world_gauge.cpp native/runtime/contact.cpp $(pkg-config --cflags --libs Qt5Core sqlite3 jsoncpp) -o "$out/check"
timeout 300 "$out/check" > "$out/trials.tmp"
mv "$out/trials.tmp" "$out/trials.json"
.venv/bin/python -m scripts.check_gauge_resolution "$out"
