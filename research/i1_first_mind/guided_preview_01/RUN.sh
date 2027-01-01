#!/bin/bash
set -euo pipefail
src=$(cd -- "$(dirname -- "$0")" && pwd)
out=$(realpath -- "$2")
cd "$src"
export LC_ALL=C.UTF-8 PYTHONDONTWRITEBYTECODE=1
umask 077
ulimit -v 524288
ulimit -f 49152
cap(){ local bytes; bytes=$(find "$out" -type f -printf '%s\n'|awk '{s+=$1} END{print s+0}'); test "$bytes" -le 50331648; }
run(){ local name=$1 cpu=$2 wall=$3; shift 3; (ulimit -t "$cpu"; /usr/bin/time -f 'user=%U sys=%S wall=%e rss_kib=%M exit=%x' -o "$out/$name.time" timeout -k 1s "$wall"s taskset -c 0 "$@") > "$out/$name.stdout" 2> "$out/$name.stderr"; cap; }
case "$1" in
prefix)
 [[ -d "$out" && -z "$(ls -A -- "$out")" ]]
 sha256sum -c SOURCE.sha256 > "$out/source-check.txt"
 sha256sum -c SEEDS.sha256 > "$out/seed-check.txt"
 run compile 45 49 bash "$src/BUILD.sh" "$out/genesis_guided"
 sha256sum "$out/genesis_guided" > "$out/binary.sha256"
 run prefix 70 85 python3 -B "$src/ACCEPT.py" prefix "$out/genesis_guided" "$out" "$src/MAPS.tsv"
 date +%s > "$out/prefix-ended.epoch"
 ;;
suffix)
 [[ -s "$out/prefix-ended.epoch" && ! -e "$out/suffix-started.epoch" && ! -e "$out/suffix.time" && ! -e "$out/score.time" ]]
 sha256sum -c SOURCE.sha256 > "$out/source-recheck.txt"
 sha256sum -c SEEDS.sha256 > "$out/seed-recheck.txt"
 sha256sum -c "$out/binary.sha256" > "$out/binary-recheck.txt"
 [[ -f "$out/operator.reply.tsv" && -s "$out/operator.sha256" ]]
 sha256sum -c "$out/operator.sha256" > "$out/operator-check.txt"
 now=$(date +%s); (( now - $(cat "$out/prefix-ended.epoch") <= 300 ))
 (set -o noclobber; echo "$now" > "$out/suffix-started.epoch")
 run suffix 75 85 python3 -B "$src/ACCEPT.py" suffix "$out/genesis_guided" "$out" "$src/MAPS.tsv"
 run score 15 19 python3 -B "$src/SCORE.py" "$out" "$src/MAPS.tsv"
 ;;
*) exit 64;;
esac
