#!/bin/bash
# One frozen compile and one bounded native invocation, no retry.
set -euo pipefail
src=$(cd -- "$(dirname -- "$0")" && pwd)
out=$(realpath -- "$1")
[[ -d "$out" && -z "$(ls -A -- "$out")" ]]
cd "$src"
sha256sum -c SOURCE.sha256 > "$out/source-check.txt"
sha256sum -c SEEDS.sha256 > "$out/seed-check.txt"
export LC_ALL=C
umask 077
ulimit -v 524288
ulimit -t 240
ulimit -f 94208
/usr/bin/time -f 'outer_user=%U outer_sys=%S wall_including_teacher=%e rss_kib=%M exit=%x' -o "$out/outer.time" timeout -k 2s 658s taskset -c 0 bash -c '
set -euo pipefail
src=$1; out=$2
/usr/bin/time -f "user=%U sys=%S wall=%e rss_kib=%M exit=%x" -o "$out/compile.time" timeout -k 1s 28s g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -pthread "$src/../growth_09/world.cpp" "$src/../growth_09/terrain.cpp" "$src/../growth_09/learner.cpp" "$src/../growth_10/adapter.cpp" "$src/../growth_10/meaning.cpp" "$src/clarification.cpp" "$src/teacher.cpp" "$src/runner.cpp" -o "$out/gnle09" > "$out/compile.stdout" 2> "$out/compile.stderr"
sha256sum "$out/gnle09" > "$out/binary.sha256"
# Reserve worst-case 28s build budget, leaving a hard 210s native CPU ceiling.
ulimit -t 210
/usr/bin/time -f "user=%U sys=%S wall_including_teacher=%e rss_kib=%M exit=%x" -o "$out/activity.time" "$out/gnle09" "$src/MAPS.tsv" "$src/SYMBOLS.tsv" "$out/phase1_public.jsonl" "$out/phase1_reply.tsv" "$out/phase2_public.jsonl" "$out/phase2_reply.tsv" > "$out/raw.jsonl" 2> "$out/activity.stderr"
' _ "$src" "$out"
