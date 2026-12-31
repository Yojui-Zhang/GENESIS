#!/bin/sh
# Start the distributed binary only. No compile, data generation or download.
set -eu
umask 077
if [ "$#" -ne 1 ] || [ ! -d "$1" ]; then
  printf '%s\n' 'Usage: ./START.sh EXISTING_STATE_DIRECTORY' >&2
  printf '%s\n' 'New life: choose a fresh, private, empty directory. To resume: use the same saved directory.' >&2
  exit 2
fi
here=$(CDPATH= cd -P -- "$(dirname -- "$0")" && pwd -P)
exec "$here/genesis_embodied" --profiles "$here/research_profiles" --state "$1"
