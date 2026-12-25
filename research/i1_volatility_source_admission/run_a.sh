#!/usr/bin/env bash
# One explicitly authorized A attempt. Never run before root's exact freeze GO.
set -euo pipefail
umask 077
test "$(stat -f -c %T /dev/shm)" = tmpfs
here="$(cd -- "$(dirname -- "$0")" && pwd)"
python=/home/es912/miniconda3/bin/python3
out="$(mktemp -d /dev/shm/genesis-vt-a01.XXXXXXXX)"
test "$(stat -c '%a' "$out")" = 700
retain=0
retire() {
    rm -f -- "$out/quarantine.zip" "$out/header-audit.json"
}
trap 'if [ "$retain" -ne 1 ]; then retire; fi' EXIT
trap 'retain=0; retire; exit 130' HUP INT TERM
# A fixed per-file guard and fixed maximum writes, with measured aggregate
# filesystem bytes; not an OS-enforced 8MiB aggregate quota.
ulimit -f 2048
allowed="$(awk '/^Cpus_allowed_list:/{print $2}' /proc/self/status)"
cpu="${allowed%%[-,]*}"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
set +e
/usr/bin/time -v -o "$out/time.txt" taskset -c "$cpu" \
    timeout --signal=TERM --kill-after=2s 88s "$python" -I -B "$here/admit_header.py" "$out" \
    >"$out/stdout.txt" 2>"$out/stderr.txt"
rc=$?
set -e
printf '%s\n' "$rc" >"$out/outer_rc.txt"
if [ "$rc" -eq 0 ] && "$python" -I -B -c '
import json, os, pathlib, stat, sys, time
p=pathlib.Path(sys.argv[1])
r=json.loads((p/"receipt.json").read_text())
a=json.loads((p/"header-audit.json").read_text())
assert r["stage"]=="header_pending" and r["status"]=="HEADER_PENDING"
assert r["private_source_retained"] is True and r["protocol_source_admitted"] is False
assert r["row_values_decoded"]==0 and r["authenticated"] is True
assert a["source_sha256"]==r["source_sha256"] and a["expires_unix_s"]==r["expires_unix_s"]
assert time.time()<a["expires_unix_s"]<=time.time()+1800
for f in (p/"quarantine.zip",p/"header-audit.json"):
    s=f.lstat()
    assert stat.S_ISREG(s.st_mode) and s.st_uid==os.getuid() and s.st_mode&0o777==0o600
assert (p/"quarantine.zip").stat().st_size==994342
os.kill(a["private_expiry_guard_pid"],0)
' "$out" >/dev/null 2>&1; then
    retain=1
else
    retire
fi
# Known current-attempt artifacts; count archive while still present.
apparent="$(du -sb -- "$out" | cut -f1)"
allocation="$(du -sB1 -- "$out" | cut -f1)"
printf '{"before_extent_receipt_apparent_bytes":%s,"before_extent_receipt_allocated_bytes":%s,"archive_quarantine_live":%s,"post_measure_receipt_allowance_bytes":8192}\n' \
    "$apparent" "$allocation" "$retain" >"$out/resources.json"
if [ "$apparent" -gt $((8*1024*1024-8192)) ] || [ "$allocation" -gt $((8*1024*1024-8192)) ]; then
    retain=0
    retire
    exit 1
fi
# Only local custody token, not a public receipt. Root verifies guard after
# launcher exit/retire immediately on STOP; no user wait and no second GET.
printf 'PRIVATE_ATTEMPT_DIRECTORY=%s\n' "$out"
test "$retain" -eq 1
