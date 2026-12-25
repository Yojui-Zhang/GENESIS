#!/bin/bash
# Once, only after exact freeze and independent root GO.
set -euo pipefail
test "$#" -eq 0
here=/tmp/genesis-dot-i1-virtual-adaptive-control-01/research/i1_virtual_adaptive_control
test "$0" = "$here/run_probe.sh"
umask 077
exec /usr/bin/time -f 'outer_wall_s=%e peak_rss_kib=%M exit=%x' \
    /usr/bin/timeout --signal=TERM --kill-after=2s 87s \
    /home/es912/miniconda3/bin/python3.12 -I -S -B "$here/launch.py"
