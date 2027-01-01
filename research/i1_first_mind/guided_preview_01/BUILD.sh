#!/bin/bash
set -euo pipefail
here=$(cd -- "$(dirname -- "$0")" && pwd)
# In repo src is this directory; in release the exact sources are under src/guided_preview_01.
if [[ -d "$here/src/guided_preview_01" ]]; then src="$here/src/guided_preview_01"; else src="$here"; fi
out=${1:-"$PWD/genesis_guided.rebuilt"}
[[ "$out" = /* ]] || out="$PWD/$out"
[[ ! -e "$out" && ! -L "$out" ]]
cd "$src"
# Compile only the new output requested. The validated packaged binary is never replaced.
exec g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -pthread \
 ../growth_09/world.cpp ../growth_09/terrain.cpp ../growth_09/learner.cpp \
 ../growth_10/adapter.cpp ../growth_10/meaning.cpp \
 ../growth_13/carry.cpp ../growth_13/life.cpp ../growth_14/activity.cpp ../growth_14/memory.cpp \
 ../growth_17/learner.cpp ../growth_18/activity.cpp ../growth_18/skill.cpp \
 ../growth_19/life.cpp ../growth_19/places.cpp native17.cpp session.cpp cli.cpp -o "$out"
