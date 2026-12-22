#!/usr/bin/env bash
set -euo pipefail
umask 077
test "$#" = 1 || { echo 'usage: r15_a0_native_build.sh NEW_BIN_DIR' >&2; exit 2; }
root="$(cd "$(dirname "$0")/.." && pwd -P)"
dst="$(readlink -m -- "$1")"
test ! -e "$dst" && test ! -L "$dst"
mkdir -- "$dst"
cd "$root"
flags=(-std=c++17 -O2 -Wall -Wextra -fPIC -Inative/world)
read -ra deps <<< "$(pkg-config --cflags --libs Qt5Core sqlite3 jsoncpp)"
g++ "${flags[@]}" native/world/r15_a0_policy.cpp -o "$dst/r15-a0-policy"
g++ "${flags[@]}" native/world/r15_a0_native.cpp -o "$dst/r15-a0-world" "${deps[@]}"
g++ "${flags[@]}" -DR15_A0_FAULT_CONTROL=1 native/world/r15_a0_native.cpp -o "$dst/r15-a0-txn-fault" "${deps[@]}"
(cd "$dst" && sha256sum r15-a0-policy r15-a0-world r15-a0-txn-fault > BINARY_SHA256SUMS)
