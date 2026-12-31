#!/bin/sh
# No service, package manager, network, or automatic activity.
set -eu
umask 077
here=$(CDPATH= cd -P -- "$(dirname -- "$0")" && pwd -P)
bin=$here/genesis_individual
case $# in
  0) : "${HOME:?HOME is not set; specify --workdir DIR}"
     state=$HOME/.genesis-embodied-preview-v0.1;;
  2) [ "$1" = --workdir ] && [ -n "$2" ] || { echo 'Usage: START.sh [--workdir DIR]' >&2; exit 2; }
     state=$2;;
  *) echo 'Usage: START.sh [--workdir DIR]' >&2; exit 2;;
esac
[ -f "$bin" ] && [ -x "$bin" ] && [ ! -L "$bin" ] || {
  echo 'Missing or unexpected genesis_individual binary next to START.sh.' >&2; exit 2;
}
case "$state" in /*) ;; *) state=$PWD/$state;; esac
# The native CLI also checks the complete path, owner and mode before loading anything.
# Existing directories are never chmod-ed. Create only a single leaf, not a directory tree.
if [ -L "$state" ]; then
  echo 'A symlink is not a dedicated work directory.' >&2; exit 2
elif [ ! -d "$state" ]; then
  parent=$(dirname -- "$state")
  [ -d "$parent" ] && [ ! -e "$state" ] || {
    echo 'Choose a dedicated directory under an existing, trusted parent.' >&2; exit 2;
  }
  # Reject symlink ancestors and ambiguous dot segments before creating the leaf.
  [ "$(realpath -e -- "$parent")" = "$parent" ] || {
    echo 'Use a physical workdir path with no symlink or dot components.' >&2; exit 2;
  }
  mkdir -m 700 -- "$state"
fi
printf 'Local save directory: %s\n' "$state" >&2
exec "$bin" --workdir "$state"
