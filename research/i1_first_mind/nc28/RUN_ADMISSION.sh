#!/bin/bash
set -eu
export LC_ALL=C PYTHONDONTWRITEBYTECODE=1
export TMPDIR="$PWD/admission_originals"
sha256sum -c A_SOURCE_SHA256 >admission_outer_source_pins.txt
# Actual parser itself creates the output directory; caller holds outer timings outside.
taskset -c 0 bash -c 'ulimit -v 524288; ulimit -t 90; ulimit -f 32768; ulimit -c 0; exec python3 -B scan_sources.py 892a4a1f1f98229acfd422ce8432944138fcebc6 admission_originals'
