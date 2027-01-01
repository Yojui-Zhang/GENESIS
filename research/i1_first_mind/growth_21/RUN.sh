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
/usr/bin/time -f 'outer_user=%U outer_sys=%S wall=%e rss_kib=%M exit=%x' -o "$out/outer.time" timeout -k 1s 238s taskset -c 0 bash -c '
set -euo pipefail
src=$1; out=$2
cap(){ local n; n=$(find "$out" -type f -printf "%s\n"|awk "{s+=\$1} END{print s+0}"); test "$n" -le 67108864; }
run(){ local name=$1 cpu=$2 wall=$3; shift 3; (ulimit -t "$cpu"; /usr/bin/time -f "user=%U sys=%S wall=%e rss_kib=%M exit=%x" -o "$out/$name.time" timeout -k 1s "$wall"s "$@") > "$out/$name.stdout" 2> "$out/$name.stderr"; cap; }
run source_prepare 10 12 python3 -B "$src/../growth_20/prepare_native.py" "$out/native-src"
(cd "$out/native-src"; find . -type f -print0|LC_ALL=C sort -z|xargs -0 sha256sum) > "$out/GENERATED_SOURCE.sha256"
base="$out/native-src/native20"
run compile 55 60 g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -pthread -I "$out/native-src" \
 "$base/growth_09/world.cpp" "$base/growth_09/terrain.cpp" "$base/growth_09/learner.cpp" \
 "$base/growth_10/adapter.cpp" "$base/growth_10/meaning.cpp" "$base/growth_13/carry.cpp" \
 "$src/../growth_20/body.cpp" "$src/../growth_20/control_authority.cpp" "$src/runner.cpp" -o "$out/gnle19"
sha256sum "$out/gnle19" > "$out/binary.sha256"
run p1 45 65 "$out/gnle19" p1 "$src/PUBLIC_MAPS.tsv" "$out/native"
run p2 25 40 "$out/gnle19" p2 "$out/native"
run p3 40 65 "$out/gnle19" p3 "$out/native"
# Prospective probe identities are supplied for the first time after all no-task maintenance windows end.
run p4 40 80 "$out/gnle19" p4 "$src/PROBES.tsv" "$out/native"
run score 15 19 python3 -B "$src/SCORE.py" "$out/native"
' _ "$src" "$out"
