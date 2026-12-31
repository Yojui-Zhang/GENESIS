#!/bin/bash
set -euo pipefail
src=$(cd -- "$(dirname -- "$0")" && pwd)
out="$1"
g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -pthread "$src/../growth_09/world.cpp" "$src/../growth_09/terrain.cpp" "$src/../growth_09/learner.cpp" "$src/../growth_10/adapter.cpp" "$src/../growth_10/meaning.cpp" "$src/../growth_13/carry.cpp" "$src/../growth_13/life.cpp" "$src/../growth_14/activity.cpp" "$src/../growth_14/memory.cpp" "$src/state.cpp" "$src/cli.cpp" -o "$out"
