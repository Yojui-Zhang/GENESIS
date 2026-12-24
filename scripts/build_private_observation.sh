#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
[[ $# == 1 && -d "$1" && ! -e "$1/supervisor" && ! -e "$1/probe" ]]
g++ -std=c++17 -O2 -Wall -Wextra -Wno-deprecated-copy -fPIC -Inative/world tests/private_observation_supervisor.cpp $(pkg-config --cflags --libs Qt5Core sqlite3) -o "$1/supervisor"
g++ -std=c++17 -O2 -Wall -Wextra tests/private_observation_probe.cpp -o "$1/probe"
