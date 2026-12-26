#!/usr/bin/env bash
# Required external single host deadline, once with fresh private OUT:
# taskset -c 0 timeout -s KILL 25s prlimit --core=0:0 --fsize=524288:524288 -- \
#   bash research/rd01/withdrawal/run_batch.sh "$OUT"
# Central records outer status/time and counts even on incomplete failure.
set -euo pipefail
set -o noclobber
umask 077
[[ $# == 1 ]]
src=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")"/../../.. && pwd -P)
stage=research/rd01/withdrawal
[[ -d $1 && ! -L $1 && -O $1 ]]
out=$(cd -- "$1" && pwd -P)
case "$out/" in "$src/"*) echo "output must be outside repository" >&2; exit 1;; esac
shopt -s nullglob dotglob
existing=("$out"/*)
[[ ${#existing[@]} == 0 ]]
runtime=/opt/codex/runtimes/codex-primary-runtime/dependencies/python
py=$runtime/bin/python3.12
[[ -x $py ]]
: > "$out/execution.txt"
note() { printf '%s %s\n' "$(date +%s%N)" "$*" >> "$out/execution.txt"; }
worker() {
    bwrap --unshare-pid --die-with-parent --clearenv \
        --ro-bind /usr /usr --symlink usr/lib /lib --symlink usr/lib64 /lib64 \
        --ro-bind /etc/ld.so.cache /etc/ld.so.cache --ro-bind "$runtime" "$runtime" \
        --ro-bind "$src" /src --dev /dev --proc /proc --chdir /src \
        --setenv OPENBLAS_NUM_THREADS 1 --setenv OMP_NUM_THREADS 1 \
        --setenv MKL_NUM_THREADS 1 --setenv NUMEXPR_NUM_THREADS 1 \
        /usr/bin/taskset -c 0 /usr/bin/prlimit \
        --as=536870912:536870912 --nproc=0:0 --core=0:0 --fsize=524288:524288 \
        -- "$py" -I -B "/src/$stage/run.py" "$@" </dev/null
}
phase() {
    local role=$1 file=$2 cap=$3 bytes
    shift 3
    note "$role launch"
    set +e
    worker "$@" 2>&1 | head -c "$((cap+1))" > "$out/$file"
    local codes=("${PIPESTATUS[@]}")
    set -e
    bytes=$(stat -c %s "$out/$file")
    note "$role wait_exit=${codes[0]} capture_exit=${codes[1]} bytes=$bytes"
    [[ ${codes[1]} == 0 && $bytes -gt 0 && $bytes -le $cap ]]
    return "${codes[0]}"
}
phase preflight preflight.log 8192 --preflight
grep -Fxq "PREFLIGHT ONLY; no project imports" "$out/preflight.log"
phase actual actual.log 262144 --run
grep -Fq '"result":"FUNCTIONAL_OOD_WITHDRAWAL_ONLY_NO_STRATEGY_ADOPTION"' "$out/actual.log"
note "batch complete"
[[ $(stat -c %s "$out/execution.txt") -le 4096 ]]
wc -c -- "$out/preflight.log" "$out/actual.log" "$out/execution.txt"
