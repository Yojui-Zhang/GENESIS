#!/usr/bin/env bash
# After freeze/authorization once: bash research/rd01/bounded_report_memory/run_batch.sh OUT
set -euo pipefail
[[ $# == 1 ]]
exec /usr/bin/timeout --signal=TERM --kill-after=1s 24s /usr/bin/prlimit \
  --fsize=524288:524288 --core=0:0 -- /usr/bin/bash -s -- "$0" "$1" <<'E21_BATCH'
set -euo pipefail
set -o noclobber
umask 077
src=$(cd -- "$(dirname -- "$1")"/../../.. && pwd -P)
stage=research/rd01/bounded_report_memory
[[ -d $2 && ! -L $2 && -O $2 ]]
out=$(cd -- "$2" && pwd -P)
case "$out/" in "$src/"*) echo "output must be outside repository" >&2; exit 1;; esac
# The RO bind contains only this sparse worktree. Reject stray files (including
# ignored archives, old logs, links, or a real .git directory) before bwrap.
[[ -f "$src/.git" && ! -L "$src/.git" ]]
declare -A allow=()
for f in .git genesis_lite/world/editor.html \
         "$stage"/{PREREG.md,FREEZE.md,STATIC_BUDGET.md,SOURCE_SHA256,run.py,run_batch.sh,joint_world.py,consumer.py,E14_PRIVATE.json,project_e14.py} \
         "$stage"/lineage/{E14_consumer.py,E14_joint_world.py,E14_SOURCE_SHA256} \
         "$stage"/world_source/W02-O/{FREEZE.md,SOURCE_SHA256.txt}; do allow[$f]=1; done
manifest="$src/$stage/world_source/W02-O/SOURCE_SHA256.txt"
[[ $(sha256sum "$manifest" | cut -d' ' -f1) == a2b92ca5b64b3431138978382bdc0ade0214926111fd0dd19012580e540162ef ]]
while read -r hash f; do
    case "$f" in
        research/rd02/*) f="$stage/world_source/${f#research/rd02/}" ;;
    esac
    allow[$f]=1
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
phase preflight preflight.log 4096 --preflight
grep -Fxq "PREFLIGHT ONLY; no project imports" "$out/preflight.log"
phase actual actual.log 131072 --run
grep -Fq '"result":"E21_CONFORMANCE_COMPLETE_PENDING_EXTERNAL_AUDIT"' "$out/actual.log"
total=0
for p in "$out"/*; do
    [[ -f $p && ! -L $p ]]
    total=$((total + $(stat -c %s "$p")))
done
[[ $total -le 917504 ]]
note "batch complete total_bytes_before_final_line=$total"
[[ $(stat -c %s "$out/execution.txt") -le 4096 ]]
E21_BATCH
