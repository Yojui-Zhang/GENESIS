#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1
sha256sum --quiet -c configs/studio_sections.sha256
mkdir -p workspace/phase3 workspace/studio
out=$(mktemp -d workspace/phase3/live-XXXXXXXX)
echo "$out"
g++ -std=c++17 -O2 -Wall -Wextra -Wno-deprecated-copy -fPIC -Inative/world -Inative/runtime tests/world_live.cpp $(pkg-config --cflags --libs Qt5Core sqlite3 jsoncpp) -o "$out/check"
timeout 300 python3 -B scripts/check_world_live.py "$out"
