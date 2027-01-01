#!/bin/bash
# Exact single formal native build, same command as distributed BUILD.sh.
set -euo pipefail
src=$(cd -- "$(dirname -- "$0")" && pwd)
out=$(realpath -- "$1")
[[ -d "$out" && ! -e "$out/native-src" && ! -e "$out/genesis_guided_life" ]]
python3 -B "$src/../growth_23/prepare_integrated.py" "$out/native-src"
(cd "$out/native-src"; find . -type f -print0|LC_ALL=C sort -z|xargs -0 sha256sum) > "$out/GENERATED_SOURCE.sha256"
base="$out/native-src/native20"
g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -pthread -I "$out/native-src" \
 "$base/growth_09/world.cpp" "$base/growth_09/terrain.cpp" "$base/growth_09/learner.cpp" \
 "$base/growth_10/adapter.cpp" "$base/growth_10/meaning.cpp" "$base/growth_13/carry.cpp" \
 "$base/growth_17/learner.cpp" "$base/growth_18/skill.cpp" "$base/growth_19/places.cpp" \
 "$src/../growth_20/body.cpp" "$src/session.cpp" "$src/cli.cpp" -o "$out/genesis_guided_life"
(cd "$out";sha256sum genesis_guided_life > binary.sha256)
