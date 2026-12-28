#!/usr/bin/env bash
# E108 one role only, on exclusive pristine source/out paths:
# bash research/rd01/cross_owner_pending_cold/run_batch.sh producer OUT
# after external producer audit+remote backup, new pristine freeze worktree:
# bash research/rd01/cross_owner_pending_cold/run_batch.sh consumer OUT CHECKPOINT SHA
set -euo pipefail
[[ ( $# == 2 && $1 == producer ) || ( $# == 4 && $1 == consumer ) ]]
exec /usr/bin/taskset -c 0 /usr/bin/timeout --signal=TERM --kill-after=1s 24s /usr/bin/prlimit \
  --as=536870912:536870912 --fsize=524288:524288 --core=0:0 \
  -- /usr/bin/bash -s -- "$0" "$@" <<'E108_BATCH'
set -euo pipefail
set -o noclobber
umask 077
export LC_ALL=C
src=$(cd -- "$(dirname -- "$1")"/../../.. && pwd -P)
stage=research/rd01/cross_owner_pending_cold
role=$2
[[ -d $3 && ! -L $3 && -O $3 ]]
out=$(cd -- "$3" && pwd -P)
[[ $(stat -c '%a' "$out") == 700 ]]
case "$out/" in "$src/"*) exit 1;; esac
[[ -f "$src/.git" && ! -L "$src/.git" ]]
declare -A allow=()
for f in .git genesis_lite/world/editor.html \
         "$stage"/{PREREG.md,SOURCE_ADMISSION.md,STATIC_BUDGET.md,SOURCE_SHA256,run.py,run_batch.sh,experiment.py,extract.py,checkpoint_contract.py,e107_native.py,REFERENCE_PREFIX_SHA256} \
         research/i1_cloud_integration_review/run_passive_check.py; do allow[$f]=1; done
while read -r hash f; do
    [[ "$hash" =~ ^[0-9a-f]{64}$ && "$f" != *..* && "$f" != /* ]]
    if [[ $f == genesis_lite/*.py ]]; then
        allow[$f]=1
    else
        [[ ${allow[$f]:-} == 1 ]]
    fi
done < "$src/$stage/SOURCE_SHA256"
shopt -s nullglob dotglob globstar
for path in "$src"/**/*; do
    [[ ! -L $path ]]
    [[ -d $path ]] && continue
    key=${path#"$src"/}
    [[ -f $path && ${allow[$key]:-} == 1 ]] || { echo "unregistered worktree entry" >&2; exit 1; }
done
existing=("$out"/*)
[[ ${#existing[@]} == 0 ]]
runtime=/opt/codex/runtimes/codex-primary-runtime/dependencies/python
py=$runtime/bin/python3.12
[[ -x $py ]]
input=()
want=""
if [[ $role == consumer ]]; then
    [[ -f $4 && ! -L $4 && -O $4 && $(stat -c '%a' "$4") == 400 && $(stat -c %s "$4") -le 16384 ]]
    [[ $5 =~ ^[0-9a-f]{64}$ ]]
    ck=$(realpath -- "$4")
    case "$ck" in "$src/"*|"$out/"*) exit 1;; esac
    [[ $(sha256sum -- "$ck" | cut -d' ' -f1) == "$5" ]]
    want=$5
    input=(--dir /input --ro-bind "$ck" /input/checkpoint.json)
fi
: > "$out/execution.txt"
note() { printf '%s %s\n' "$(date +%s%N)" "$*" >> "$out/execution.txt"; }
worker() {
    bwrap --unshare-pid --die-with-parent --clearenv \
        --ro-bind /usr /usr --symlink usr/lib /lib --symlink usr/lib64 /lib64 \
        --ro-bind /etc/ld.so.cache /etc/ld.so.cache --ro-bind "$runtime" "$runtime" \
        --ro-bind "$src" /src --dev /dev --proc /proc --chdir /src \
        --setenv OPENBLAS_NUM_THREADS 1 --setenv OMP_NUM_THREADS 1 \
        --setenv MKL_NUM_THREADS 1 --setenv NUMEXPR_NUM_THREADS 1 \
        "${input[@]}" /usr/bin/taskset -c 0 /usr/bin/prlimit \
        --as=536870912:536870912 --nproc=0:0 --core=0:0 --fsize=524288:524288 \
        -- "$py" -I -B "/src/$stage/run.py" "$@" </dev/null
}
capture() {
    head -c "$1" || return 1
    [[ $(head -c 1 | wc -c) -eq 0 ]]
}
phase() {
    local label=$1 file=$2 cap=$3 bytes
    shift 3
    note "$label launch"
    set +e
    worker "$@" 2>&1 | capture "$cap" > "$out/$file"
    local codes=("${PIPESTATUS[@]}")
    set -e
    bytes=$(stat -c %s "$out/$file")
    note "$label wait_exit=${codes[0]} capture_exit=${codes[1]} bytes=$bytes"
    [[ ${codes[1]} == 0 && $bytes -gt 0 && $bytes -le $cap && ${codes[0]} == 0 ]]
    awk 'length($0)+1>8192 {exit 1}' "$out/$file"
}
if [[ $role == producer ]]; then
    phase preflight preflight.log 4096 --preflight-producer
    grep -Fxq "PREFLIGHT ONLY; no project imports" "$out/preflight.log"
    phase producer producer.log 300000 --produce
    grep -Fq '"result":"E108_PRODUCER_COMPLETE_PENDING_AUDIT"' "$out/producer.log"
    note 'extract start'
    rc=0
    digest=$(/usr/bin/prlimit --nproc=0:0 -- "$py" -I -B "$src/$stage/extract.py" "$out") || rc=$?
    note "extract exit=$rc"
    [[ $rc == 0 && $digest =~ ^[0-9a-f]{64}$ && $(stat -c '%a' "$out/checkpoint.json") == 400 ]]
    note "transfer digest=$digest bytes=$(stat -c %s "$out/checkpoint.json")"
else
    note "verified consumer input digest=$want"
    phase preflight preflight.log 4096 --preflight-consumer "$want"
    grep -Fxq "PREFLIGHT ONLY; no project imports" "$out/preflight.log"
    phase consumer consumer.log 220000 --consume "$want"
    grep -Fq '"result":"E108_CONSUMER_COMPLETE_PENDING_AUDIT"' "$out/consumer.log"
fi
total=0
for p in "$out"/*; do
    [[ -f $p && ! -L $p ]]
    total=$((total + $(stat -c %s "$p")))
done
[[ $total -le 917504 && $(du -B1 -s -- "$out" | cut -f1) -le 917504 ]]
note "$role batch complete custody_bytes_before_final_line=$total"
[[ $(stat -c %s "$out/execution.txt") -le 4096 ]]
E108_BATCH
