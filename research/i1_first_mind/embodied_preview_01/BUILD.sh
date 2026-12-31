#!/bin/sh
# Usage: ./BUILD.sh [NEW_OUTPUT_PATH]. Install only a completed, not-yet-existing output.
# Works in the research tree and in the released src/ layout; does not fetch anything.
set -eu
umask 077
export LC_ALL=C
if [ "$#" -gt 1 ]; then
  echo 'Usage: BUILD.sh [new-output-file]' >&2; exit 2
fi
here=$(CDPATH= cd -P -- "$(dirname -- "$0")" && pwd -P)
core=$here/../growth_09
out=${1:-"$PWD/genesis_individual-rebuilt"}
case "$out" in /*) ;; *) out=$PWD/$out;; esac
dir=$(dirname -- "$out")
if [ -e "$out" ] || [ -L "$out" ] || [ ! -d "$dir" ]; then
  echo 'Choose a new output filename in an existing directory; no outputs are overwritten.' >&2
  exit 2
fi
tmp=$(mktemp -- "$dir/.genesis-compile.XXXXXXXX")
trap 'rm -f -- "$tmp"' EXIT
trap 'exit 130' HUP INT TERM
g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic \
  "$here/cli.cpp" "$here/render.cpp" \
  "$core/world.cpp" "$core/terrain.cpp" "$core/learner.cpp" \
  "$core/individual.cpp" "$core/joint.cpp" -o "$tmp"
chmod 700 -- "$tmp"
# Link in same output directory. GNU ln -T refuses an existing name, including a directory.
ln -T -- "$tmp" "$out"
printf 'Built: %s\n' "$out"
