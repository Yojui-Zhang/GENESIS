#!/usr/bin/env bash
# One explicitly authorized A attempt; use no arguments. No prior execution.
set -euo pipefail
umask 077
here="$(cd -- "$(dirname -- "$0")" && pwd)"
if [ "$#" -eq 0 ]; then
    allowed="$(awk '/^Cpus_allowed_list:/{print $2}' /proc/self/status)"
    cpu="${allowed%%[-,]*}"
    # Bound the ENTIRE launcher, including setup, postchecks and cleanup.
    # 86+2 gives margin within90s including initial shell/measurement overhead.
    exec /usr/bin/time -f 'launcher_wall_s=%e peak_rss_kib=%M exit=%x' \
        taskset -c "$cpu" timeout --signal=TERM --kill-after=2s 86s \
        bash "$here/run_a.sh" --bounded
fi
test "$#" -eq 1 && test "$1" = --bounded
test "$(stat -f -c %T /dev/shm)" = tmpfs
python=/home/es912/miniconda3/bin/python3
out="$(mktemp -d /dev/shm/genesis-vt-a01.XXXXXXXX)"
retain=0
retire() {
    rm -f -- "$out/quarantine.zip" "$out/header-audit.json"
}
trap 'rc=$?; if [ "$rc" -ne 0 ] || [ "$retain" -ne 1 ]; then retire; fi' EXIT
trap 'retain=0; retire; exit 130' HUP INT TERM
# Immediate private custody token ensures even interrupted receipts are findable.
printf 'PRIVATE_ATTEMPT_DIRECTORY=%s\n' "$out"
test "$(stat -c '%a' "$out")" = 700
# A fixed per-file guard and fixed maximum writes, with measured aggregate
# filesystem bytes; not an OS-enforced 8MiB aggregate quota.
ulimit -f 2048
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
set +e
# --foreground keeps the inner child in the outer bounded process group;
# only the previously described expiry-only helper detaches.
/usr/bin/time -f 'wall_s=%e peak_rss_kib=%M exit=%x' -o "$out/time.txt" \
    timeout --foreground --signal=TERM --kill-after=2s 80s "$python" -I -B "$here/admit_header.py" "$out" \
    >"$out/stdout.txt" 2>"$out/stderr.txt"
rc=$?
set -e
printf '%s\n' "$rc" >"$out/outer_rc.txt"
verify_pending() {
    "$python" -I -B -c '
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
pid=a["private_expiry_guard_pid"]
fd=a["private_expiry_guard_dirfd"]
assert type(pid) is int and pid>1 and type(fd) is int and fd>=3
proc=pathlib.Path("/proc")/str(pid)
os.kill(pid,0)
state=(proc/"stat").read_text().rpartition(")")[2].split()[0]
assert state not in {"Z","X","x"}
d=p.stat()
w=os.stat(proc/"fd"/str(fd))
assert stat.S_ISDIR(w.st_mode) and (d.st_dev,d.st_ino)==(w.st_dev,w.st_ino)
' "$out" >/dev/null 2>&1
}
pending_ok=0
if [ "$rc" -eq 0 ] && verify_pending; then
    pending_ok=1
else
    retire
fi
# Known current-attempt artifacts; count archive while still present.
apparent="$(du -sb -- "$out" | cut -f1)"
allocation="$(du -sB1 -- "$out" | cut -f1)"
printf '{"before_extent_receipt_apparent_bytes":%s,"before_extent_receipt_allocated_bytes":%s,"archive_pending_at_measurement":%s,"post_measure_receipt_allowance_bytes":8192}\n' \
    "$apparent" "$allocation" "$pending_ok" >"$out/resources.json"
if [ "$apparent" -gt $((8*1024*1024-8192)) ] || [ "$allocation" -gt $((8*1024*1024-8192)) ]; then
    exit 1
fi
# Only mark retention after every resource, final readiness and time check.
# Any failure (including set-e before/after this point) reaches EXIT cleanup.
if [ "$pending_ok" -eq 1 ] && verify_pending && [ "$SECONDS" -le 86 ]; then
    retain=1
fi
test "$retain" -eq 1
