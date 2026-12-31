#!/bin/bash
set -eu
phase=$1
case "$phase" in B0) total=60; raw=originals_b0; pins=SOURCE_FREEZE_B0_SHA256;; B2) total=120; raw=originals_b2; pins=SOURCE_FREEZE_B2_SHA256;; *) exit 2;; esac
test -d "$raw"
export LC_ALL=C PYTHONDONTWRITEBYTECODE=1 TMPDIR="$PWD/$raw"
stage(){
 local name=$1 maxcpu=$2; shift 2
 local cap
 cap=$(python3 -B - "$raw" "$total" "$maxcpu" <<'PY'
from pathlib import Path
import sys
used=0.
for p in Path(sys.argv[1]).glob('*.time'):
 if p.name=='outer.time':continue
 f=dict(x.split('=',1) for x in p.read_text().splitlines()[-1].split());used+=float(f['user'])+float(f['sys'])
cap=min(int(sys.argv[3]),int(int(sys.argv[2])-used)-1);assert cap>0;print(cap)
PY
 )
 set +e
 CONTINUITY_STAGE_CPU="$cap" /usr/bin/time -f 'user=%U sys=%S elapsed=%e maxrss_kib=%M exit=%x' -o "$raw/$name.time" taskset -c 0 bash -c 'ulimit -v 524288; ulimit -t "$1"; ulimit -f 30720; ulimit -c 0; shift; exec "$@"' bounded "$cap" "$@" >"$raw/$name.stdout" 2>"$raw/$name.stderr"
 local rc=$?
 set -e
 printf '%s\t%s\n' "$name" "$rc" >> "$raw/stages.tsv"
 if [ "$(du -s -B1 . | cut -f1)" -ge 33030144 ]; then echo "ALLOCATION_GUARD: preserve and stop" >&2; return 125; fi
 return "$rc"
}
sha256sum -c "$pins" >"$raw/source_pins.stdout"
if [[ "$phase" == B0 ]]; then
 test "$(sha256sum ../learning_readiness_01/originals_b2/genesis_mind | cut -d' ' -f1)" = 5ff3322221579e96ebe3136b0565f0fc4927164532bdadac0a2908060dde7e50
 stage custody 10 cp -p --no-clobber ../learning_readiness_01/originals_b2/genesis_mind "$raw/genesis_mind"
 test "$(sha256sum "$raw/genesis_mind" | cut -d' ' -f1)" = 5ff3322221579e96ebe3136b0565f0fc4927164532bdadac0a2908060dde7e50
else
 common=(../individual.cpp ../checkpoint.cpp ../teaching.cpp ../nc18/curiosity.cpp ../nc19/autobio.cpp ../nc19/self_model.cpp ../nc20/activity.cpp ../../i1_evidence_belief/source.cpp ../../i1_evidence_belief/actor.cpp ../../i1_evidence_belief/nc16/inquiry.cpp ../nc31/controller.cpp ../nc32/controller.cpp ../nc32/checkpoint.cpp ../nc32/runtime.cpp ../nc32/main.cpp)
 stage compile 80 g++ -DGENESIS_BRIDGE_02 -std=c++17 -Wall -Wextra -Werror -O2 "${common[@]}" ../compose_01/compose.cpp ../compose_01/native_adapter.cpp ../bridge_02/experience.cpp ../bridge_02/codec.cpp -lcrypto -o "$raw/genesis_mind"
fi
stage activity 40 python3 -B experiment.py "$raw/genesis_mind" "$raw" "$phase"
if [[ "$phase" == B0 ]]; then
 stage grade 20 python3 -B grade.py "$raw" B0
else
 stage grade 20 python3 -B grade.py "$raw" B2 originals_b0
fi
