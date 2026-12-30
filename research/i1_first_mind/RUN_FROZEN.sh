#!/bin/bash
set -u
export LC_ALL=C
export TMPDIR="$PWD/originals"
ulimit -v 524288
ulimit -t 300
ulimit -f 4096
ulimit -c 0
stage() {
 local name=$1; shift
 /usr/bin/time -f 'user=%U sys=%S elapsed=%e maxrss_kib=%M exit=%x' -o "originals/$name.time" "$@" >"originals/$name.stdout" 2>"originals/$name.stderr"
 local rc=$?; printf '%s\t%s\n' "$name" "$rc" >> originals/stages.tsv; return "$rc"
}
stage source_pins sha256sum -c SOURCE_FREEZE_SHA256 || exit $?
stage input_pins sha256sum -c INPUT_FREEZE_SHA256 || exit $?
stage compile g++ -std=c++17 -Wall -Wextra -Werror -O2 individual.cpp checkpoint.cpp teaching.cpp mind_cli.cpp ../i1_evidence_belief/source.cpp ../i1_evidence_belief/actor.cpp ../i1_evidence_belief/nc16/inquiry.cpp -lcrypto -o originals/genesis_mind || exit $?
mkdir originals/state originals/snapshots || exit $?
run_mind() { local name=$1 dir=$2 cmds=$3; stage "$name" originals/genesis_mind ../i1_evidence_belief/sources "$dir" < "$cmds"; }
run_mind a1 originals/state a1.commands || exit $?
cp originals/state/A.fm17 originals/snapshots/A_after_a1.fm17 || exit $?
sha256sum originals/state/A.fm17 > originals/a1_checkpoint.sha || exit $?
run_mind a2b originals/state a2_b.commands || exit $?
cp originals/state/A.fm17 originals/snapshots/A_after_a2.fm17 || exit $?
cp originals/state/B.fm17 originals/snapshots/B_after_b.fm17 || exit $?
stage fixtures python3 -B negative_fixtures.py || exit $?
sha256sum originals/state/*.fm17 originals/{truncated,corrupted,wrongid}/*.fm17 > originals/negative_before.sha || exit $?
run_mind trunc originals/truncated bad_a.commands || exit $?
run_mind corrupt originals/corrupted bad_a.commands || exit $?
run_mind mismatch originals/wrongid bad_b.commands || exit $?
run_mind valid originals/state valid_a.commands || exit $?
sha256sum originals/state/*.fm17 originals/{truncated,corrupted,wrongid}/*.fm17 > originals/negative_after.sha || exit $?
stage preserved cmp originals/negative_before.sha originals/negative_after.sha || exit $?
stage grade python3 -B grade.py originals phrases.json || exit $?
