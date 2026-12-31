#!/bin/bash
set -eu
export LC_ALL=C PYTHONDONTWRITEBYTECODE=1 TMPDIR="$PWD/originals"
sha256sum -c SOURCE_FREEZE_SHA256 >originals/source_pins.stdout
cp -p --no-clobber ../state_continuity_01/originals_b2/genesis_mind originals/genesis_mind
test "$(sha256sum originals/genesis_mind|cut -d' ' -f1)" = adf2de4fb392e2820672d396b0300201eafcf7dbe54734178466a6cbaa2d14b8
stage(){
 local n=$1 cap=$2; shift 2
 set +e
 RELEASE_STAGE_CPU="$cap" /usr/bin/time -f 'user=%U sys=%S elapsed=%e maxrss_kib=%M exit=%x' -o "originals/$n.time" taskset -c 0 bash -c 'ulimit -v 524288; ulimit -t "$1"; ulimit -f 7168; ulimit -c 0; shift; exec "$@"' bounded "$cap" "$@" >"originals/$n.stdout" 2>"originals/$n.stderr"
 local rc=$?
 set -e
 printf '%s\t%s\n' "$n" "$rc" >> originals/stages.tsv
 test "$(du -s -B1 .|cut -f1)" -lt 8388608 || return 125
 return "$rc"
}
stage activity 20 python3 -B experiment.py originals/genesis_mind originals
stage grade 9 python3 -B grade.py originals
