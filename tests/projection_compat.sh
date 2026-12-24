#!/usr/bin/env bash
# From repository root, pass the frozen evidence worktree and an unused output path.
set -euo pipefail
[[ $# == 2 && "$2" = /* ]]
mkdir "$2"
bash scripts/build_private_observation.sh "$2"
g++ -std=c++17 -O2 -Wall -Wextra -Wno-deprecated-copy -fPIC -Inative/world \
    tests/projection_compat.cpp $(pkg-config --cflags --libs Qt5Core sqlite3) -o "$2/check"
python3 -IB tests/projection_compat.py "$1" "$2/check"
"$2/check" "$2" "$2/probe"
python3 -IB tests/projection_compat.py "$2/log.json"
