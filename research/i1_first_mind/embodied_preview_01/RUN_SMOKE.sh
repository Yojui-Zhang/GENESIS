#!/bin/bash
# Exactly one frozen compile and one two-PID smoke driver; no retry.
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
ulimit -t 110
ulimit -f 30000
/usr/bin/time -f 'outer_user=%U outer_sys=%S wall=%e rss_kib=%M exit=%x' -o "$out/outer.time" timeout -k 1s 115s taskset -c 0 bash -c '
set -euo pipefail
src=$1; out=$2
/usr/bin/time -f "user=%U sys=%S wall=%e rss_kib=%M exit=%x" -o "$out/compile.time" timeout -k 1s 45s "$src/BUILD.sh" "$out/genesis_individual" > "$out/compile.stdout" 2> "$out/compile.stderr"
sha256sum "$out/genesis_individual" > "$out/binary.sha256"
seed=$(cat "$src/SMOKE_SEED.txt")
/usr/bin/time -f "user=%U sys=%S wall=%e rss_kib=%M exit=%x" -o "$out/smoke.time" python3 "$src/SMOKE.py" "$out/genesis_individual" "$out/smoke" "$seed" > "$out/smoke.stdout" 2> "$out/smoke.stderr"
[ "$(du -sb "$out" | cut -f1)" -le 30000000 ] && [ "$(du -s -B1 "$out" | cut -f1)" -le 30000000 ]
' _ "$src" "$out"
