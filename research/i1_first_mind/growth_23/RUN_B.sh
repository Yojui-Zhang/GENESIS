#!/bin/bash
set -euo pipefail
src=$(cd -- "$(dirname -- "$0")" && pwd)
out=$(realpath -- "$1")
[[ -d "$out/native" && -f "$out/p1.time" && -f "$out/NAMES.tsv" && -f "$out/teacher.sha256" && ! -e "$out/outer_b.time" ]]
cd "$src"
sha256sum -c SOURCE.sha256 >/dev/null
sha256sum -c SEEDS.sha256 >/dev/null
(cd "$out"; sha256sum -c binary.sha256; sha256sum -c teacher.sha256)
export LC_ALL=C PYTHONDONTWRITEBYTECODE=1
umask 077
ulimit -v 524288
ulimit -f 65536
/usr/bin/time -f 'outer_user=%U outer_sys=%S wall=%e rss_kib=%M exit=%x' -o "$out/outer_b.time" timeout -k 1s 145s taskset -c 0 bash -c '
set -euo pipefail
src=$1; out=$2
cap(){ local n; n=$(find "$out" -type f -printf "%s\n"|awk "{s+=\$1} END{print s+0}"); test "$n" -le 67108864; }
run(){ local name=$1 cpu=$2 wall=$3; shift 3; (ulimit -t "$cpu"; /usr/bin/time -f "user=%U sys=%S wall=%e rss_kib=%M exit=%x" -o "$out/$name.time" timeout -k 1s "$wall"s "$@") > "$out/$name.stdout" 2> "$out/$name.stderr"; cap; }
run p2 55 65 "$out/gnle21" p2 "$out/NAMES.tsv" "$out/native"
run p3 65 70 "$out/gnle21" p3 "$out/native"
run score 15 19 python3 -B "$src/SCORE.py" "$out/native"
' _ "$src" "$out"
