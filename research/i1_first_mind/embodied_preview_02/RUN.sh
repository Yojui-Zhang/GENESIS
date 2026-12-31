#!/bin/bash
# One build of staged release sources and one real two-life smoke.
set -euo pipefail
src=$(cd -- "$(dirname -- "$0")" && pwd)
out=$(realpath -- "$1")
[[ -d "$out" && -z "$(ls -A -- "$out")" ]]
cd "$src"
sha256sum -c SOURCE.sha256 > "$out/source-check.txt"
sha256sum -c SEEDS.sha256 > "$out/seed-check.txt"
(cd research_profiles && sha256sum -c LINEAGE.sha256) > "$out/profile-check.txt"
export LC_ALL=C
umask 077
ulimit -v 524288
ulimit -f 24576
/usr/bin/time -f 'outer_user=%U outer_sys=%S wall=%e rss_kib=%M exit=%x' -o "$out/outer.time" timeout -k 2s 178s taskset -c 0 bash -c '
set -euo pipefail
src=$1; out=$2
(ulimit -t 30; /usr/bin/time -f "user=%U sys=%S wall=%e rss_kib=%M exit=%x" -o "$out/compile.time" timeout -k 1s 28s "$src/BUILD.sh" "$out/genesis_embodied") > "$out/compile.stdout" 2> "$out/compile.stderr"
sha256sum "$out/genesis_embodied" > "$out/binary.sha256"
file "$out/genesis_embodied" > "$out/binary.file"
# Smoke source imposes one 95 second wall bound, 12 CPU s per each of its
# four actual processes and 12 CPU s for driver; combined <=60 + build30.
 /usr/bin/time -f "user=%U sys=%S wall=%e rss_kib=%M exit=%x" -o "$out/smoke.time" python3 "$src/SMOKE.py" --binary "$out/genesis_embodied" --profiles "$src/research_profiles" --maps "$src/SMOKE_MAPS.tsv" --out "$out/smoke" > "$out/smoke.stdout" 2> "$out/smoke.stderr"
bytes=$(find "$out" -type f -printf "%s\n" | awk "{s+=\$1} END {print s+0}")
test "$bytes" -le 25165824
' _ "$src" "$out"
