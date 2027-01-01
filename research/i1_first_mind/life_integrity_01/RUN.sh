#!/bin/bash
set -euo pipefail
src=$(cd -- "$(dirname -- "$0")" && pwd)
input=$(realpath -- "$1")
out=$(realpath -- "$2")
[[ -d "$out" && -z "$(ls -A -- "$out")" ]]
cd "$src"
sha256sum -c SOURCE.sha256 > "$out/source-check.txt"
(cd "$input"; sha256sum -c "$src/INPUT.sha256") > "$out/input-check.txt"
export LC_ALL=C PYTHONDONTWRITEBYTECODE=1
umask 077
ulimit -v 524288
ulimit -f 24576
mkdir "$out/native"
/usr/bin/time -f 'outer_user=%U outer_sys=%S wall=%e rss_kib=%M exit=%x' -o "$out/outer.time" timeout -k 1s 178s taskset -c 0 bash -c '
set -euo pipefail
src=$1; input=$2; out=$3
cap(){ local n; n=$(find "$out" -type f -printf "%s\n"|awk "{s+=\$1} END{print s+0}"); test "$n" -le 25165824; }
run(){ local name=$1 cpu=$2 wall=$3; shift 3; (ulimit -t "$cpu"; /usr/bin/time -f "user=%U sys=%S wall=%e rss_kib=%M exit=%x" -o "$out/$name.time" timeout -k 1s "$wall"s "$@") > "$out/$name.stdout" 2> "$out/$name.stderr"; cap; }
run source_prepare 10 12 python3 -B "$src/../growth_23/prepare_integrated.py" "$out/native-src"
(cd "$out/native-src"; find . -type f -print0|LC_ALL=C sort -z|xargs -0 sha256sum) > "$out/GENERATED_SOURCE.sha256"
base="$out/native-src/native20"
run compile 85 85 g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -pthread -I "$out/native-src" \
 "$base/growth_09/world.cpp" "$base/growth_09/terrain.cpp" "$base/growth_09/learner.cpp" \
 "$base/growth_10/adapter.cpp" "$base/growth_10/meaning.cpp" "$base/growth_13/carry.cpp" \
 "$base/growth_17/learner.cpp" "$base/growth_18/skill.cpp" "$base/growth_19/places.cpp" \
 "$src/../growth_20/body.cpp" "$src/runner.cpp" -o "$out/life_integrity"
(cd "$out"; sha256sum life_integrity > binary.sha256)
run baseline 20 24 "$out/life_integrity" baseline "$input" "$out/native"
run p1 30 35 "$out/life_integrity" p1 "$out/native"
run p2 20 30 "$out/life_integrity" p2 "$out/native"
run score 10 12 python3 -B "$src/SCORE.py" "$out/native"
' _ "$src" "$input" "$out"
(cd "$input"; sha256sum -c "$src/INPUT.sha256") > "$out/input-check-after.txt"
