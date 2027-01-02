#!/bin/bash
# One bounded CPU-only native materialization, build, and actual passive record.
set -euo pipefail
src=$(cd -- "$(dirname -- "$0")" && pwd)
out=$(realpath -- "$1")
input=$(realpath -- "$2")
[[ -d "$out" && -z "$(ls -A -- "$out")" && -f "$input" ]]
cd "$src"
[[ "$input" == "$(realpath -- "$src/MAPS.tsv")" ]]
sha256sum -c SEEDS.sha256 > "$out/seed-check.txt"
sha256sum -c SOURCE.sha256 > "$out/source-check.txt"
export LC_ALL=C PYTHONDONTWRITEBYTECODE=1
umask 077
ulimit -v 524288
ulimit -f 32768
mkdir "$out/native"
/usr/bin/time -f 'outer_user=%U outer_sys=%S wall=%e rss_kib=%M exit=%x' -o "$out/outer.time" timeout -k 1s 118s taskset -c 0 bash -c '
set -euo pipefail
src=$1;out=$2;input=$3
cap(){ local n; n=$(find "$out" -type f -printf "%s\n"|awk "{s+=\$1} END{print s+0}"); test "$n" -le 15728640; }
run(){ local name=$1 cpu=$2 wall=$3; shift 3; (ulimit -t "$cpu"; /usr/bin/time -f "user=%U sys=%S wall=%e rss_kib=%M exit=%x" -o "$out/$name.time" timeout -k 1s "$wall"s "$@") > "$out/$name.stdout" 2> "$out/$name.stderr"; cap; }
run source_prepare 8 10 python3 -B "$src/../../growth_23/prepare_integrated.py" "$out/native-src"
(cd "$out/native-src"; find . -type f -print0|LC_ALL=C sort -z|xargs -0 sha256sum) > "$out/GENERATED_SOURCE.sha256"
base="$out/native-src/native20"
run compile 45 50 g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -pthread -I "$out/native-src" \
 "$base/growth_09/world.cpp" "$base/growth_09/terrain.cpp" "$base/growth_09/learner.cpp" \
 "$base/growth_10/adapter.cpp" "$base/growth_10/meaning.cpp" "$base/growth_13/carry.cpp" \
 "$base/growth_17/learner.cpp" "$base/growth_18/skill.cpp" "$base/growth_19/places.cpp" \
 "$src/../../growth_20/body.cpp" "$src/../../guided_life_preview_01/session.cpp" "$src/runner.cpp" -o "$out/a2_runner"
(cd "$out";sha256sum a2_runner > binary.sha256)
run native 55 65 "$out/a2_runner" "$input" "$out/native"
run score 10 11 python3 -B "$src/SCORE.py" "$out/native"
' _ "$src" "$out" "$input"
