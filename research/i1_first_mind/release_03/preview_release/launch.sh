#!/bin/bash
# Run from a dedicated owner-authorized working directory, not release source.
set -euo pipefail
root=$(cd -- "$(dirname -- "$0")" && pwd -P)
[[ "$PWD" != "$root" && "$PWD" != "$root/bin" && "$PWD" != "$root/source" ]]
exec "$root/bin/genesis_mind" --bridge
