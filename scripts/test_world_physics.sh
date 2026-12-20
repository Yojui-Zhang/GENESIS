#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
mj=$(realpath .venv/lib/python*/site-packages/mujoco)
mkdir -p build/world
g++ -std=c++17 -O2 -Wall -Wextra -Wno-deprecated-copy -fPIC -Inative/world -Inative/runtime -I"$mj/include" tests/world_physics.cpp "$mj"/libmujoco.so.* -Wl,-rpath,"$mj" $(pkg-config --cflags --libs Qt5Core jsoncpp sqlite3) -o build/world/physics
timeout 5400 build/world/physics
