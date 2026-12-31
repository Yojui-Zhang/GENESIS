#!/bin/bash
# One bounded multi-process campaign. No rerun; prepare uses actual maps,
# each numbered resume process opens exact durable save after prepare exits.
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
ulimit -t 290
ulimit -f 64000
/usr/bin/time -f 'outer_user=%U outer_sys=%S wall=%e rss_kib=%M exit=%x' -o "$out/outer.time" timeout -k 2s 295s taskset -c 0 bash -c '
set -euo pipefail
src=$1; out=$2
/usr/bin/time -f "user=%U sys=%S wall=%e rss_kib=%M exit=%x" -o "$out/compile.time" timeout -k 1s 45s g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic "$src/world.cpp" "$src/terrain.cpp" "$src/learner.cpp" "$src/individual.cpp" "$src/joint.cpp" "$src/runner.cpp" -o "$out/gnle07" > "$out/compile.stdout" 2> "$out/compile.stderr"
sha256sum "$out/gnle07" > "$out/binary.sha256"
mkdir -m 700 "$out/native"
checksize(){ local b a; b=$(du -sb "$out" | cut -f1); a=$(du -s -B1 "$out" | cut -f1); [ "$b" -le 65011712 ] && [ "$a" -le 65011712 ]; }
phase(){ local name=$1; shift; /usr/bin/time -f "user=%U sys=%S wall=%e rss_kib=%M exit=%x" -o "$out/$name.time" "$out/gnle07" "$@" > "$out/$name.jsonl" 2> "$out/$name.stderr"; checksize; }
phase prepare prepare "$src/SEEDS.tsv" "$out/native"
for i in $(seq 0 15); do
  printf -v name "resume-%02d" "$i"
  phase "$name" resume "$out/native" "$i"
done
phase summarize summarize "$out/native"
' _ "$src" "$out"
