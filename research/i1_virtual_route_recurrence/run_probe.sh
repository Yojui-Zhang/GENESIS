#!/bin/bash
# Single absolute, no-arg invocation ONLY after exact freeze reviews + root GO.
set -euo pipefail
test "$#" -eq 0
here=/tmp/genesis-dot-i1-virtual-route-recurrence-02/research/i1_virtual_route_recurrence
test "$0" = "$here/run_probe.sh"
umask 077
exec /usr/bin/time -f 'outer_wall_s=%e peak_rss_kib=%M exit=%x' \
    /usr/bin/timeout --signal=TERM --kill-after=2s 87s \
    /home/es912/miniconda3/bin/python3.12 -I -S -B "$here/launch.py"
