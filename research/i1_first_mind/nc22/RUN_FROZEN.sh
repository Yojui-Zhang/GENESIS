#!/bin/bash
set -u
export LC_ALL=C
export TMPDIR="$PWD/originals"
ulimit -v 524288
ulimit -t 300
ulimit -f 16384
ulimit -c 0
stage() {
 local name=$1; shift
 /usr/bin/time -f 'user=%U sys=%S elapsed=%e maxrss_kib=%M exit=%x' -o "originals/$name.time" "$@" >"originals/$name.stdout" 2>"originals/$name.stderr"
 local rc=$?; printf '%s\t%s\n' "$name" "$rc" >> originals/stages.tsv; return "$rc"
}
common=(../individual.cpp ../checkpoint.cpp ../teaching.cpp ../nc18/curiosity.cpp ../nc19/autobio.cpp ../nc19/self_model.cpp ../nc20/activity.cpp ../nc21/model.cpp ../../i1_evidence_belief/source.cpp ../../i1_evidence_belief/actor.cpp ../../i1_evidence_belief/nc16/inquiry.cpp)
stage source_pins sha256sum -c SOURCE_FREEZE_SHA256 || exit $?
stage input_pins sha256sum -c INPUT_FREEZE_SHA256 || exit $?
stage compile_eval g++ -std=c++17 -Wall -Wextra -Werror -O2 "${common[@]}" eval.cpp -lcrypto -o originals/nc22_eval || exit $?
stage compile_cli g++ -std=c++17 -Wall -Wextra -Werror -O2 "${common[@]}" ../mind_cli.cpp -lcrypto -o originals/genesis_mind || exit $?
stage pre originals/nc22_eval pre forms.tsv events.tsv originals/eval_state ../../i1_evidence_belief/sources || exit $?
stage post originals/nc22_eval post forms.tsv events.tsv originals/eval_state ../../i1_evidence_belief/sources || exit $?
stage driver python3 -B cli_driver.py originals || exit $?
stage grade python3 -B grade.py originals || exit $?
