#!/bin/bash
set -euo pipefail
src=$(cd -- "$(dirname -- "$0")" && pwd)
out=$(realpath -- "$1")
[[ -d "$out/native" && -f "$out/native/p2.done" && -f "$out/REQUESTS.tsv" && -f "$out/teacher2.sha256" && ! -e "$out/outer_c.time" ]]
cd "$src"
sha256sum -c SOURCE.sha256 >/dev/null
sha256sum -c SEEDS.sha256 >/dev/null
(cd "$out";sha256sum -c binary.sha256;sha256sum -c teacher1.sha256;sha256sum -c teacher2.sha256)
export LC_ALL=C PYTHONDONTWRITEBYTECODE=1
umask 077
ulimit -v 524288
ulimit -f 32768
/usr/bin/time -f 'outer_user=%U outer_sys=%S wall=%e rss_kib=%M exit=%x' -o "$out/outer_c.time" timeout -k 1s 75s taskset -c 0 bash -c '
set -euo pipefail
src=$1;out=$2
cap(){ local n; n=$(find "$out" -type f -printf "%s\n"|awk "{s+=\$1} END{print s+0}"); test "$n" -le 23068672; }
run(){ local name=$1 cpu=$2 wall=$3; shift 3; (ulimit -t "$cpu"; /usr/bin/time -f "user=%U sys=%S wall=%e rss_kib=%M exit=%x" -o "$out/$name.time" timeout -k 1s "$wall"s "$@") > "$out/$name.stdout" 2> "$out/$name.stderr"; cap; }
run p3 43 58 "$out/b25_runner" p3 "$out/REQUESTS.tsv" "$out/native"
run score 12 14 python3 -B "$src/SCORE.py" "$out/native"
' _ "$src" "$out"
