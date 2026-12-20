#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p workspace/phase3
out=$(mktemp -d workspace/phase3/binding-XXXXXXXX)
echo "$out"
g++ -std=c++17 -O2 -Wall -Wextra -Wno-deprecated-copy -fPIC -Inative/world -Inative/runtime tests/world_binding.cpp $(pkg-config --cflags --libs Qt5Core sqlite3 jsoncpp) -o "$out/check"
timeout 180 "$out/check" > "$out/results.tmp"
mv "$out/results.tmp" "$out/results.json"
