#!/bin/bash
# No arguments; ONLY after independent review and exact-freeze root GO.
set -euo pipefail
test "$#" -eq 0
here=/tmp/genesis-dot-i1-virtual-route-data-01/research/i1_virtual_route_data
test "$0" = "$here/run_probe.sh"
umask 077
# Parent's internal cutoff is 82s with a finalization reserve. External hard
# ceiling covers interpreter startup and controller; no nested rerun mode.
exec /usr/bin/time -f 'outer_wall_s=%e peak_rss_kib=%M exit=%x' \
    /usr/bin/timeout --signal=TERM --kill-after=2s 87s \
    /home/es912/miniconda3/bin/python3.12 -I -S -B "$here/launch.py"
