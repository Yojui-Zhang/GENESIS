#!/bin/bash
# Optional local rebuild from included source; original distributed ELF already tested.
set -euo pipefail
root=$(cd -- "$(dirname -- "$0")" && pwd)
test $# = 1
target=$1
test ! -e "$target"
(cd "$root";sha256sum -c MANIFEST.sha256 >/dev/null)
tmp=$(mktemp -d /tmp/genesis-guided-life-build.XXXXXXXX)
trap 'rm -rf -- "$tmp"' EXIT
"$root/source/research/i1_first_mind/guided_life_preview_01/BUILD_TESTED.sh" "$tmp"
install -m755 -- "$tmp/genesis_guided_life" "$target"
echo "Rebuilt local binary: $target (not the tested distribution binary)"
