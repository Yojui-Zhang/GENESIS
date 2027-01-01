#!/bin/bash
set -euo pipefail
src=$(cd -- "$(dirname -- "$0")" && pwd)
out=$(realpath -- "$1")
[[ -d "$out" && -z "$(ls -A -- "$out")" ]]
cd "$src"
sha256sum -c SOURCE.sha256 > "$out/source-check.txt"
sha256sum -c SEEDS.sha256 > "$out/seed-check.txt"
export LC_ALL=C PYTHONDONTWRITEBYTECODE=1
umask 077
ulimit -v 524288
ulimit -f 65536
mkdir "$out/native"
/usr/bin/time -f 'outer_user=%U outer_sys=%S wall=%e rss_kib=%M exit=%x' -o "$out/outer_a.time" timeout -k 1s 145s taskset -c 0 bash -c '
set -euo pipefail
src=$1;out=$2
cap(){ local n; n=$(find "$out" -type f -printf "%s\n"|awk "{s+=\$1} END{print s+0}"); test "$n" -le 67108864; }
run(){ local name=$1 cpu=$2 wall=$3; shift 3; (ulimit -t "$cpu"; /usr/bin/time -f "user=%U sys=%S wall=%e rss_kib=%M exit=%x" -o "$out/$name.time" timeout -k 1s "$wall"s "$@") > "$out/$name.stdout" 2> "$out/$name.stderr"; cap; }
run build 85 85 "$src/BUILD_TESTED.sh" "$out"
run A 50 60 python3 -B "$src/SMOKE.py" A "$out/genesis_guided_life" "$src/MAPS.tsv" "$out/native"
' _ "$src" "$out"
