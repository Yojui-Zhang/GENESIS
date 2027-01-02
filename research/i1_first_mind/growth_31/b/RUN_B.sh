#!/bin/bash
set -euo pipefail
src=$(cd -- "$(dirname -- "$0")" && pwd)
out=$(realpath -- "$1")
[[ -d "$out/native" && -f "$out/native/p1.done" && ! -e "$out/native/p2.done" && ! -e "$out/outer_b.time" ]]
cd "$src"
sha256sum -c SOURCE.sha256 >/dev/null
sha256sum -c INPUT.sha256 >/dev/null
(cd "$out";sha256sum -c binary.sha256)
export LC_ALL=C PYTHONDONTWRITEBYTECODE=1
umask 077
ulimit -v 524288
ulimit -f 65536
/usr/bin/time -f 'outer_user=%U outer_sys=%S wall=%e rss_kib=%M exit=%x' -o "$out/outer_b.time" timeout -k 1s 75s taskset -c 0 bash -c '
set -euo pipefail
src=$1;out=$2
(ulimit -t 60; /usr/bin/time -f "user=%U sys=%S wall=%e rss_kib=%M exit=%x" -o "$out/p2.time" timeout -k 1s 68s "$out/gnle29_runner" p2 "$src/INPUT.tsv" "$out/native") > "$out/p2.stdout" 2> "$out/p2.stderr"
n=$(find "$out" -type f -printf "%s\n"|awk "{s+=\$1} END{print s+0}"); test "$n" -le 33554432
' _ "$src" "$out"
