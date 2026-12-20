#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p build/world
g++ -std=c++17 -pthread -O2 -Wall -Wextra -Wno-deprecated-copy -fPIC -Inative/world -Inative/runtime tests/world_history.cpp $(pkg-config --cflags --libs Qt5Core sqlite3 jsoncpp) -o build/world/history
timeout 3600 build/world/history "$@"
