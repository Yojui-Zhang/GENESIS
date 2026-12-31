#!/bin/bash
# Exactly one frozen build and p1/p2/p3 actual phases, with at most two live teacher barriers.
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
ulimit -f 61440
mkdir "$out/native"
/usr/bin/time -f 'outer_user=%U outer_sys=%S wall_including_teacher=%e rss_kib=%M exit=%x' -o "$out/outer.time" timeout -k 2s 958s taskset -c 0 bash -c '
set -euo pipefail
src=$1; out=$2
cap(){ local bytes; bytes=$(find "$out" -type f -printf "%s\n"|awk "{s+=\$1} END{print s+0}"); test "$bytes" -le 67108864; }
(ulimit -t 30; /usr/bin/time -f "user=%U sys=%S wall=%e rss_kib=%M exit=%x" -o "$out/compile.time" timeout -k 1s 28s g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -pthread "$src/../growth_09/world.cpp" "$src/../growth_09/terrain.cpp" "$src/../growth_09/learner.cpp" "$src/../growth_10/adapter.cpp" "$src/../growth_10/meaning.cpp" "$src/carry.cpp" "$src/life.cpp" "$src/runner.cpp" -o "$out/gnle11") > "$out/compile.stdout" 2> "$out/compile.stderr"
sha256sum "$out/gnle11" > "$out/binary.sha256"
cap
(ulimit -t 65; /usr/bin/time -f "user=%U sys=%S wall_including_teacher=%e rss_kib=%M exit=%x" -o "$out/p1.time" "$out/gnle11" p1 "$src/MAPS.tsv" "$out/native") > "$out/p1.stdout" 2> "$out/p1.stderr"
cap
(ulimit -t 90; /usr/bin/time -f "user=%U sys=%S wall_including_teacher=%e rss_kib=%M exit=%x" -o "$out/p2.time" "$out/gnle11" p2 "$src/MAPS.tsv" "$out/native") > "$out/p2.stdout" 2> "$out/p2.stderr"
cap
(ulimit -t 20; /usr/bin/time -f "user=%U sys=%S wall=%e rss_kib=%M exit=%x" -o "$out/p3.time" "$out/gnle11" p3 "$src/MAPS.tsv" "$out/native") > "$out/p3.stdout" 2> "$out/p3.stderr"
cap
(ulimit -t 10; /usr/bin/time -f "user=%U sys=%S wall=%e rss_kib=%M exit=%x" -o "$out/score.time" timeout -k 1s 14s python3 "$src/SCORE.py" "$out/native") > "$out/score.json" 2> "$out/score.stderr"
cap
' _ "$src" "$out"
