#!/bin/bash
set -u
export LC_ALL=C PYTHONDONTWRITEBYTECODE=1
export TMPDIR="$PWD/originals"
stage() {
 local name=$1; shift
 /usr/bin/time -f 'user=%U sys=%S elapsed=%e maxrss_kib=%M exit=%x' -o "originals/$name.time" "$@" >"originals/$name.stdout" 2>"originals/$name.stderr"
 local rc=$?; printf '%s\t%s\n' "$name" "$rc" >> originals/stages.tsv; return "$rc"
}
native() {
 local name=$1; shift
 stage "$name" taskset -c 0 bash -c 'ulimit -v 524288; ulimit -t 100; ulimit -f 65536; ulimit -c 0; exec "$@"' native "$@"
}
common=(../individual.cpp ../checkpoint.cpp ../teaching.cpp ../nc18/curiosity.cpp ../nc19/autobio.cpp ../nc19/self_model.cpp ../nc20/activity.cpp ../nc21/model.cpp ../../i1_evidence_belief/source.cpp ../../i1_evidence_belief/actor.cpp ../../i1_evidence_belief/nc16/inquiry.cpp)
stage source_pins sha256sum -c SOURCE_FREEZE_SHA256 || exit $?
stage input_pins sha256sum -c INPUT_FREEZE_SHA256 || exit $?
native compile_baseline g++ -std=c++17 -Wall -Wextra -Werror -O2 "${common[@]}" baseline.cpp -lcrypto -o originals/baseline || exit $?
native compile_boundary g++ -std=c++17 -Wall -Wextra -Werror -O2 "${common[@]}" boundary.cpp -lcrypto -o originals/nc24_boundary || exit $?
native baseline originals/baseline dev.tsv queries.tsv || exit $?
# Reserve the formal combined 1800s CPU budget: pre-model stages must
# spend <=55s actual CPU, model child <=1700s, post native stages <=18s each.
python3 -B - <<'BUDGET'
from pathlib import Path
total=0.0
for f in Path('originals').glob('*.time'):
    p=dict(x.split('=',1) for x in f.read_text().split())
    total+=float(p['user'])+float(p['sys'])
if total>55:raise SystemExit('NC24 combined CPU pre-model reserve stop')
print('pre-model native/hash CPU',total)
BUDGET
test $? -eq 0 || exit 125
stage shared_prior python3 -B guard.py formal originals/shared_model -- /home/es912/miniconda3/envs/sd_enhance/bin/python -B eval.py dev.tsv held.tsv contrast.tsv originals/baseline.stdout originals/packets.tsv || exit $?
stage boundary taskset -c 0 bash -c 'ulimit -v 524288; ulimit -t 18; ulimit -f 65536; ulimit -c 0; exec "$@"' native originals/nc24_boundary dev.tsv held.tsv contrast.tsv originals/packets.tsv || exit $?
stage grade taskset -c 0 bash -c 'ulimit -v 524288; ulimit -t 18; ulimit -f 65536; ulimit -c 0; exec "$@"' native python3 -B grade.py originals || exit $?
