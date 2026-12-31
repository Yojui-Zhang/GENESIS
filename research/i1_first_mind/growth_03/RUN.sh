#!/bin/bash
# Original frozen single-batch launcher; invoke only once after independent seeds are frozen.
set -euo pipefail
src=$(cd -- "$(dirname -- "$0")" && pwd)
out=$1
[ -d "$out" ] && [ -z "$(ls -A -- "$out")" ]
cd "$src"
sha256sum -c SOURCE.sha256 > "$out/source-check.txt"
sha256sum -c SEEDS.sha256 > "$out/seed-check.txt"
export LC_ALL=C
export PYTHONDONTWRITEBYTECODE=1
ulimit -v 524288
ulimit -t 175
ulimit -f 30000
# Entire job one logical core and <=175s wall, also bounds cumulative CPU <180s.
/usr/bin/time -f 'outer_user=%U outer_sys=%S wall=%e rss_kib=%M exit=%x' -o "$out/outer.time" timeout -k 2s 175s taskset -c 0 bash -c '
set -euo pipefail
src=$1; out=$2
/usr/bin/time -f "user=%U sys=%S wall=%e rss_kib=%M exit=%x" -o "$out/compile.time" g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic "$src/world.cpp" "$src/actor.cpp" "$src/runner.cpp" -o "$out/gnle01" > "$out/compile.stdout" 2> "$out/compile.stderr"
sha256sum "$out/gnle01" > "$out/binary.sha256"
/usr/bin/time -f "user=%U sys=%S wall=%e rss_kib=%M exit=%x" -o "$out/activity.time" "$out/gnle01" "$src/SEEDS.txt" > "$out/raw.jsonl" 2> "$out/activity.stderr"
' _ "$src" "$out"
