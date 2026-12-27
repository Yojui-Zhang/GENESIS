#!/usr/bin/env bash
# One guarded phase pair after freeze. OUT must be empty owned 0700.
set -euo pipefail
[[ $# == 1 ]]
exec /usr/bin/timeout --signal=TERM --kill-after=1s 24s /usr/bin/prlimit \
  --fsize=524288:524288 --core=0:0 -- /usr/bin/bash -s -- "$0" "$1" <<'E66_BATCH'
set -euo pipefail
set -o noclobber
umask 077
src=$(cd -- "$(dirname -- "$1")"/../../.. && pwd -P)
stage=research/rd01/rware_request_memory
[[ -d $2 && ! -L $2 && -O $2 ]]
out=$(cd -- "$2" && pwd -P)
[[ $(stat -c '%a' "$out") == 700 ]]
case "$out/" in "$src/"*) echo "output must be outside repository" >&2; exit 1;; esac
[[ -f "$src/.git" && ! -L "$src/.git" ]]
declare -A allow=()
for f in .git research/i1_cloud_integration_review/run_passive_check.py \
         "$stage"/{PREREG.md,FREEZE.md,STATIC_BUDGET.md,SOURCE_SHA256,RUNTIME_SHA256,DEPENDENCIES.json,run.py,run_batch.sh,experiment.py}; do allow[$f]=1; done
manifest="$src/$stage/SOURCE_SHA256"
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
runtime=/opt/codex/runtimes/codex-primary-runtime/dependencies/python
site="$runtime/lib/python3.12/site-packages"
py="$runtime/bin/python3.12"
[[ -x $py && -d $site && ! -L $site ]]
rware="$src/../genesis-e65-rware-source.iu4Bc5/rware-2.0.0-py3-none-any.whl"
nx="$src/../genesis-e65-nx-source.GGTZsH/networkx-3.6.1-py3-none-any.whl"
pure="$src/../genesis-e24-source-cache"
wheels=("$rware" "$nx" "$pure/gymnasium-1.2.3-py3-none-any.whl" \
        "$pure/cloudpickle-3.1.2-py3-none-any.whl" "$pure/Farama_Notifications-0.0.4-py3-none-any.whl")
roots=(numpy numpy.libs numpy-2.3.5.dist-info typing_extensions.py typing_extensions-4.16.0.dist-info)
for f in "${wheels[@]}"; do [[ -f $f && ! -L $f ]]; done
for n in "${roots[@]}"; do [[ -e "$site/$n" && ! -L "$site/$n" ]]; done
# Build an empty RO mount skeleton; never copy or install any package.
mask=$(mktemp -d /tmp/genesis-e66-mask.XXXXXX)
[[ -d $mask && ! -L $mask && -O $mask && $(stat -c '%a' "$mask") == 700 ]]
trap 'rm -f -- "$mask/site/typing_extensions.py" "$mask/wheels/"*.whl; rmdir -- "$mask/site/"{numpy,numpy.libs,numpy-2.3.5.dist-info,typing_extensions-4.16.0.dist-info} "$mask/site" "$mask/wheels" "$mask/empty" "$mask"' EXIT
mkdir "$mask/empty" "$mask/site" "$mask/wheels"
for n in "${roots[@]}"; do
    if [[ $n == typing_extensions.py ]]; then : > "$mask/site/$n"; else mkdir "$mask/site/$n"; fi
done
for f in "${wheels[@]}"; do : > "$mask/wheels/${f##*/}"; done
binds=()
for n in "${roots[@]}"; do binds+=(--ro-bind "$site/$n" "/deps/site/$n"); done
for f in "${wheels[@]}"; do binds+=(--ro-bind "$f" "/deps/wheels/${f##*/}"); done
: > "$out/execution.txt"
note() { printf '%s %s\n' "$(date +%s%N)" "$*" >> "$out/execution.txt"; }
worker() {
    bwrap --unshare-pid --die-with-parent --clearenv \
        --ro-bind /usr /usr --symlink usr/lib /lib --symlink usr/lib64 /lib64 \
        --ro-bind /etc/ld.so.cache /etc/ld.so.cache --ro-bind "$runtime" "$runtime" \
        --ro-bind "$mask/empty" "$site" --ro-bind "$mask/empty" /usr/local/lib \
        --ro-bind "$src" /src --ro-bind "$mask/site" /deps/site \
        --ro-bind "$mask/wheels" /deps/wheels "${binds[@]}" \
        --dev /dev --proc /proc --chdir /src \
        --setenv OPENBLAS_NUM_THREADS 1 --setenv OMP_NUM_THREADS 1 \
        --setenv MKL_NUM_THREADS 1 --setenv NUMEXPR_NUM_THREADS 1 \
        /usr/bin/taskset -c 0 /usr/bin/prlimit \
        --as=536870912:536870912 --nproc=0:0 --core=0:0 --fsize=524288:524288 \
        -- /usr/bin/env -i OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 \
        "$py" -I -S -B -X pycache_prefix=/no-cache "/src/$stage/run.py" "$@" </dev/null
}
capture() {
    head -c "$1" || return 1
    [[ $(head -c 1 | wc -c) -eq 0 ]]
}
phase() {
    local role=$1 file=$2 cap=$3 bytes
    shift 3
    note "$role launch"
    set +e
    worker "$@" 2>&1 | capture "$cap" > "$out/$file"
    local codes=("${PIPESTATUS[@]}")
    set -e
    bytes=$(stat -c %s "$out/$file")
    note "$role wait_exit=${codes[0]} capture_exit=${codes[1]} bytes=$bytes"
    [[ ${codes[0]} == 0 && ${codes[1]} == 0 && $bytes -gt 0 && $bytes -le $cap ]]
    awk 'length($0)+1>8192 {exit 1}' "$out/$file"
}
phase preflight preflight.log 4096 --preflight
grep -Fxq "PREFLIGHT ONLY; no project imports; verified 596 runtime files and 5 wheels" "$out/preflight.log"
phase actual actual.log 450000 --run
grep -Fq '"result":"E66_RWARE_REQUEST_MEMORY_COMPLETE_PENDING_EXTERNAL_AUDIT"' "$out/actual.log"
total=0
for p in "$out"/*; do
    [[ -f $p && ! -L $p ]]
    total=$((total + $(stat -c %s "$p")))
done
[[ $total -le 917504 && $(du -B1 -s -- "$out" | cut -f1) -le 917504 ]]
note "batch complete total_bytes_before_final_line=$total"
[[ $(stat -c %s "$out/execution.txt") -le 4096 ]]
E66_BATCH
