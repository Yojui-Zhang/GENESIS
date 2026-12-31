#!/bin/sh
# Linux build from this distribution's sources. Usage: ./BUILD.sh [new-output-file]
set -eu
umask 077
export LC_ALL=C
[ "$#" -le 1 ] || { printf '%s\n' 'Usage: BUILD.sh [new-output-file]' >&2; exit 2; }
here=$(CDPATH= cd -P -- "$(dirname -- "$0")" && pwd -P)
out=${1:-"$PWD/genesis_embodied-rebuilt"}
case "$out" in /*) ;; *) out=$PWD/$out;; esac
dir=$(dirname -- "$out")
if [ -e "$out" ] || [ -L "$out" ] || [ ! -d "$dir" ]; then
  printf '%s\n' 'Choose a new filename in an existing directory. No previous binary is replaced.' >&2
  exit 2
fi
tmp=$(mktemp -- "$dir/.genesis-preview-build.XXXXXXXX")
trap 'rm -f -- "$tmp"' EXIT
trap 'exit 130' HUP INT TERM
cd -- "$here/src"
g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -pthread \
  growth_09/world.cpp growth_09/terrain.cpp growth_09/learner.cpp \
  growth_10/adapter.cpp growth_10/meaning.cpp \
  growth_12/lineage.cpp growth_12/grounded.cpp embodied_preview_02/cli.cpp -o "$tmp"
chmod 755 -- "$tmp"
# Same directory; exclusive link prevents racing an existing output or following an output symlink.
ln -T -- "$tmp" "$out"
printf 'Built: %s\n' "$out"
