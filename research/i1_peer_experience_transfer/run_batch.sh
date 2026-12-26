#!/usr/bin/env bash
# Both workers foreground and externally capped by a single host deadline.
set -euo pipefail
set -o noclobber
umask 077
[[ $# == 1 ]]
src=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")"/../.. && pwd -P)
stage=research/i1_peer_experience_transfer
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
        -- "$py" -I -B "/src/$stage/run.py" "$@"
}
phase() {
    local role=$1 file=$2
    shift 2
    note "$role launch"
    local rc=0
    worker "$@" > "$out/$file" 2>&1 || rc=$?
    note "$role wait_exit=$rc"
    return "$rc"
}
phase preflight preflight.log --preflight
[[ $(stat -c %s "$out/preflight.log") -le 4096 ]]
phase actual actual.log --run
[[ $(stat -c %s "$out/actual.log") -le 524288 ]]
note "batch complete"
