#!/bin/sh
set -eu
umask 077
if [ "$#" -ne 1 ] || [ ! -d "$1" ]; then
    printf '%s\n' 'Usage: ./START.sh EXISTING_STATE_DIRECTORY' >&2
    printf '%s\n' 'New individual: use a fresh private empty directory; resume: use the same directory.' >&2
    exit 2
fi
here=$(CDPATH= cd -P -- "$(dirname -- "$0")" && pwd -P)
exec "$here/genesis_embodied" "$1"
