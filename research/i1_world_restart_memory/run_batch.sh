#!/usr/bin/env bash
# One externally deadline-capped host batch; workers themselves never launch processes.
# Use the exact command in RUN_COMMAND.md. Existing empty output directory only.
set -euo pipefail
set -o noclobber
umask 077
[[ $# == 1 ]]
src=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")"/../.. && pwd -P)
stage=research/i1_world_restart_memory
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
        -- "$py" -I -B "/src/$stage/run.py" "$@"
}
phase() {
    local role=$1
    local file=$2
    shift 2
    note "$role launch"
    local rc=0
    # Foreground, distinct bwrap launch; return only after actual child exits.
    worker "$role" "$@" > "$out/$file" 2>&1 || rc=$?
    note "$role wait_exit=$rc"
    return "$rc"
}
phase preflight preflight.log --preflight
[[ $(stat -c %s "$out/preflight.log") -le 4096 ]]
phase produce producer.log --produce
note "extract start (after produce wait_exit=0)"
rc=0
digest=$("$py" -I -B "$src/$stage/extract.py" "$out") || rc=$?
note "extract exit=$rc"
[[ $rc == 0 ]]
[[ $digest =~ ^[0-9a-f]{64}$ ]]
note "transfer digest=$digest bytes=$(stat -c %s "$out/checkpoint.json")"
phase consume consumer.log --consume "$digest"
total=0
for p in "$out"/*; do
    [[ -f $p && ! -L $p ]]
    total=$((total + $(stat -c %s "$p")))
done
[[ $total -lt 1572864 ]]
note "batch complete total_bytes_before_final_line=$total"
