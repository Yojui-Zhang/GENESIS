#!/usr/bin/env bash
# Whole E11 joint: one preflight, one prefix, waited transfer, one new suffix.
set -euo pipefail
[[ $# == 1 ]]
exec /usr/bin/taskset -c 0 /usr/bin/timeout --signal=TERM --kill-after=1s 24s /usr/bin/prlimit \
    --as=536870912:536870912 --fsize=524288:524288 --core=0:0 \
    -- /usr/bin/bash -s -- "$0" "$1" <<'E11_BATCH'
set -euo pipefail
set -o noclobber
umask 077
export LC_ALL=C
src=$(cd -- "$(dirname -- "$1")"/../../.. && pwd -P)
stage=research/rd01/lifecycle_restart
[[ -d $2 && ! -L $2 && -O $2 ]]
out=$(cd -- "$2" && pwd -P)
[[ $(stat -c '%a' "$out") == 700 ]]
case "$out/" in "$src/"*) exit 1;; esac
shopt -s nullglob dotglob
existing=("$out"/*)
[[ ${#existing[@]} == 0 ]]
runtime=/opt/codex/runtimes/codex-primary-runtime/dependencies/python
py=$runtime/bin/python3.12
[[ -x $py ]]
: > "$out/execution.txt"
note() { printf '%s %s\n' "$(date +%s%N)" "$*" >> "$out/execution.txt"; }
worker() {
    local role=$1
    shift
    local -a input=()
    if [[ $role == consumer ]]; then
        input=(--dir /input --ro-bind "$out/checkpoint.json" /input/checkpoint.json)
    fi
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
# Preserve at most cap bytes even on failure. A single extra byte signals
# overflow; the pipeline waits for the actual worker and collector to exit.
capture() {
    head -c "$1" || return 1
    [[ $(head -c 1 | wc -c) -eq 0 ]]
}
phase() {
    local role=$1 file=$2 cap=$3 bytes
    shift 3
    note "$role launch"
    set +e
    worker "$role" "$@" 2>&1 | capture "$cap" > "$out/$file"
    local codes=("${PIPESTATUS[@]}")
    set -e
    bytes=$(stat -c %s "$out/$file")
    note "$role wait_exit=${codes[0]} capture_exit=${codes[1]} bytes=$bytes"
    [[ ${codes[0]} == 0 && ${codes[1]} == 0 && $bytes -gt 0 && $bytes -le $cap ]]
    awk 'length($0)+1>8192 {exit 1}' "$out/$file"
}
phase preflight preflight.log 4096 --preflight
grep -Fxq 'PREFLIGHT ONLY; no project imports' "$out/preflight.log"
phase producer producer.log 81920 --produce
note 'extract start'
rc=0
digest=$(/usr/bin/prlimit --nproc=0:0 -- "$py" -I -B "$src/$stage/extract.py" "$out") || rc=$?
note "extract exit=$rc"
[[ $rc == 0 && $digest =~ ^[0-9a-f]{64}$ && $(stat -c '%a' "$out/checkpoint.json") == 400 ]]
note "transfer digest=$digest bytes=$(stat -c %s "$out/checkpoint.json")"
phase consumer consumer.log 49152 --consume "$digest"
grep -Fq '"result":"E11_NEW_SUFFIX_PENDING_EXTERNAL_AUDIT"' "$out/consumer.log"
p=$(stat -c %s "$out/producer.log"); c=$(stat -c %s "$out/consumer.log")
[[ $((p+c)) -le 131072 ]]
total=0
for f in "$out"/*; do
    [[ -f $f && ! -L $f ]]; total=$((total + $(stat -c %s "$f")))
done
[[ $total -le 917504 ]]
note "batch complete trace_bytes=$((p+c)) custody_bytes_before_final_line=$total"
[[ $(stat -c %s "$out/execution.txt") -le 4096 ]]
E11_BATCH
