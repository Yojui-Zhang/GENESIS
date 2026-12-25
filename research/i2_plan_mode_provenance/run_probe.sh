#!/usr/bin/env bash
# One no-args run only after exact-freeze main-controller GO.
set -euo pipefail
umask 077
here="$(cd -- "$(dirname -- "$0")" && pwd)"
if [ "$#" -eq 0 ]; then
    allowed="$(awk '/^Cpus_allowed_list:/{print $2}' /proc/self/status)"
    cpu="${allowed%%[-,]*}"
    exec /usr/bin/time -f 'launcher_wall_s=%e peak_rss_kib=%M exit=%x' \
        taskset -c "$cpu" timeout --signal=TERM --kill-after=2s 86s \
        bash "$here/run_probe.sh" --bounded
fi
test "$#" -eq 1 && test "$1" = --bounded
python=/home/6T_HDD/GENESIS_Model/.venv/bin/python
out="$(mktemp -d /tmp/genesis-lc01.XXXXXXXX)"
printf 'PRIVATE_ATTEMPT_DIRECTORY=%s\n' "$out"
test "$(stat -c '%a' "$out")" = 700
ulimit -f 1024
export CUDA_VISIBLE_DEVICES='' OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
export MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
export TMPDIR="$out" XDG_CACHE_HOME="$out/cache" TORCH_HOME="$out/cache"
set +e
/usr/bin/time -f 'wall_s=%e peak_rss_kib=%M exit=%x' -o "$out/time.txt" \
    "$python" -I -B "$here/probe.py" "$out" >"$out/stdout.txt" 2>"$out/stderr.txt"
rc=$?
set -e
printf '%s\n' "$rc" >"$out/outer_rc.txt"
a="$(du -sb -- "$out" | cut -f1)"
b="$(du -sB1 -- "$out" | cut -f1)"
printf '{"before_extent_receipt_apparent_bytes":%s,"before_extent_receipt_allocated_bytes":%s,"post_measure_receipt_allowance_bytes":8192}\n' \
    "$a" "$b" >"$out/resources.json"
if [ "$a" -gt $((8*1024*1024-8192)) ] || [ "$b" -gt $((8*1024*1024-8192)) ]; then
    exit 1
fi
exit "$rc"
