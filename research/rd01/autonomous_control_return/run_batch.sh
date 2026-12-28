#!/usr/bin/env bash
# bash run_batch.sh init OUT FREEZE REMAINING_WHOLE_SECONDS
# bash run_batch.sh {child|end} OUT FREEZE REMAINING_WHOLE_SECONDS CP SHA COMMAND SHA
set -euo pipefail
[[ ( $# == 4 && $1 == init ) || ( $# == 8 && ( $1 == child || $1 == end ) ) ]]
[[ $4 =~ ^([1-9]|1[0-9]|2[0-5])$ && $4 -ge 3 ]]
# Reserve one second kill and one second host/extraction overhead; root tracks
# monotonic active intervals externally, never adds a new role on overrun.
term=$(( $4 - 2 )); [[ $term -le 24 ]]
out=$(realpath -- "$2")
[[ -d $out && ! -L $2 && -O $out && $(stat -c '%a' "$out") == 700 ]]
[[ ! -e "$out/lifecycle.txt" && ! -L "$out/lifecycle.txt" ]]
umask 077
(set -o noclobber; : > "$out/lifecycle.txt")
# Retain the full lifecycle stream if within its admitted prefix; any
# overflow is an explicit resource censor, never a truncated success.
capture_lifecycle() {
    head -c 3584 || return 2
    [[ $(head -c 1 | wc -c) -eq 0 ]] || return 1
}
set +e
{
printf '%s outer launch remaining=%s\n' "$(date +%s%N)" "$4"
/usr/bin/taskset -c 0 /usr/bin/timeout --signal=TERM --kill-after=1s "${term}s" /usr/bin/prlimit \
  --as=536870912:536870912 --fsize=524288:524288 --core=0:0 \
  -- /usr/bin/bash -s -- "$0" "$@" <<'E119_BATCH'
set -euo pipefail
set -o noclobber
umask 077
export LC_ALL=C
src=$(cd -- "$(dirname -- "$1")"/../../.. && pwd -P)
stage=research/rd01/autonomous_control_return
role=$2
[[ -d $3 && ! -L $3 && -O $3 ]]
out=$(cd -- "$3" && pwd -P)
[[ $(stat -c '%a' "$out") == 700 ]]
case "$out/" in "$src/"*) exit 1;; esac
[[ -f "$src/.git" && ! -L "$src/.git" ]]
declare -A allow=()
for f in .git genesis_lite/world/editor.html \
         "$stage"/{PREREG.md,SOURCE_ADMISSION.md,STATIC_BUDGET.md,PAPER_REVIEW.md,SOURCE_SHA256,run.py,run_batch.sh,experiment.py,extract.py,contract.py,native_variant.py} \
         research/i1_cloud_integration_review/run_passive_check.py; do allow[$f]=1; done
while read -r hash f; do
    [[ "$hash" =~ ^[0-9a-f]{64}$ && "$f" != *..* && "$f" != /* ]]
    if [[ $f == genesis_lite/*.py ]]; then
        allow[$f]=1
    else
        [[ ${allow[$f]:-} == 1 ]]
    fi
done < "$src/$stage/SOURCE_SHA256"
manifest="$src/$stage/SOURCE_SHA256"
shopt -s nullglob dotglob globstar
for path in "$src"/**/*; do
    [[ ! -L $path ]]
    [[ -d $path ]] && continue
    key=${path#"$src"/}
    [[ -f $path && ${allow[$key]:-} == 1 ]] || { echo "unregistered worktree entry" >&2; exit 1; }
done
existing=("$out"/*)
if [[ $role == init ]]; then
    [[ ${#existing[@]} == 1 && -f "$out/lifecycle.txt" ]]
else
    [[ ${#existing[@]} == 3 && -f "$out/lifecycle.txt" && -f "$out/command.json" && -f "$out/issuance.json" ]]
    [[ ! -L "$out/issuance.json" && $(stat -c %s "$out/issuance.json") -le 4096 ]]
fi
runtime=/opt/codex/runtimes/codex-primary-runtime/dependencies/python
py=$runtime/bin/python3.12
[[ -x $py ]]
freeze=$4
[[ $freeze =~ ^[0-9a-f]{40}$ && $(git -C "$src" rev-parse HEAD) == "$freeze" ]]
source=$(sha256sum "$manifest" | cut -d' ' -f1)
input=()
extra=()
host_extra=()
cap=45056
if [[ $role == child || $role == end ]]; then
    [[ -f $6 && ! -L $6 && -O $6 && $(stat -c '%a' "$6") == 400 && $(stat -c %s "$6") -le 16384 ]]
    [[ -f $8 && ! -L $8 && -O $8 && $(stat -c '%a' "$8") == 400 && $(stat -c %s "$8") -le 2048 ]]
    [[ $7 =~ ^[0-9a-f]{64}$ && $9 =~ ^[0-9a-f]{64}$ ]]
    ck=$(realpath -- "$6"); cmd=$(realpath -- "$8")
    [[ $ck != "$cmd" ]]
    case "$ck" in "$src/"*|"$out/"*) exit 1;; esac
    [[ "$cmd" == "$out/command.json" ]]
    case "$ck" in "$(dirname -- "$out")/"*) ;; *) exit 1;; esac
    [[ $(sha256sum -- "$ck" | cut -d' ' -f1) == "$7" && $(sha256sum -- "$cmd" | cut -d' ' -f1) == "$9" ]]
    input=(--dir /input --ro-bind "$ck" /input/checkpoint.json --ro-bind "$cmd" /input/command.json)
    extra=("$7" "$9")
    host_extra=("$ck" "$7" "$cmd" "$9")
    tick=$("$py" -I -B -c 'import json,sys; t=json.load(open(sys.argv[1]))["tick"]; assert type(t) is int and t in (0,1); print(t)' "$ck")
    [[ ( $role == child && $tick == 0 ) || ( $role == end && $tick == 1 ) ]]
    [[ $role != end ]] || cap=81920
fi
# The trusted host additionally tracks monotonic budget/remote originals.
root=$(dirname -- "$out")
existing_bytes=$(du -B1 -s "$root" | cut -f1)
role_bound=77824
if [[ $role == child ]]; then
    role_bound=86016
elif [[ $role == end ]]; then
    role_bound=106496
fi
# Current directory/command/issuance/lifecycle are already included.
current_role=$(du -B1 -s "$out" | cut -f1)
[[ $((existing_bytes-current_role+role_bound)) -le 1048576 ]]
note() { printf '%s %s\n' "$(date +%s%N)" "$*"; }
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
    phase_wait_exit=${codes[0]}
    phase_capture_exit=${codes[1]}
    phase_bytes=$bytes
    awk 'length($0)+1>8192 {exit 1}' "$out/$file"
}
note "verified freeze=$freeze source=$source role=$role"
phase preflight preflight.log 4096 "--preflight-$role" "$freeze" "$source" "${extra[@]}"
grep -Fxq "PREFLIGHT ONLY; no project imports" "$out/preflight.log"
if [[ $role == child || $role == end ]]; then
    grep -Fq '"kind":"DETACHED_COMMAND_NEGATIVES"' "$out/preflight.log"
    runarg=--$role
    if [[ $role == child ]]; then result=E119_CHILD_COMPLETE_PENDING_AUDIT
    else result=E119_END_COMPLETE_PENDING_AUDIT; fi
else
    runarg=--init
    result=E119_INIT_COMPLETE_PENDING_AUDIT
fi
phase actual actual.log "$cap" "$runarg" "$freeze" "$source" "${extra[@]}"
grep -Fq '"result":"'"$result"'"' "$out/actual.log"
note 'extract start'
rc=0
digest=$(/usr/bin/prlimit --nproc=0:0 -- "$py" -I -B "$src/$stage/extract.py" "$out" "$freeze" "$source" "$role" "$phase_wait_exit" "$phase_capture_exit" "$phase_bytes" "${host_extra[@]}") || rc=$?
note "extract exit=$rc"
[[ $rc == 0 && ( $digest =~ ^[0-9a-f]{64}$ || $digest == FINAL_NO_CHECKPOINT ) ]]
[[ $role != end || ( $digest == FINAL_NO_CHECKPOINT && ! -e "$out/checkpoint.json" && ! -e "$out/A_view.json" ) ]]
note "transfer digest=$digest"
total=0
for p in "$out"/*; do
    [[ -f $p && ! -L $p ]]
    total=$((total + $(stat -c %s "$p")))
done
[[ $total -le $role_bound && $(du -B1 -s -- "$out" | cut -f1) -le $role_bound && $(du -B1 -s -- "$root" | cut -f1) -le 1048576 ]]
note "$role batch complete custody_bytes_before_final_line=$total"
[[ $(stat -c %s "$out/lifecycle.txt") -le 4096 ]]
E119_BATCH
} 2>&1 | capture_lifecycle >> "$out/lifecycle.txt"
outer_codes=("${PIPESTATUS[@]}")
set -e
prefix_bytes=$(stat -c %s "$out/lifecycle.txt")
[[ $prefix_bytes -le 3584 ]]
if [[ ${outer_codes[1]} != 0 ]]; then
    printf '\n%s RESOURCE_CENSOR lifecycle_capture_exit=%s outer_process_exit=%s admitted_bytes=%s\n' \
        "$(date +%s%N)" "${outer_codes[1]}" "${outer_codes[0]}" "$prefix_bytes" >> "$out/lifecycle.txt"
    [[ $(stat -c %s "$out/lifecycle.txt") -le 3840 ]]
    exit 1
fi
printf '%s outer exit=%s lifecycle_capture_exit=0 admitted_bytes=%s\n' \
    "$(date +%s%N)" "${outer_codes[0]}" "$prefix_bytes" >> "$out/lifecycle.txt"
[[ $(stat -c %s "$out/lifecycle.txt") -le 3840 ]]
exit "${outer_codes[0]}"
