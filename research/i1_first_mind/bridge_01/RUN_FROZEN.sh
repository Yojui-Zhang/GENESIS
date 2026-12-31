#!/bin/bash
set -eu
export LC_ALL=C PYTHONDONTWRITEBYTECODE=1 TMPDIR="$PWD/originals"
stage(){
 local name=$1 maxcpu=$2; shift 2
 local cap
 cap=$(python3 -B - "$maxcpu" <<'PY'
from pathlib import Path
import sys
used=0.
for p in Path('originals').glob('*.time'):
 if p.name=='outer.time':continue
 f=dict(x.split('=',1) for x in p.read_text().splitlines()[-1].split());used+=float(f['user'])+float(f['sys'])
cap=min(int(sys.argv[1]),int(120-used)-1);assert cap>0;print(cap)
PY
 )
 set +e
 /usr/bin/time -f 'user=%U sys=%S elapsed=%e maxrss_kib=%M exit=%x' -o "originals/$name.time" taskset -c 0 bash -c 'ulimit -v 524288; ulimit -t "$1"; ulimit -f 15360; ulimit -c 0; shift; exec "$@"' bounded "$cap" "$@" >"originals/$name.stdout" 2>"originals/$name.stderr"
 local rc=$?
 set -e
 printf '%s\t%s\n' "$name" "$rc" >> originals/stages.tsv
 if [ "$(du -s -B1 . | cut -f1)" -ge 16515072 ]; then echo "ALLOCATION_GUARD: preserve and stop" >&2; return 125; fi
 return "$rc"
}
sha256sum -c SOURCE_FREEZE_SHA256 > originals/source_pins.stdout
common=(../individual.cpp ../checkpoint.cpp ../teaching.cpp ../nc18/curiosity.cpp ../nc19/autobio.cpp ../nc19/self_model.cpp ../nc20/activity.cpp ../../i1_evidence_belief/source.cpp ../../i1_evidence_belief/actor.cpp ../../i1_evidence_belief/nc16/inquiry.cpp ../nc31/controller.cpp ../nc32/controller.cpp)
stage compile 80 g++ -std=c++17 -Wall -Wextra -Werror -O2 "${common[@]}" ../compose_01/native_adapter.cpp setup.cpp experiment.cpp -lcrypto -o originals/genesis_bridge
stage activity 30 originals/genesis_bridge
stage grade 20 python3 -B grade.py originals
