#!/usr/bin/env bash
set -euo pipefail
umask 077
test "$#" = 1 || exit 2
root="$(cd "$(dirname "$0")/.." && pwd -P)"
dst="$(readlink -m -- "$1")"; test ! -e "$dst"; test ! -L "$dst"; mkdir -- "$dst"
cd "$root"; flags=(-std=c++17 -O1 -Wall -Wextra -fPIC -Inative/world)
read -ra deps <<< "$(pkg-config --cflags --libs Qt5Core sqlite3 jsoncpp)"
g++ "${flags[@]}" native/world/r15_a2_policy.cpp -o "$dst/r15-a2-policy"
g++ "${flags[@]}" native/world/r15_a2_relay.cpp -o "$dst/r15-a2-relay" "${deps[@]}"
g++ "${flags[@]}" native/world/r15_a2_writer.cpp -o "$dst/r15-a2-writer" "${deps[@]}"
install -m 0500 scripts/r15_a2_native_gate.py "$dst/r15-a2-world"
(cd "$dst" && sha256sum r15-a2-policy r15-a2-relay r15-a2-writer r15-a2-world > BINARY_SHA256SUMS)
