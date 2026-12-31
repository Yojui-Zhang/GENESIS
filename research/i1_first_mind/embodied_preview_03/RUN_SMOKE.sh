#!/bin/bash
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
ulimit -f 24576
mkdir "$out/native"
/usr/bin/time -f 'outer_user=%U outer_sys=%S wall=%e rss_kib=%M exit=%x' -o "$out/outer.time" timeout -k 2s 178s taskset -c 0 bash -c '
set -euo pipefail
src=$1; out=$2
cap(){ local bytes; bytes=$(find "$out" -type f -printf "%s\n"|awk "{s+=\$1} END{print s+0}"); test "$bytes" -le 25165824; }
(ulimit -t 40; /usr/bin/time -f "user=%U sys=%S wall=%e rss_kib=%M exit=%x" -o "$out/compile.time" timeout -k 1s 40s "$src/BUILD.sh" "$out/genesis_embodied") > "$out/compile.stdout" 2> "$out/compile.stderr"
sha256sum "$out/genesis_embodied" > "$out/binary.sha256"
cap
(ulimit -t 65; /usr/bin/time -f "user=%U sys=%S wall=%e rss_kib=%M exit=%x" -o "$out/smoke.time" timeout -k 1s 130s python3 "$src/SMOKE.py" "$out/genesis_embodied" "$out/native") > "$out/smoke.json" 2> "$out/smoke.stderr"
cap
' _ "$src" "$out"
