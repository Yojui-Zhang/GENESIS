#!/bin/bash
set -eu
export LC_ALL=C PYTHONDONTWRITEBYTECODE=1
export TMPDIR="$PWD/originals"
stage() {
 local name=$1 maxcpu=$2; shift 2
 local cap
 cap=$(python3 -B - "$maxcpu" <<'PY'
from pathlib import Path
import sys
used=0
for p in [Path('admission_outer.time')]+list(Path('originals').glob('*.time')):
 if p.name=='outer.time':continue
 fields=dict(x.split('=',1) for x in p.read_text().splitlines()[-1].split())
 used+=float(fields['user'])+float(fields['sys'])
cap=min(int(sys.argv[1]),int(300-used)-1)
assert cap>0
print(cap)
PY
 )
 set +e
 /usr/bin/time -f 'user=%U sys=%S elapsed=%e maxrss_kib=%M exit=%x' -o "originals/$name.time" taskset -c 0 bash -c 'ulimit -v 524288; ulimit -t "$1"; ulimit -f 49152; ulimit -c 0; shift; exec "$@"' bounded "$cap" "$@" >"originals/$name.stdout" 2>"originals/$name.stderr"
 local rc=$?
 set -e
 printf '%s\t%s\n' "$name" "$rc" >> originals/stages.tsv
 return "$rc"
}
sha256sum -c SOURCE_FREEZE_SHA256 >originals/source_pins.stdout
sha256sum -c INPUT_FREEZE_SHA256 >originals/input_pins.stdout
sha256sum -c ADMISSION_RAW_SHA256 >originals/admission_pins.stdout
python3 -B -c 'import json;assert json.load(open("admission_originals/ADMISSION.json"))["status"]=="PASS"'
common=(../individual.cpp ../checkpoint.cpp ../teaching.cpp ../nc18/curiosity.cpp ../nc19/autobio.cpp ../nc19/self_model.cpp ../nc20/activity.cpp ../../i1_evidence_belief/source.cpp ../../i1_evidence_belief/actor.cpp ../../i1_evidence_belief/nc16/inquiry.cpp)
stage compile 100 g++ -std=c++17 -Wall -Wextra -Werror -O2 "${common[@]}" workspace.cpp policy.cpp driver.cpp -lcrypto -o originals/genesis_mind
stage activity 100 originals/genesis_mind --run admission_originals seed.txt originals/ --demo-zh
stage grade 40 python3 -B grade.py originals
