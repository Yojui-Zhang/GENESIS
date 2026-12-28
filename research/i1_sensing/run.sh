#!/usr/bin/env bash
set -euo pipefail
set -C
cd "$(dirname "$0")/../.."
unset PYTHONPATH
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
out=$(mktemp -d)
echo "$out" >&2
export TMPDIR="$out"
ulimit -f 16384
g++ -std=c++17 -O2 -Wall -Wextra -Wno-deprecated-copy -fPIC -Inative/world -Inative/runtime tests/world_tracks.cpp -o "$out/tracks"
g++ -std=c++17 -O2 -Wall -Wextra -fPIC -Inative/world tests/active_history.cpp -o "$out/history" $(pkg-config --cflags --libs Qt5Core sqlite3)
"${GENESIS_PYTHON:-.venv/bin/python}" -B -m research.i1_sensing.choice "$out" > "$out/result.csv"
wc -l "$out/result.csv"
