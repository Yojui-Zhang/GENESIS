#!/bin/bash
set -eu
root=$(cd -- "$(dirname -- "$0")" && pwd -P)
if [[ $# != 1 || "$1" != /* || ! -d "$1" || ! -x "$root/bin/genesis_mind" ]]; then
    printf '%s\n' 'Usage: ./launch.sh /absolute/existing/private/session-directory (build first)' >&2
    exit 2
fi
cd -- "$1"
if [[ "$(pwd -P)/" == "$root/"* ]]; then
    printf '%s\n' 'Choose a dedicated user data directory outside the release package.' >&2
    exit 2
fi
exec "$root/bin/genesis_mind"
