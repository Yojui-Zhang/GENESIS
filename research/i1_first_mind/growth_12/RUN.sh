#!/bin/bash
# Single frozen build, one actual producer and exactly 16 fresh resume tasks.
# No retries, no replacement maps, no new teachers.
set -euo pipefail
src=$(cd -- "$(dirname -- "$0")" && pwd)
out=$(realpath -- "$1")
lineage=$(realpath -- "$2")
[[ -d "$out" && -z "$(ls -A -- "$out")" && -d "$lineage" ]]
cd "$src"
sha256sum -c SOURCE.sha256 > "$out/source-check.txt"
sha256sum -c SEEDS.sha256 > "$out/seed-check.txt"
(cd "$lineage" && sha256sum -c LINEAGE.sha256) > "$out/lineage-check.txt"
export LC_ALL=C
umask 077
ulimit -v 524288
ulimit -f 45056
mkdir "$out/native"
/usr/bin/time -f 'outer_user=%U outer_sys=%S wall=%e rss_kib=%M exit=%x' -o "$out/outer.time" timeout -k 2s 298s taskset -c 0 bash -c '
set -euo pipefail
src=$1; out=$2; lineage=$3
cap() { local bytes; bytes=$(find "$out" -type f -printf "%s\n" | awk "{s+=\$1} END {print s+0}"); test "$bytes" -le 50331648; }
cap
(ulimit -t 30; /usr/bin/time -f "user=%U sys=%S wall=%e rss_kib=%M exit=%x" -o "$out/compile.time" timeout -k 1s 28s g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -pthread "$src/../growth_09/world.cpp" "$src/../growth_09/terrain.cpp" "$src/../growth_09/learner.cpp" "$src/../growth_10/adapter.cpp" "$src/../growth_10/meaning.cpp" "$src/lineage.cpp" "$src/grounded.cpp" "$src/runner.cpp" -o "$out/gnle10") > "$out/compile.stdout" 2> "$out/compile.stderr"
sha256sum "$out/gnle10" > "$out/binary.sha256"
cap
(ulimit -t 50; /usr/bin/time -f "user=%U sys=%S wall=%e rss_kib=%M exit=%x" -o "$out/prepare.time" "$out/gnle10" prepare "$src/MAPS.tsv" "$src/../growth_11/SYMBOLS.tsv" "$lineage" "$out/native") > "$out/prepare.stdout" 2> "$out/prepare.stderr"
cap
for i in $(seq 0 15); do
  tag=$(printf "%02d" "$i")
  (ulimit -t 4; /usr/bin/time -f "user=%U sys=%S wall=%e rss_kib=%M exit=%x" -o "$out/resume-$tag.time" "$out/gnle10" resume "$out/native" "$i") > "$out/resume-$tag.stdout" 2> "$out/resume-$tag.stderr"
  cap
done
(ulimit -t 10; /usr/bin/time -f "user=%U sys=%S wall=%e rss_kib=%M exit=%x" -o "$out/score.time" python3 "$src/SCORE.py" "$out/native") > "$out/score.json" 2> "$out/score.stderr"
cap
' _ "$src" "$out" "$lineage"
