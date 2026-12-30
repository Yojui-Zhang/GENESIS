#!/bin/bash
# Primary approved separate native CONTRACT_ONLY prefreeze check.
set -eu
export LC_ALL=C PYTHONDONTWRITEBYTECODE=1
export TMPDIR="$PWD/preflight_originals"
stage() {
 local name=$1; shift
 set +e
 /usr/bin/time -f 'user=%U sys=%S elapsed=%e maxrss_kib=%M exit=%x' -o "preflight_originals/$name.time" taskset -c 0 bash -c 'ulimit -v 524288; ulimit -t 60; ulimit -f 65536; ulimit -c 0; exec "$@"' native "$@" >"preflight_originals/$name.stdout" 2>"preflight_originals/$name.stderr"
 local rc=$?
 set -e
 printf '%s\t%s\n' "$name" "$rc" >>preflight_originals/stages.tsv
 return "$rc"
}
sha256sum -c PREFLIGHT_SOURCE_SHA256 >preflight_originals/pins.stdout
common=(../individual.cpp ../checkpoint.cpp ../teaching.cpp ../nc18/curiosity.cpp ../nc19/autobio.cpp ../nc19/self_model.cpp ../nc20/activity.cpp ../nc21/model.cpp ../../i1_evidence_belief/source.cpp ../../i1_evidence_belief/actor.cpp ../../i1_evidence_belief/nc16/inquiry.cpp proto.cpp)
stage compile_eval g++ -std=c++17 -Wall -Wextra -Werror -O2 "${common[@]}" eval.cpp -lcrypto -o preflight_originals/nc25_eval
stage compile_boundary g++ -std=c++17 -Wall -Wextra -Werror -O2 "${common[@]}" boundary.cpp -lcrypto -o preflight_originals/nc25_boundary
stage contract preflight_originals/nc25_boundary --contract
