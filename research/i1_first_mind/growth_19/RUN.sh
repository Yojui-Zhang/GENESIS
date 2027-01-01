#!/bin/bash
set -euo pipefail
# One batch in two shell phases, separated only by independent teacher wait.
# Phase 'prefix' compiles once and launches P1. Phase 'suffix' launches P2 and P3.
src=$(cd -- "$(dirname -- "$0")" && pwd)
out=$(realpath -- "$2")
export LC_ALL=C
export PYTHONDONTWRITEBYTECODE=1
umask 077
ulimit -v 524288
ulimit -f 65536
cd "$src"
cap(){ local bytes; bytes=$(find "$out" -type f -printf '%s\n'|awk '{s+=$1} END{print s+0}'); test "$bytes" -le 67108864; }
run(){ local name=$1 cpu=$2 wall=$3; shift 3; (ulimit -t "$cpu"; /usr/bin/time -f 'user=%U sys=%S wall=%e rss_kib=%M exit=%x' -o "$out/$name.time" timeout -k 1s "$wall"s taskset -c 0 "$@") > "$out/$name.stdout" 2> "$out/$name.stderr"; cap; }
case "$1" in
prefix)
 [[ -d "$out" && -z "$(ls -A -- "$out")" ]]
 sha256sum -c SOURCE.sha256 > "$out/source-check.txt"
 sha256sum -c SEEDS.sha256 > "$out/seed-check.txt"
 mkdir "$out/native"
 # Link list frozen with source review; no build in source admission.
 run compile 45 49 g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -pthread \
   ../growth_09/world.cpp ../growth_09/terrain.cpp ../growth_09/learner.cpp \
   ../growth_10/adapter.cpp ../growth_10/meaning.cpp \
   ../growth_13/carry.cpp ../growth_13/life.cpp ../growth_14/activity.cpp ../growth_14/memory.cpp \
   ../growth_17/activity.cpp ../growth_17/learner.cpp ../growth_18/activity.cpp ../growth_18/skill.cpp \
   life.cpp places.cpp runner.cpp -o "$out/gnle17"
 sha256sum "$out/gnle17" > "$out/binary.sha256"
 run p1 60 99 "$out/gnle17" p1 "$src/MAPS.tsv" "$out/native"
 date +%s > "$out/prefix-ended.epoch"
 ;;
suffix)
 [[ -s "$out/prefix-ended.epoch" && ! -e "$out/suffix-started.epoch" && ! -e "$out/p2.time" && ! -e "$out/p3.time" && ! -e "$out/score.time" ]]
 sha256sum -c SOURCE.sha256 > "$out/source-recheck.txt"
 sha256sum -c SEEDS.sha256 > "$out/seed-recheck.txt"
 sha256sum -c "$out/binary.sha256" > "$out/binary-recheck.txt"
 [[ -f "$out/native/teacher.reply.tsv" && -s "$out/teacher.sha256" ]]
 sha256sum -c "$out/teacher.sha256" > "$out/teacher-check.txt"
 now=$(date +%s); (( now - $(cat "$out/prefix-ended.epoch") <= 300 ))
 (set -o noclobber; echo "$now" > "$out/suffix-started.epoch")
 run p2 35 49 "$out/gnle17" p2 "$out/native"
 run p3 75 119 "$out/gnle17" p3 "$out/native"
 run score 15 19 python3 "$src/SCORE.py" "$out/native"
 ;;
*) exit 64;;
esac
