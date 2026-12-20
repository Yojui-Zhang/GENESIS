#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
unset PYTHONPATH
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=2 MKL_NUM_THREADS=2
mkdir -p workspace/phase1
out=$(mktemp -d workspace/phase1/noise-XXXXXXXX)
echo "$out"
flags=$(pkg-config --cflags --libs Qt5Core sqlite3 jsoncpp)
for name in tracks evidence; do
    g++ -std=c++17 -O2 -Wall -Wextra -Wno-deprecated-copy -fPIC -Inative/world -Inative/runtime "tests/world_$name.cpp" $flags -o "$out/$name"
done
"$out/evidence" > "$out/events.jsonl"
.venv/bin/python -m scripts.study_noise --initial | "$out/tracks" > "$out/tracks.txt"
timeout 480 .venv/bin/python -m scripts.study_noise "$out"
