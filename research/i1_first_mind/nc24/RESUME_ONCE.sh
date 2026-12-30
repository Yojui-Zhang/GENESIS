#!/bin/bash
# Primary actual 01a2c7f6-4cd5-78e3-84df-549f0804f807:
# resume only unstarted stages, existing frozen binaries/baseline immutable.
set -eu
export LC_ALL=C PYTHONDONTWRITEBYTECODE=1
export TMPDIR="$PWD/resume_originals"
limit=869
test -d resume_originals
test ! -e resume_originals/resume_stages.tsv
test ! -e originals/shared_model
test ! -e originals/packets.tsv
test ! -e originals/boundary.stdout
test ! -e originals/grade.stdout
test ! -e resume_originals/shared_model
test ! -e resume_originals/packets.tsv
test ! -e resume_originals/boundary.stdout
test ! -e resume_originals/grade.stdout
sha256sum -c PARTIAL_RAW_SHA256 > resume_originals/partial_pins.stdout
sha256sum -c SOURCE_FREEZE_SHA256 > resume_originals/source_pins.stdout
sha256sum -c INPUT_FREEZE_SHA256 > resume_originals/input_pins.stdout
sha256sum -c QUALIFICATION_RAW_SHA256 > resume_originals/qualification_pins.stdout
python3 -B - <<'BUDGET' > resume_originals/resume_admission.json
from pathlib import Path
import json
r=Path('originals')
stages=('source_pins','input_pins','compile_baseline','compile_boundary','baseline')
assert (r/'stages.tsv').read_text().splitlines()==[s+'\t0' for s in stages]
assert (r/'exit').read_text().strip()=='125'
assert len((r/'baseline.stdout').read_text().splitlines())==128
def parse_stage(f):
    return dict(x.split('=',1) for x in f.read_text().strip().splitlines()[-1].split())
times=[parse_stage(r/(s+'.time')) for s in stages]  # explicit completed names only
total=sum(float(t['user'])+float(t['sys']) for t in times)
outer=parse_stage(r/'outer.time')
prior_cpu=float(outer['user'])+float(outer['sys']);prior_wall=float(outer['elapsed'])
assert total<=55 and abs(prior_cpu-30.76)<.001 and abs(prior_wall-30.80)<.001
print(json.dumps({'prior_completed_stages':list(stages),'completed_stage_cpu':total,'prior_outer_cpu':prior_cpu,'prior_outer_wall':prior_wall,'remaining_cpu':1800-prior_cpu,'remaining_wall':900-prior_wall,'model_unstarted':True,'no_recompile':True,'no_baseline_repeat':True}))
BUDGET
# Copy only the already committed tiny baseline stdout for the unchanged grader
# input layout; execute original committed binary, no compilation or re-fit.
cp --no-clobber originals/baseline.stdout resume_originals/baseline.stdout
cmp originals/baseline.stdout resume_originals/baseline.stdout
stage() {
 local name=$1; shift
 local remaining=$((limit-SECONDS))
 test "$remaining" -gt 0 || return 125
 set +e
 /usr/bin/time -f 'user=%U sys=%S elapsed=%e maxrss_kib=%M exit=%x' -o "resume_originals/$name.time" timeout "$remaining" "$@" >"resume_originals/$name.stdout" 2>"resume_originals/$name.stderr"
 local rc=$?
 set -e
 printf '%s\t%s\n' "$name" "$rc" >> resume_originals/resume_stages.tsv
 return "$rc"
}
# Independent model guard hard wall850 must complete before the remaining
# outer hard869, even if bookkeeping took longer than expected.
test "$SECONDS" -le 10 || exit 125
stage shared_prior python3 -B guard.py formal resume_originals/shared_model -- /home/es912/miniconda3/envs/sd_enhance/bin/python -B eval.py dev.tsv held.tsv contrast.tsv originals/baseline.stdout resume_originals/packets.tsv
stage boundary taskset -c 0 bash -c 'ulimit -v 524288; ulimit -t 18; ulimit -f 65536; ulimit -c 0; exec "$@"' native originals/nc24_boundary dev.tsv held.tsv contrast.tsv resume_originals/packets.tsv
stage grade taskset -c 0 bash -c 'ulimit -v 524288; ulimit -t 18; ulimit -f 65536; ulimit -c 0; exec "$@"' native python3 -B grade.py resume_originals
sha256sum -c PARTIAL_RAW_SHA256 > resume_originals/partial_pins_after.stdout
