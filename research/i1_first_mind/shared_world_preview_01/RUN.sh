#!/bin/bash
set -euo pipefail
src=$(cd -- "$(dirname -- "$0")" && pwd)
out=$(realpath -- "$1")
[[ -d "$out" && -z "$(ls -A -- "$out")" ]]
cd "$src"
sha256sum -c SOURCE.sha256 > "$out/source-check.txt"
sha256sum -c INPUT.sha256 > "$out/input-check.txt"
export LC_ALL=C PYTHONDONTWRITEBYTECODE=1
umask 077
ulimit -v 524288
ulimit -f 65536
mkdir "$out/native"
/usr/bin/time -f 'outer_user=%U outer_sys=%S wall=%e rss_kib=%M exit=%x' -o "$out/outer.time" timeout -k 1s 225s taskset -c 0 bash -c '
set -euo pipefail
src=$1;out=$2
cap(){ local n; n=$(find "$out" -type f -printf "%s\n"|awk "{s+=\$1} END{print s+0}"); test "$n" -le 67108864; }
run(){ local name=$1 cpu=$2 wall=$3; shift 3; (ulimit -t "$cpu"; /usr/bin/time -f "user=%U sys=%S wall=%e rss_kib=%M exit=%x" -o "$out/$name.time" timeout -k 1s "$wall"s "$@") > "$out/$name.stdout" 2> "$out/$name.stderr"; cap; }
run compile 65 66 "$src/BUILD.sh" "$out/genesis_shared_world"
(cd "$out";sha256sum genesis_shared_world > binary.sha256)
run driver 96 98 python3 -B "$src/driver.py" "$out/genesis_shared_world" "$src/INPUT.tsv" "$out/native"
run score 9 10 python3 -B "$src/score.py" "$src/INPUT.tsv" "$out/native"
' _ "$src" "$out"
