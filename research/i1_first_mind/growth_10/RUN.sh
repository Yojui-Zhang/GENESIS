#!/bin/bash
# One frozen build and one native run. Actual bounded independent teacher wait
# occurs within the same live native process, never a rerun of prefixes.
set -euo pipefail
src=$(cd -- "$(dirname -- "$0")" && pwd)
out=$1
[ -d "$out" ] && [ -z "$(ls -A -- "$out")" ]
cd "$src"
sha256sum -c SOURCE.sha256 > "$out/source-check.txt"
sha256sum -c SEEDS.sha256 > "$out/seed-check.txt"
export LC_ALL=C
umask 077
ulimit -v 524288
ulimit -t 210
ulimit -f 92000
/usr/bin/time -f 'outer_user=%U outer_sys=%S wall_including_teacher=%e rss_kib=%M exit=%x' -o "$out/outer.time" timeout -k 2s 958s taskset -c 0 bash -c '
set -euo pipefail
src=$1; out=$2
/usr/bin/time -f "user=%U sys=%S wall=%e rss_kib=%M exit=%x" -o "$out/compile.time" timeout -k 1s 28s g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -pthread "$src/../growth_09/world.cpp" "$src/../growth_09/terrain.cpp" "$src/../growth_09/learner.cpp" "$src/adapter.cpp" "$src/meaning.cpp" "$src/runner.cpp" -o "$out/gnle08" > "$out/compile.stdout" 2> "$out/compile.stderr"
sha256sum "$out/gnle08" > "$out/binary.sha256"
/usr/bin/time -f "user=%U sys=%S wall_including_teacher=%e rss_kib=%M exit=%x" -o "$out/activity.time" "$out/gnle08" "$src/MAPS.tsv" "$src/SYMBOLS.tsv" "$out/PUBLIC.jsonl" "$out/REPLIES.tsv" > "$out/raw.jsonl" 2> "$out/activity.stderr"
' _ "$src" "$out"
