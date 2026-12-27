#!/usr/bin/env bash
# After freeze/authorization once: bash research/rd01/segmented_headless_session/run_batch.sh OUT
set -euo pipefail
[[ $# == 1 ]]
exec /usr/bin/timeout --signal=TERM --kill-after=1s 24s /usr/bin/prlimit \
  --fsize=524288:524288 --core=0:0 -- /usr/bin/bash -s -- "$0" "$1" <<'E30_BATCH'
set -euo pipefail
set -o noclobber
umask 077
src=$(cd -- "$(dirname -- "$1")"/../../.. && pwd -P)
stage=research/rd01/segmented_headless_session
[[ -d $2 && ! -L $2 && -O $2 ]]
out=$(cd -- "$2" && pwd -P)
case "$out/" in "$src/"*) echo "output must be outside repository" >&2; exit 1;; esac
# The RO bind contains only this sparse worktree. Reject stray files (including
# ignored archives, old logs, links, or a real .git directory) before bwrap.
[[ -f "$src/.git" && ! -L "$src/.git" ]]
declare -A allow=()
for f in .git genesis_lite/world/editor.html \
         "$stage"/{PREREG.md,FREEZE.md,STATIC_BUDGET.md,SOURCE_SHA256,run.py,run_batch.sh,session_segments.py} \
         research/i1_headless_session/session.py research/i1_shared_individual_loop/shared_loop.py research/i1_local_encounter_loop/encounter.py \
         research/i1_cloud_integration_review/{run_passive_check.py,passive_range.py}; do allow[$f]=1; done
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
    local role=$1 file=$2 cap=$3 expected_exit=$4 bytes
    shift 4
    note "$role launch"
    set +e
    worker "$@" 2>&1 | head -c "$((cap+1))" > "$out/$file"
    local codes=("${PIPESTATUS[@]}")
    set -e
    bytes=$(stat -c %s "$out/$file")
    note "$role wait_exit=${codes[0]} capture_exit=${codes[1]} bytes=$bytes"
    [[ ${codes[1]} == 0 && $bytes -gt 0 && $bytes -le $cap ]]
    [[ ${codes[0]} == "$expected_exit" ]]
}
phase preflight preflight.log 4096 0 --preflight
grep -Fxq "PREFLIGHT ONLY; no project imports" "$out/preflight.log"
phase invalid_cli invalid_cli.log 4096 2 --a-goal-q64 0 --b-final-q64 4 --ticks 3 --chunks 1,1
grep -Fxq "INVALID CLI; no project imports" "$out/invalid_cli.log"
phase actual actual.log 131072 0 --a-goal-q64 0 --b-final-q64 4 --ticks 3 --chunks 2,1
grep -Fq '"result":"E30_SEGMENTED_SESSION_COMPLETE_PENDING_EXTERNAL_AUDIT"' "$out/actual.log"
total=0
for p in "$out"/*; do
    [[ -f $p && ! -L $p ]]
    total=$((total + $(stat -c %s "$p")))
done
[[ $total -le 917504 ]]
note "batch complete total_bytes_before_final_line=$total"
[[ $(stat -c %s "$out/execution.txt") -le 4096 ]]
E30_BATCH
