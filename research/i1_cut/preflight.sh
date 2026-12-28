#!/usr/bin/env bash
# Data-only F1 compatibility probe. Never call run(), Session or a historical launcher.
set -eu
cd "$(dirname "$0")/../.."
runtime=${1:?CPython 3.12.16 installation root required}
venv=${2:?isolated environment root required}
d=$(mktemp -d)
trap 'rm -rf -- "$d"' EXIT
mkdir "$d/src"
"$venv/bin/python" -I -B - "$d/src" <<'PY'
import sys,pathlib
sys.path.insert(0,'research/i1_cut')
import check
check.materialize(pathlib.Path(sys.argv[1]))
PY
git show 2911d7397f338639f18eeb0fe9bf3d5ce64cc4dc:research/i1_cloud_integration_review/run_passive_check.py > "$d/src/guard.py"
echo "6a8d8a6bf6a42c7deb9d69deaea82438409aac2152654c51bcdf6b15374c82e1  $d/src/guard.py" | sha256sum -c -
cp research/i1_cut/{check,codec,prefix}.py "$d/src/"
timeout 60 env -i /usr/bin/bwrap --unshare-pid --die-with-parent \
  --ro-bind /usr /usr --symlink usr/lib /lib \
  --symlink usr/lib64 /lib64 \
  --ro-bind /etc/ld.so.cache /etc/ld.so.cache \
  --ro-bind "$runtime" "$runtime" \
  --tmpfs /tmp \
  --ro-bind "$venv" "$venv" \
  --ro-bind "$d/src" /src \
  --dev /dev --proc /proc --chdir /src \
  --setenv OPENBLAS_NUM_THREADS 1 --setenv OMP_NUM_THREADS 1 \
  --setenv MKL_NUM_THREADS 1 --setenv NUMEXPR_NUM_THREADS 1 \
  /usr/bin/taskset -c 0 /usr/bin/prlimit --as=536870912:536870912 --nproc=0:0 --core=0:0 --fsize=524288:524288 \
  -- "$venv/bin/python" -I -B - <<'PY'
import sys
sys.path.insert(0,'/src')
import guard
guard.boundary()
import numpy,pydantic
versions = (sys.version_info[:3], numpy.__version__, pydantic.__version__)
if versions != ((3,12,16), "2.3.5", "2.13.4"):
    raise SystemExit(f"unsupported E123 environment {versions}")
print(sys.version_info[:3],numpy.__version__,pydantic.__version__)
import check,experiment
import contextlib,io
out=io.StringIO()
with contextlib.redirect_stdout(out):
    check.check(experiment)
print(out.getvalue(),end="")
assert out.getvalue().splitlines()==[
    "9 10024 b7b3f7fcb2d01edf183b7d40cb4ff39e6c9bd3201622894f31d37a11c62c7a4d 16 rejected",
    "10 9960 b52e006517342cb84d20135303677f2548c7f0a2ec0eda859a8bec933eb4884b 16 rejected",
]
check.check_prefix(experiment)
PY
