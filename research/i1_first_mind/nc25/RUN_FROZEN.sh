#!/bin/bash
set -eu
export LC_ALL=C PYTHONDONTWRITEBYTECODE=1
export TMPDIR="$PWD/originals"
stage() {
 local name=$1; shift
 set +e
 /usr/bin/time -f 'user=%U sys=%S elapsed=%e maxrss_kib=%M exit=%x' -o "originals/$name.time" "$@" >"originals/$name.stdout" 2>"originals/$name.stderr"
 local rc=$?
 set -e
 printf '%s\t%s\n' "$name" "$rc" >>originals/stages.tsv
 return "$rc"
}
native() {
 local name=$1; shift
 stage "$name" taskset -c 0 bash -c 'ulimit -v 524288; ulimit -t 25; ulimit -f 65536; ulimit -c 0; exec "$@"' native "$@"
}
sha256sum -c SOURCE_FREEZE_SHA256 >originals/source_pins.stdout
sha256sum -c INPUT_FREEZE_SHA256 >originals/input_pins.stdout
sha256sum -c PREFLIGHT_RAW_SHA256 >originals/preflight_pins.stdout
sha256sum -c QUAL_RAW_SHA256 >originals/qualification_pins.stdout
python3 -B - <<'BUDGET' > originals/formal_admission.json
from pathlib import Path
import json
qual=json.loads(Path('QUAL_COST_DECISION.json').read_text());assert qual['status']=='CONTEXTUAL_COST_ELIGIBLE'
p=Path('preflight_originals')
assert (p/'stages.tsv').read_text().splitlines()==[n+'\t0' for n in ('compile_eval','compile_boundary','contract')]
assert (p/'exit').read_text().strip()=='0'
def parse(n):return dict(x.split('=',1) for x in (p/(n+'.time')).read_text().splitlines()[-1].split())
outer=parse('outer');cpu=float(outer['user'])+float(outer['sys']);wall=float(outer['elapsed'])
assert cpu<=65 and wall<=75
print(json.dumps({'native_preflight_cpu':cpu,'native_preflight_wall':wall,'model_cpu_cap':720,'model_wall_cap':480,'post_native_cpu_cap_each':25,'remaining_total_cpu':900-cpu,'remaining_total_wall':600-wall,'qualification_cost_eligible':True,'no_recompile':True}))
BUDGET
mkdir originals/representation
stage extract python3 -B guard.py formal originals/shared_model -- /home/es912/miniconda3/envs/sd_enhance/bin/python -B extract.py phrases.tsv originals/representation/representations.tsv originals/representation/vectors_f32le.bin
native eval preflight_originals/nc25_eval dev.tsv held.tsv contrast.tsv phrases.tsv originals/representation
native boundary preflight_originals/nc25_boundary dev.tsv held.tsv contrast.tsv phrases.tsv originals/representation
native grade python3 -B grade.py originals
