#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ ${1:-} == --phase3 || ${1:-} == --pull || ${1:-} == --axial || ${1:-} == --section ]]; then exec bash scripts/studio_world.sh "$@"; fi
if [[ ${1:-} == --world ]]; then shift; exec bash scripts/studio_world.sh "$@"; fi
if [[ ${1:-} == --help ]]; then echo "bash scripts/studio.sh [--phase3 [--capture|--capture-live] | --pull [CASE] [--capture] | --section [--capture] | --axial [--capture] | --world [CASE [DIR]] | --review | --open WORK/world | --study scores.json [--capture NEW_DIR] | --check NEW_DIRECTORY]"; exit 0; fi
for tool in genesis-run genesis-outfit genesis-check; do
    if [[ ! -x "build/runtime/bin/$tool" ]]; then
        echo 'Run bash scripts/build_runtime.sh first.' >&2
        exit 1
    fi
done
mkdir -p build/studio workspace/studio
if [[ ! -x build/studio/genesis-studio ]] || find native/studio native/runtime/{asset_mesh,layer_io,runtime}.hpp scripts/studio.sh -newer build/studio/genesis-studio -print -quit | grep -q .; then
    tmp=$(mktemp build/studio/compile-XXXXXXXX)
    g++ -std=c++17 -Wall -Wextra -Wno-deprecated-copy -O2 -fPIC -DQT_NO_KEYWORDS -Inative/runtime native/studio/main.cpp \
        $(pkg-config --cflags --libs Qt5Widgets Qt5OpenGL jsoncpp) -lGL -o "$tmp"
    mv "$tmp" build/studio/genesis-studio
fi
exec build/studio/genesis-studio "$@"
