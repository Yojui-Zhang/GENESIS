#!/bin/bash
# One actual live GNLE05 batch. Public projections published atomically; the
# root blind-teacher handoff writes only the one authorized HINTS.txt. No retry.
set -euo pipefail
src=$(cd -- "$(dirname -- "$0")" && pwd)
out=$1
[ -d "$out" ] && [ -z "$(ls -A -- "$out")" ]
cd "$src"
sha256sum -c SOURCE.sha256 > "$out/source-check.txt"
sha256sum -c SEEDS.sha256 > "$out/seed-check.txt"
export LC_ALL=C
ulimit -v 524288
ulimit -t 270
ulimit -f 250000
/usr/bin/time -f 'outer_user=%U outer_sys=%S wall_including_teacher=%e rss_kib=%M exit=%x' -o "$out/outer.time" timeout -k 2s 1010s taskset -c 0 bash -c '
set -euo pipefail
src=$1; out=$2
/usr/bin/time -f "user=%U sys=%S wall=%e rss_kib=%M exit=%x" -o "$out/compile.time" timeout -k 1s 25s g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -pthread "$src/../growth_03/world.cpp" "$src/../growth_05/terrain.cpp" "$src/../growth_05/learner.cpp" "$src/../growth_06/revision_world.cpp" "$src/../growth_06/belief.cpp" "$src/teacher_port.cpp" "$src/inquiry.cpp" "$src/runner.cpp" -o "$out/gnle05" > "$out/compile.stdout" 2> "$out/compile.stderr"
sha256sum "$out/gnle05" > "$out/binary.sha256"
/usr/bin/time -f "user=%U sys=%S wall_including_teacher=%e rss_kib=%M exit=%x" -o "$out/activity.time" "$out/gnle05" "$src/NEW_SEEDS.txt" "$src/EVENTS.txt" "$src/../growth_03/SEEDS.txt" "$src/../growth_04/NEW_SEEDS.txt" "$src/../growth_05/NEW_SEEDS.txt" "$src/../growth_06/NEW_SEEDS.txt" "$out/PUBLIC_PROJECTIONS.jsonl" "$out/HINTS.txt" > "$out/raw.jsonl" 2> "$out/activity.stderr"
' _ "$src" "$out"
