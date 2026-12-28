#!/usr/bin/env bash
# One fresh E111 consumer only after exact freeze and actual caller issuance:
# bash research/rd01/selectable_world_access/run_batch.sh OUT CHECKPOINT SHA COMMAND SHA
set -euo pipefail
[[ $# == 5 ]]
exec /usr/bin/taskset -c 0 /usr/bin/timeout --signal=TERM --kill-after=1s 24s /usr/bin/prlimit \
  --as=536870912:536870912 --fsize=524288:524288 --core=0:0 \
  -- /usr/bin/bash -s -- "$0" "$@" <<'E111_BATCH'
set -euo pipefail
set -o noclobber
umask 077
export LC_ALL=C
src=$(cd -- "$(dirname -- "$1")"/../../.. && pwd -P)
stage=research/rd01/selectable_world_access
[[ -d $2 && ! -L $2 && -O $2 ]]
out=$(cd -- "$2" && pwd -P)
[[ $(stat -c '%a' "$out") == 700 ]]
case "$out/" in "$src/"*) exit 1;; esac
[[ -f "$src/.git" && ! -L "$src/.git" ]]
declare -A allow=()
for f in .git genesis_lite/world/editor.html \
         "$stage"/{PREREG.md,SOURCE_ADMISSION.md,STATIC_BUDGET.md,SOURCE_SHA256,run.py,run_batch.sh,experiment.py,access_contract.py,checkpoint_contract.py,native_variant.py} \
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
[[ -f $3 && ! -L $3 && -O $3 && $(stat -c '%a' "$3") == 400 && $(stat -c %s "$3") == 12483 ]]
[[ -f $5 && ! -L $5 && -O $5 && $(stat -c '%a' "$5") == 400 && $(stat -c %s "$5") -le 2048 ]]
[[ $4 == 2885b233d15dcf16123362410c588ec937e88211496ffbf05ae224d3bdba815f && $6 =~ ^[0-9a-f]{64}$ ]]
ck=$(realpath -- "$3"); cmd=$(realpath -- "$5")
[[ $ck != "$cmd" ]]
for data in "$ck" "$cmd"; do
    case "$data" in "$src/"*|"$out/"*) exit 1;; esac
done
[[ $(sha256sum -- "$ck" | cut -d' ' -f1) == "$4" && $(sha256sum -- "$cmd" | cut -d' ' -f1) == "$6" ]]
want=$4; command_want=$6
input=(--dir /input --ro-bind "$ck" /input/checkpoint.json --ro-bind "$cmd" /input/command.json)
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
note "verified checkpoint=$want command=$command_want"
phase preflight preflight.log 4096 --preflight "$want" "$command_want"
grep -Fxq "PREFLIGHT ONLY; no project imports" "$out/preflight.log"
grep -Fq '"kind":"DETACHED_CONTRACT_ONLY"' "$out/preflight.log"
phase actual actual.log 220000 --run "$want" "$command_want"
grep -Fq '"result":"E111_SELECTABLE_WORLD_ACCESS_RESULT_PENDING_EXTERNAL_AUDIT"' "$out/actual.log"
total=0
for p in "$out"/*; do
    [[ -f $p && ! -L $p ]]
    total=$((total + $(stat -c %s "$p")))
done
[[ $total -le 917504 && $(du -B1 -s -- "$out" | cut -f1) -le 917504 ]]
note "consumer batch complete custody_bytes_before_final_line=$total"
[[ $(stat -c %s "$out/execution.txt") -le 4096 ]]
E111_BATCH
