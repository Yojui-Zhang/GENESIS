#!/usr/bin/env bash
# One guarded phase pair after freeze. OUT must be an empty owned 0700 dir.
set -euo pipefail
[[ $# == 1 ]]
exec /usr/bin/timeout --signal=TERM --kill-after=1s 24s /usr/bin/prlimit \
  --fsize=524288:524288 --core=0:0 -- /usr/bin/bash -s -- "$0" "$1" <<'E53_BATCH'
set -euo pipefail
set -o noclobber
umask 077
src=$(cd -- "$(dirname -- "$1")"/../../.. && pwd -P)
stage=research/rd01/keycorridor_memory
[[ -d $2 && ! -L $2 && -O $2 ]]
out=$(cd -- "$2" && pwd -P)
[[ $(stat -c '%a' "$out") == 700 ]]
case "$out/" in "$src/"*) echo "output inside repository" >&2; exit 1;; esac
[[ -f "$src/.git" && ! -L "$src/.git" ]]
manifest="$src/$stage/SOURCE_SHA256"
declare -A allow=()
for f in .git research/i1_cloud_integration_review/run_passive_check.py "$stage"/{PREREG.md,FREEZE.md,STATIC_BUDGET.md,SOURCE_SHA256,DEPENDENCIES.json,run.py,run_batch.sh,experiment.py}; do allow[$f]=1; done
while read -r hash f; do
    [[ "$hash" =~ ^[0-9a-f]{64}$ && "$f" != *..* && "$f" != /* && ${allow[$f]:-} == 1 ]]
done < "$manifest"
shopt -s nullglob dotglob globstar
for path in "$src"/**/*; do
    [[ ! -L $path ]]
    [[ -d $path ]] && continue
    key=${path#"$src"/}
    [[ -f $path && ${allow[$key]:-} == 1 ]]
done
existing=("$out"/*)
[[ ${#existing[@]} == 0 ]]
cache="$src/../genesis-e53-source-cache.kMwryd/unpacked"
pure="$src/../genesis-e24-source-cache"
runtime=/opt/codex/runtimes/codex-primary-runtime/dependencies/python
py=$runtime/bin/python3.12
[[ -x $py && -d $cache && ! -L $cache && -d $pure && ! -L $pure ]]
wheels=(Farama_Notifications-0.0.4-py3-none-any.whl cloudpickle-3.1.2-py3-none-any.whl gymnasium-1.2.3-py3-none-any.whl)
for f in "${wheels[@]}"; do [[ -f "$pure/$f" && ! -L "$pure/$f" ]]; done
pure_entries=("$pure"/*)
[[ ${#pure_entries[@]} == 3 ]]
# No ignored, symlink or other special object in the selected runtime tree;
# exact member names and hashes are checked independently inside preflight/run.
selected_count=0
for f in "$cache"/**/*; do
    [[ ! -L $f ]]
    [[ -d $f ]] && continue
    [[ -f $f ]]
    selected_count=$((selected_count+1))
done
[[ $selected_count == 220 ]]
mask=$(mktemp -d /tmp/genesis-e53-empty-mask.XXXXXX)
[[ -d $mask && ! -L $mask && -O $mask && $(stat -c '%a' "$mask") == 700 ]]
mask_entries=("$mask"/*)
[[ ${#mask_entries[@]} == 0 ]]
fifo="$out/.stderr-fifo"
trap 'rm -f -- "$fifo"; rmdir -- "$mask"' EXIT
: > "$out/execution.txt"
note() { printf '%s %s\n' "$(date +%s%N)" "$*" >> "$out/execution.txt"; }
worker() {
    bwrap --unshare-pid --die-with-parent --clearenv \
        --ro-bind /usr /usr --symlink usr/lib /lib --symlink usr/lib64 /lib64 \
        --ro-bind /etc/ld.so.cache /etc/ld.so.cache --ro-bind "$runtime" "$runtime" \
        --ro-bind "$mask" /usr/local/lib --ro-bind "$src" /src --ro-bind "$cache" /selected \
        --ro-bind "$pure" /pure \
        --dev /dev --proc /proc --chdir /src \
        --setenv OPENBLAS_NUM_THREADS 1 --setenv OMP_NUM_THREADS 1 \
        --setenv MKL_NUM_THREADS 1 --setenv NUMEXPR_NUM_THREADS 1 \
        --setenv SDL_VIDEODRIVER dummy --setenv SDL_AUDIODRIVER dummy \
        --setenv PYGAME_HIDE_SUPPORT_PROMPT 1 \
        /usr/bin/taskset -c 0 /usr/bin/prlimit \
        --as=536870912:536870912 --nproc=0:0 --core=0:0 --fsize=524288:524288 \
        -- "$py" -I -B "/src/$stage/run.py" "$@" </dev/null
}
capture() {
    head -c "$1" || return 1
    [[ $(head -c 1 | wc -c) -eq 0 ]]
}
# FIFO isolates separately bounded stderr while retaining both wait statuses.
phase_preflight() {
    mkfifo -- "$fifo"
    capture 4096 < "$fifo" > "$out/preflight.stderr" & stderrpid=$!
    note 'preflight launch'
    set +e
    worker --preflight 2>"$fifo" | capture 4096 > "$out/preflight.log"
    local codes=("${PIPESTATUS[@]}")
    wait "$stderrpid"; local stderr_exit=$?
    set -e
    rm -- "$fifo"
    note "preflight wait_exit=${codes[0]} capture_exit=${codes[1]} stderr_exit=$stderr_exit"
    [[ ${codes[0]} == 0 && ${codes[1]} == 0 && $stderr_exit == 0 ]]
    grep -Fxq 'PREFLIGHT ONLY; no third-party imports; verified 220 selected,3 pure,9 system' "$out/preflight.log"
}
phase_actual() {
    mkfifo -- "$fifo"
    capture 32768 < "$fifo" > "$out/actual.stderr" & stderrpid=$!
    note 'actual launch'
    set +e
    worker --run 2>"$fifo" | capture 700000 | split -b 400000 -d -a 2 - "$out/actual-"
    local codes=("${PIPESTATUS[@]}")
    wait "$stderrpid"; local stderr_exit=$?
    set -e
    rm -- "$fifo"
    note "actual wait_exit=${codes[0]} capture_exit=${codes[1]} split_exit=${codes[2]} stderr_exit=$stderr_exit"
    shards=("$out"/actual-[0-9][0-9])
    [[ ${#shards[@]} -ge 1 && ${#shards[@]} -le 2 ]]
    local total=0 s
    for s in "${shards[@]}"; do
        local bytes=$(stat -c '%s' "$s")
        [[ $bytes -gt 0 && $bytes -le 400000 ]]
        total=$((total+bytes))
    done
    [[ $total -le 700000 ]]
    note "actual compressed_bytes=$total"
    # Offline validation/custody, no third-party import or native replay.
    set +e
    cat "${shards[@]}" | gzip -t
    local gz_codes=("${PIPESTATUS[@]}")
    set -e
    note "gzip cat_exit=${gz_codes[0]} trailer_exit=${gz_codes[1]}"
    (cd -- "$out" && sha256sum actual-[0-9][0-9]) > "$out/shard_hashes.txt"
    cat "${shards[@]}" | sha256sum > "$out/combined_gzip.sha256"
    if [[ ${gz_codes[0]} == 0 && ${gz_codes[1]} == 0 ]]; then
        cat "${shards[@]}" | gzip -cd | sha256sum > "$out/uncompressed.sha256"
        local rawbytes=$(cat "${shards[@]}" | gzip -cd | wc -c)
        [[ $rawbytes -le 8388608 ]]
        note "actual raw_bytes=$rawbytes"
    fi
    [[ ${codes[0]} == 0 && ${codes[1]} == 0 && ${codes[2]} == 0 && $stderr_exit == 0 && ${gz_codes[0]} == 0 && ${gz_codes[1]} == 0 ]]
}
phase_preflight
phase_actual
note "batch complete allocated_before_outer_receipt=$(du -B1 -s -- "$out" | cut -f1)"
[[ $(du -B1 -s -- "$out" | cut -f1) -le 950272 ]]
E53_BATCH
