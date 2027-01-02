#!/bin/bash
# Rebuild source candidate; formal acceptance uses one invocation via RUN.sh.
set -euo pipefail
src=$(cd -- "$(dirname -- "$0")" && pwd)
[[ $# == 1 && ! -e "$1" ]]
out=$(realpath -m -- "$1")
cd "$src"
exec g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic cli.cpp -o "$out"
