#!/usr/bin/env bash
set -euo pipefail
umask 077
test "$#" = 1 || { echo 'usage: r15_a1_native_build.sh NEW_BIN_DIR' >&2; exit 2; }
root="$(cd "$(dirname "$0")/.." && pwd -P)"
dst="$(readlink -m -- "$1")"
test ! -e "$dst" && test ! -L "$dst"
mkdir -- "$dst"
cd "$root"
flags=(-std=c++17 -O2 -Wall -Wextra -fPIC -Inative/world)
read -ra worlddeps <<< "$(pkg-config --cflags --libs Qt5Core sqlite3 jsoncpp)"
read -ra relaydeps <<< "$(pkg-config --cflags --libs Qt5Core)"
g++ "${flags[@]}" native/world/r15_a1_policy.cpp -o "$dst/r15-a1-policy"
g++ "${flags[@]}" native/world/r15_a1_native_transport.cpp -o "$dst/r15-a1-transport" "${relaydeps[@]}"
g++ "${flags[@]}" native/world/r15_a1_native.cpp -o "$dst/r15-a1-world" "${worlddeps[@]}"
(cd "$dst" && sha256sum r15-a1-policy r15-a1-transport r15-a1-world > BINARY_SHA256SUMS)
