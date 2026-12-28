#!/usr/bin/env bash
# After freeze/authorization once: bash research/rd01/deadline_local_recheck/run_batch.sh OUT
set -euo pipefail
[[ $# == 1 ]]
exec /usr/bin/timeout --signal=TERM --kill-after=1s 24s /usr/bin/prlimit \
  --fsize=524288:524288 --core=0:0 -- /usr/bin/bash -s -- "$0" "$1" <<'E123_BATCH'
set -euo pipefail
set -o noclobber
umask 077
src=$(cd -- "$(dirname -- "$1")"/../../.. && pwd -P)
stage=research/rd01/deadline_local_recheck
[[ -d $2 && ! -L $2 && -O $2 ]]
out=$(cd -- "$2" && pwd -P)
[[ $(stat -c '%a' "$out") == 700 ]]
case "$out/" in "$src/"*) echo "output must be outside repository" >&2; exit 1;; esac
# The RO bind contains only this sparse worktree. Reject stray files (including
# ignored archives, old logs, links, or a real .git directory) before bwrap.
[[ -f "$src/.git" && ! -L "$src/.git" ]]
declare -A allow=()
for f in .git genesis_lite/world/editor.html \
         "$stage"/{PREREG.md,SOURCE_ADMISSION.md,STATIC_BUDGET.md,SOURCE_SHA256,run.py,run_batch.sh,experiment.py} \
         research/i1_cloud_integration_review/run_passive_check.py; do allow[$f]=1; done
manifest="$src/$stage/SOURCE_SHA256"
while read -r hash f; do
    # Final frozen manifest paths are data, not a license to bind other stages.
    [[ "$hash" =~ ^[0-9a-f]{64}$ && "$f" != *..* && "$f" != /* ]]
    if [[ $f == genesis_lite/*.py ]]; then
        allow[$f]=1
    else
        [[ ${allow[$f]:-} == 1 ]]
    fi
done < "$manifest"
shopt -s nullglob dotglob globstar
for path in "$src"/**/*; do
    [[ ! -L $path ]]
    [[ -d $path ]] && continue
    key=${path#"$src"/}
    [[ -f $path && ${allow[$key]:-} == 1 ]] || { echo "unregistered worktree entry" >&2; exit 1; }
done
existing=("$out"/*)
[[ ${#existing[@]} == 0 ]]
root=$out
runtime=/opt/codex/runtimes/codex-primary-runtime/dependencies/python
py=$runtime/bin/python3.12
[[ -x $py ]]
freeze=$(git -C "$src" rev-parse HEAD)
[[ $freeze =~ ^[0-9a-f]{40}$ ]]
source=$(sha256sum "$manifest" | cut -d' ' -f1)
[[ $source =~ ^[0-9a-f]{64}$ ]]
# Worst complete role allocation: 450560 capture +4096 preflight
# +4096 lifecycle +4096 directory, plus host final shared allowance.
role_bound=462848
shared_bound=65536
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
capture() {
    head -c "$1" || return 1
    [[ $(head -c 1 | wc -c) -eq 0 ]]
}
phase() {
    local role=$1 file=$2 cap=$3 expected_exit=$4 bytes digest
    shift 4
    note "$role launch"
    set +e
    worker "$@" 2>&1 | capture "$cap" > "$out/$file"
    local codes=("${PIPESTATUS[@]}")
    set -e
    bytes=$(stat -c %s "$out/$file")
    digest=$(sha256sum "$out/$file" | cut -d' ' -f1)
    note "$role wait_exit=${codes[0]} capture_exit=${codes[1]} bytes=$bytes sha256=$digest"
    [[ ${codes[1]} == 0 && $bytes -gt 0 && $bytes -le $cap ]]
    [[ ${codes[0]} == "$expected_exit" ]]
    awk 'length($0)+1>8192 {exit 1}' "$out/$file"
}
# Both roles share this one outer 24+1-second timeout; no each-arm
# additional timeout, no runtime input/output mounts or inherited state.
for arm in C W; do
    remaining=0;[[ $arm != C ]] || remaining=1
    allocation=$(du -B1 -s -- "$root" | cut -f1)
    logical=$(du --apparent-size -B1 -s -- "$root" | cut -f1)
    [[ $((allocation+(remaining+1)*role_bound+shared_bound)) -le 1048576 ]]
    [[ $((logical+(remaining+1)*role_bound+shared_bound)) -le 1048576 ]]
    out="$root/$arm"
    mkdir -m700 -- "$out"
    : > "$out/execution.txt"
    note "role=$arm freeze=$freeze source=$source"
    phase preflight preflight.log 4096 0 --preflight "$arm"
    grep -Fxq "PREFLIGHT ONLY; no project imports" "$out/preflight.log"
    phase actual actual.log 450000 0 --run "$arm"
    # A real coherent terminal is a valid negative outcome (expected
    # exit0), but any guard/capture/worker/hash/summary failure aborts
    # the entire outer batch before another arm and is never retried.
    grep -F '"result":"E123_DEADLINE_LOCAL_RECHECK_RESULT_PENDING_EXTERNAL_AUDIT"' "$out/actual.log" | grep -F '"arm":"'"$arm"'"' | grep -Fq '"coherent_prefix":true'
    total=0
    for p in "$out"/*; do
        [[ -f $p && ! -L $p ]]
        total=$((total + $(stat -c %s "$p")))
    done
    note "$arm complete total_bytes_before_final_line=$total"
    [[ $(stat -c %s "$out/execution.txt") -le 4096 ]]
    [[ $total -le $role_bound && $(du -B1 -s -- "$out" | cut -f1) -le $role_bound ]]
    allocation=$(du -B1 -s -- "$root" | cut -f1)
    logical=$(du --apparent-size -B1 -s -- "$root" | cut -f1)
    [[ $((allocation+remaining*role_bound+shared_bound)) -le 1048576 ]]
    [[ $((logical+remaining*role_bound+shared_bound)) -le 1048576 ]]
done
E123_BATCH
