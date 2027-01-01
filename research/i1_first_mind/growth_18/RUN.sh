#!/bin/bash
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
ulimit -f 65536
mkdir "$out/native"
/usr/bin/time -f 'outer_user=%U outer_sys=%S wall=%e rss_kib=%M exit=%x' -o "$out/outer.time" timeout -k 2s 358s taskset -c 0 bash -c '
set -euo pipefail
src=$1; out=$2
cap(){ local bytes; bytes=$(find "$out" -type f -printf "%s\n"|awk "{s+=\$1} END{print s+0}"); test "$bytes" -le 67108864; }
(ulimit -t 45; /usr/bin/time -f "user=%U sys=%S wall=%e rss_kib=%M exit=%x" -o "$out/compile.time" timeout -k 1s 44s g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -pthread "$src/../growth_09/world.cpp" "$src/../growth_09/terrain.cpp" "$src/../growth_09/learner.cpp" "$src/../growth_10/adapter.cpp" "$src/../growth_10/meaning.cpp" "$src/../growth_13/carry.cpp" "$src/../growth_13/life.cpp" "$src/../growth_14/activity.cpp" "$src/../growth_14/memory.cpp" "$src/../growth_17/activity.cpp" "$src/../growth_17/learner.cpp" "$src/activity.cpp" "$src/skill.cpp" "$src/runner.cpp" -o "$out/gnle16") > "$out/compile.stdout" 2> "$out/compile.stderr"
sha256sum "$out/gnle16" > "$out/binary.sha256"
cap
(ulimit -t 65; /usr/bin/time -f "user=%U sys=%S wall=%e rss_kib=%M exit=%x" -o "$out/p1.time" timeout -k 1s 110s "$out/gnle16" p1 "$src/MAPS.tsv" "$out/native") > "$out/p1.stdout" 2> "$out/p1.stderr"
cap
(ulimit -t 95; /usr/bin/time -f "user=%U sys=%S wall=%e rss_kib=%M exit=%x" -o "$out/p2.time" timeout -k 1s 145s "$out/gnle16" p2 "$out/native") > "$out/p2.stdout" 2> "$out/p2.stderr"
cap
(ulimit -t 15; /usr/bin/time -f "user=%U sys=%S wall=%e rss_kib=%M exit=%x" -o "$out/score.time" timeout -k 1s 19s python3 "$src/SCORE.py" "$out/native") > "$out/score.json" 2> "$out/score.stderr"
cap
' _ "$src" "$out"
