#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
d=$PWD/workspace/strata
loader="$d/sysroot/lib/x86_64-linux-gnu/ld-linux-x86-64.so.2"
engine="$d/q4/strata"
if [[ -x "$loader" ]]; then
  exec "$loader" --library-path "$d/sysroot/lib/x86_64-linux-gnu:$d/sysroot/usr/lib/x86_64-linux-gnu:$d/q4" "$engine" "$@"
fi
exec "$engine" "$@"
