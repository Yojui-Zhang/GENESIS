#!/usr/bin/env bash
# After freeze/authorization once: bash research/rd01/evidence/run_batch.sh OUT ARCHIVE
set -euo pipefail
[[ $# == 2 ]]
exec /usr/bin/timeout --signal=TERM --kill-after=1s 24s /usr/bin/prlimit \
  --fsize=524288:524288 --core=0:0 -- /usr/bin/bash -s -- "$0" "$1" "$2" <<'E01_BATCH'
set -euo pipefail
set -o noclobber
umask 077
src=$(cd -- "$(dirname -- "$1")"/../../.. && pwd -P)
stage=research/rd01/evidence
[[ -d $2 && ! -L $2 && -O $2 && -f $3 && ! -L $3 ]]
out=$(cd -- "$2" && pwd -P)
archive=$(realpath -- "$3")
case "$out/" in "$src/"*) echo "output must be outside source" >&2; exit 1;; esac
case "$archive" in "$src/"*|"$out/"*) echo "archive must be outside source/output" >&2; exit 1;; esac
[[ ! -e "$src/research/rd02/W02-A/originals" ]]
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
    if [[ $role == consume ]]; then
        input=(--dir /input --ro-bind "$out/projection.json" /input/projection.json)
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

phase preflight preflight.log 4096 --preflight
grep -Fxq "PREFLIGHT ONLY; no project imports" "$out/preflight.log"
note "extract start (trusted archive; no project or physics)"
rc=0
digest=$(/usr/bin/taskset -c 0 /usr/bin/prlimit --as=536870912:536870912 -- \
    "$py" -I -B "$src/$stage/extract.py" "$archive" "$out" </dev/null 2>"$out/extract.log") || rc=$?
note "extract wait_exit=$rc"
[[ $rc == 0 && $digest =~ ^[0-9a-f]{64}$ ]]
[[ $(stat -c %s "$out/extract.log") -le 4096 ]]
[[ $(stat -c %s "$out/projection.json") -le 262144 ]]
[[ $(stat -c %s "$out/transfer.json") -le 4096 ]]
note "transfer digest=$digest bytes=$(stat -c %s "$out/projection.json")"
phase consume actual.log 393216 --consume "$digest"
grep -Fq '"result":"E01_SCOPED_EXPERIENCE_ONLY_NO_STRATEGY_ADOPTION"' "$out/actual.log"
total=0
for p in "$out"/*; do
    [[ -f $p && ! -L $p ]]
    total=$((total + $(stat -c %s "$p")))
done
# Leave more than the externally captured receipts' small fixed budget.
[[ $total -le 917504 ]]
note "batch complete total_bytes_before_final_line=$total"
[[ $(stat -c %s "$out/execution.txt") -le 4096 ]]
E01_BATCH
