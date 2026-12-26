#!/usr/bin/env bash
# Once only after freeze and authorization, from repo root, private existing empty OUT:
# timeout -s KILL 25s prlimit --core=0:0 --fsize=524288:524288 -- \
#   bash research/rd01/cold/run_batch.sh "$OUT" "$ARCHIVE"
# Record independent outer status/time; preserve partial output and never retry.
set -euo pipefail
set -o noclobber
umask 077
[[ $# == 2 ]]
src=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")"/../../.. && pwd -P)
stage=research/rd01/cold
[[ -d $1 && ! -L $1 && -O $1 ]]
out=$(cd -- "$1" && pwd -P)
case "$out/" in "$src/"*) echo "output must be outside source" >&2; exit 1;; esac
shopt -s nullglob dotglob
existing=("$out"/*)
[[ ${#existing[@]} == 0 ]]
[[ -f $2 && ! -L $2 ]]
archive=$(realpath -- "$2")
case "$archive" in "$src/"*|"$out/"*) echo "archive must be outside source/output" >&2; exit 1;; esac
[[ ! -e "$src/research/rd01/mission/originals" ]]
[[ ! -e "$src/research/rd01/mission/study.py" ]]
[[ ! -e "$src/research/rd01/mission/RESULT.md" ]]
runtime=/opt/codex/runtimes/codex-primary-runtime/dependencies/python
py=$runtime/bin/python3.12
[[ -x $py ]]
: > "$out/execution.txt"
note() { printf '%s %s\n' "$(date +%s%N)" "$*" >> "$out/execution.txt"; }

worker() {
    local role=$1
    shift
    local -a input=()
    if [[ $role == consume ]]; then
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
phase() {
    local role=$1 file=$2 cap=$3 bytes
    shift 3
    note "$role launch"
    set +e
    worker "$role" "$@" 2>&1 | head -c "$((cap+1))" > "$out/$file"
    local codes=("${PIPESTATUS[@]}")
    set -e
    bytes=$(stat -c %s "$out/$file")
    note "$role wait_exit=${codes[0]} capture_exit=${codes[1]} bytes=$bytes"
    [[ ${codes[1]} == 0 && $bytes -gt 0 && $bytes -le $cap ]]
    return "${codes[0]}"
}

phase preflight preflight.log 8192 --preflight
grep -Fxq "PREFLIGHT ONLY; no project imports" "$out/preflight.log"
note "extract start (trusted historical source; no project)"
rc=0
digest=$("$py" -I -B "$src/$stage/extract.py" "$archive" "$out" </dev/null 2>"$out/extract.log") || rc=$?
note "extract wait_exit=$rc"
[[ $rc == 0 && $digest =~ ^[0-9a-f]{64}$ ]]
[[ $(stat -c %s "$out/extract.log") -le 4096 ]]
[[ $(stat -c %s "$out/checkpoint.json") -le 32768 ]]
[[ $(stat -c %s "$out/transfer.json") -le 4096 ]]
note "transfer digest=$digest bytes=$(stat -c %s "$out/checkpoint.json")"
phase consume actual.log 262144 --consume "$digest"
grep -Fq '"result":"SUFFIX_EXECUTED_PENDING_EXTERNAL_PARITY_AUDIT"' "$out/actual.log"
total=0
for p in "$out"/*; do
    [[ -f $p && ! -L $p ]]
    total=$((total + $(stat -c %s "$p")))
done
[[ $total -le 1044480 ]]
note "batch complete total_bytes_before_final_line=$total"
[[ $(stat -c %s "$out/execution.txt") -le 4096 ]]
