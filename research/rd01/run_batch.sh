#!/usr/bin/env bash
# Required outer invocation by central, once after freeze, with a private empty OUT:
# taskset -c 0 timeout -s KILL 25s prlimit --core=0:0 --fsize=524288:524288 -- \
#   bash research/rd01/run_batch.sh "$ABSOLUTE_READONLY_LOG" "$OUT"
# Central records outer wait status, elapsed and final file sizes even on timeout.
# Reserve 32 KiB for all outer records. Missing completion means incomplete.
set -euo pipefail
set -o noclobber
umask 077
[[ $# == 2 && $1 == /* && -f $1 && ! -L $1 && -r $1 ]] || {
    echo 'UNKNOWN input unavailable' >&2
    exit 2
}
input=$1
stage=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
guard=$(cd -- "$stage/../i1_cloud_integration_review" && pwd -P)/run_passive_check.py
[[ -d $2 && -O $2 && ! -L $2 ]]
out=$(cd -- "$2" && pwd -P)
case "$out/" in "${stage%/research/rd01}/"*) exit 2;; esac
shopt -s dotglob nullglob
existing=("$out"/*)
[[ ${#existing[@]} == 0 ]]
runtime=/opt/codex/runtimes/codex-primary-runtime/dependencies/python
py=$runtime/bin/python3.12
[[ -x $py && -f $guard ]]
: > "$out/execution.txt"
note() { printf '%s %s\n' "$(date +%s%N)" "$*" >> "$out/execution.txt"; }

worker() {
    local script=/guard/run_passive_check.py
    local -a data=()
    if [[ $1 == --audit ]]; then
        script=/src/audit.py
        data=(--dir /input --ro-bind "$input" /input/actual.log)
    fi
    bwrap --unshare-pid --die-with-parent --clearenv \
        --ro-bind /usr /usr --symlink usr/lib /lib --symlink usr/lib64 /lib64 \
        --ro-bind /etc/ld.so.cache /etc/ld.so.cache --ro-bind "$runtime" "$runtime" \
        --dir /guard --ro-bind "$guard" /guard/run_passive_check.py \
        --ro-bind "$stage" /src --dev /dev --proc /proc --chdir /src \
        "${data[@]}" /usr/bin/taskset -c 0 /usr/bin/prlimit \
        --as=536870912:536870912 --nproc=0:0 --core=0:0 --fsize=524288:524288 \
        -- "$py" -I -B "$script" "$1" </dev/null
}

phase() {
    local name=$1 cap=$2 file="$out/$1.log" bytes
    local -a codes
    note "$name launch"
    # Bound combined diagnostics before storage. An extra byte fails the batch.
    set +e
    worker "--$name" 2>&1 | head -c "$((cap+1))" > "$file"
    codes=("${PIPESTATUS[@]}")
    set -e
    bytes=$(stat -c %s "$file")
    note "$name wait_exit=${codes[0]} capture_exit=${codes[1]} bytes=$bytes"
    [[ ${codes[1]} == 0 && $bytes -gt 0 && $bytes -le $cap ]]
    return "${codes[0]}"
}
phase preflight 8192
grep -Fxq 'PREFLIGHT ONLY; no project imports' "$out/preflight.log"
phase audit 65536
grep -Fq '"verdict": "PASS"' "$out/audit.log"
note 'batch complete'
[[ $(stat -c %s "$out/execution.txt") -le 4096 ]]
wc -c -- "$out/preflight.log" "$out/audit.log" "$out/execution.txt"
