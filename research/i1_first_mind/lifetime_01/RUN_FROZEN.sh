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
cap=min(int(sys.argv[1]),int(180-used)-1);assert cap>0;print(cap)
PY
 )
 set +e
 LIFETIME01_STAGE_CPU="$cap" /usr/bin/time -f 'user=%U sys=%S elapsed=%e maxrss_kib=%M exit=%x' -o "originals/$name.time" taskset -c 0 bash -c 'ulimit -v 524288; ulimit -t "$1"; ulimit -f 30720; ulimit -c 0; shift; exec "$@"' bounded "$cap" "$@" >"originals/$name.stdout" 2>"originals/$name.stderr"
 local rc=$?
 set -e
 printf '%s\t%s\n' "$name" "$rc" >> originals/stages.tsv
 if [ "$(du -s -B1 . | cut -f1)" -ge 33030144 ]; then echo "ALLOCATION_GUARD: preserve and stop" >&2; return 125; fi
 return "$rc"
}
sha256sum -c SOURCE_FREEZE_SHA256 >originals/source_pins.stdout
common=(../individual.cpp ../checkpoint.cpp ../teaching.cpp ../nc18/curiosity.cpp ../nc19/autobio.cpp ../nc19/self_model.cpp ../nc20/activity.cpp ../../i1_evidence_belief/source.cpp ../../i1_evidence_belief/actor.cpp ../../i1_evidence_belief/nc16/inquiry.cpp ../nc31/controller.cpp ../nc32/controller.cpp ../nc32/checkpoint.cpp ../nc32/runtime.cpp ../nc32/main.cpp)
stage compile 115 g++ -DGENESIS_BRIDGE_02 -std=c++17 -Wall -Wextra -Werror -O2 "${common[@]}" ../compose_01/compose.cpp ../compose_01/native_adapter.cpp ../bridge_02/experience.cpp ../bridge_02/codec.cpp -lcrypto -o originals/genesis_mind
stage activity 45 python3 -B experiment.py originals/genesis_mind originals
stage grade 25 python3 -B grade.py originals
