#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
[[ $# == 1 && ! -e "$1" && -d "$(dirname "$1")" ]]
g++ -std=c++17 -O2 -Wall -Wextra -Wno-deprecated-copy -fPIC native/world/axial_contact_cli.cpp $(pkg-config --cflags --libs Qt5Core sqlite3) -o "$1"
