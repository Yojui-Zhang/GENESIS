#!/usr/bin/env bash
# WF3b-6a optional, offline CPU audit. A completed diagnostic may still be HOLD.
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
unset PYTHONPATH
export PYTHONDONTWRITEBYTECODE=1 CUDA_VISIBLE_DEVICES='' OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 BLIS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
py=${WF6_PYTHON:-"$PWD/.venv/bin/python"}
if [[ "$py" != /* ]];then echo "An absolute, existing research Python is required." >&2; exit 2;fi
manifest(){
 "$py" -B - <<'PY'
import hashlib,re
from pathlib import Path
r=Path.cwd()
names={"docs/WF3B_6A_PROTOCOL.md","scripts/check_world_weak_extension.py","scripts/check_world_elastic3.py",
       "scripts/test_world_weak_extension.sh","tests/test_world_weak_extension.py","tests/test_world_weak_extension_native.py"}
todo=[Path("tests/world_weak_extension.cpp")]; seen=set()
while todo:
 p=todo.pop()
 if p in seen:continue
 seen.add(p)
 for inc in re.findall(r'^\s*#\s*include\s*"([^"]+)"',p.read_text(),re.M):
  candidates=(p.parent/inc,r/"native/world"/inc,r/"native/runtime"/inc)
  dep=next((x.resolve().relative_to(r) for x in candidates if x.is_file()),None)
  if dep is None:raise ValueError("missing local include")
  if dep.parts[0] not in ("native","tests"):raise ValueError("outside source scope")
  todo.append(dep)
for n in sorted(names|set(map(str,seen))):
 f=Path(n)
 if f.is_symlink() or not f.is_file():raise ValueError("not regular source")
 print(hashlib.sha256(f.read_bytes()).hexdigest()+"  "+n)
PY
}
if [[ ${1:-} == --source-manifest ]];then manifest; exit 0;fi
if [[ ${1:-} == --inner ]];then
 mode=$2; dest=$3
 [[ ! -e "$dest/trial" && -f "$dest/sources.sha256" ]] || exit 2
 ulimit -c 0
 ulimit -v 2097152
 ulimit -f 524288
 flags=$(pkg-config --cflags --libs Qt5Core sqlite3 jsoncpp)
 # pkg-config emits individual compiler flags.
 g++ -std=c++17 -O2 -Wall -Wextra -Wno-deprecated-copy -fPIC -Inative/world -Inative/runtime \
   tests/world_weak_extension.cpp $flags -o "$dest/weak-native" 2>"$dest/compile.log"
 set +e
 "$dest/weak-native" "--$mode" "$dest/trial" >"$dest/native.log" 2>&1
 native_rc=$?
 set -e
 printf '%s\n' "$native_rc" >"$dest/native-returncode"
 [[ -f "$dest/trial/native/summary.json" ]] || { echo 'native incomplete; retained' >&2;exit 3; }
 "$py" -B -m scripts.check_world_weak_extension "$dest/trial" --mode "$mode" >"$dest/independent.log" 2>&1
 cat "$dest/independent.log"
 cmp -s "$dest/sources.sha256" <(manifest) || { echo 'source changed' >&2;exit 4; }
 exit "$native_rc"
fi
case ${1:-} in
 "") mode=formal;;
 --engineering) mode=engineering;;
 --manufactured-only) mode=manufactured;;
 *) echo "usage: $0 [--source-manifest | --engineering | --manufactured-only]" >&2;exit 2;;
esac
if (($# > 1));then exit 2;fi
# Do not unintentionally sample a changed/uncommitted research entry before the independent lock.
src=$(manifest); src_hash=$(printf '%s\n' "$src" | sha256sum | cut -d' ' -f1)
if [[ -n ${WF6_SOURCE_SHA256:-} ]];then
 [[ "$src_hash" == "$WF6_SOURCE_SHA256" ]] || { echo 'external source lock mismatch' >&2;exit 2;}
elif [[ "$mode" != engineering ]];then
 while read -r _ file; do
   git ls-files --error-unmatch -- "$file" >/dev/null 2>&1 && git diff --quiet HEAD -- "$file" || {
     echo 'formal run requires tracked clean sources or an independent pre-run manifest SHA' >&2;exit 2; }
 done <<< "$src"
fi
mkdir -p workspace/wf
out=$(mktemp -d workspace/wf/weak-extension-XXXXXXXX)
printf '%s\n' "$out"
printf '%s\n' "$src" > "$out/sources.sha256"
# The monitor only reads its own study descendants. No OS/cgroup/scheduler configuration is changed.
"$py" -B - "$mode" "$out" "$src_hash" <<'PY'
import hashlib,json,os,platform,resource,signal,subprocess,sys,time
from importlib import metadata
from pathlib import Path
mode,out,src=sys.argv[1:];out=Path(out).absolute()
aff=sorted(os.sched_getaffinity(0))[:2]
if not aff: raise RuntimeError("no legal CPU")
os.sched_setaffinity(0,aff)
env=dict(os.environ); start=time.monotonic()
cmd=["bash","scripts/test_world_weak_extension.sh","--inner",mode,str(out)]
p=subprocess.Popen(cmd,env=env,start_new_session=True)
def sizes():
 return sum(x.stat().st_size for x in out.rglob("*") if x.is_file() and not x.is_symlink())
def tree_rss(pid):
 todo=[pid];seen=set();kb=0
 while todo:
  a=todo.pop()
  if a in seen: continue
  seen.add(a)
  try:
   for row in Path(f"/proc/{a}/status").read_text().splitlines():
    if row.startswith("VmRSS:"): kb+=int(row.split()[1]);break
   todo.extend(map(int,Path(f"/proc/{a}/task/{a}/children").read_text().split()))
  except (FileNotFoundError,ProcessLookupError):pass
 return kb
peak=0;high=0;stop=None
try:
 while p.poll() is None:
  try: allocated=sizes()
  except FileNotFoundError: continue
  kb=tree_rss(p.pid)+resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
  peak=max(peak,kb);high=max(high,allocated)
  if time.monotonic()-start>1800 or peak>2*1024**2 or high>512*1024**2:
   stop="preregistered-resource-limit";os.killpg(p.pid,signal.SIGKILL);break
  time.sleep(.25)
except BaseException:
 if p.poll() is None: os.killpg(p.pid,signal.SIGKILL)
 p.wait();raise
rc=p.wait();elapsed=time.monotonic()-start; allocated=sizes()
child=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
def version(cmd):
 return subprocess.check_output(cmd,text=True).strip().splitlines()[0]
record=dict(schema="wf3b.6a.outer.v1",mode=mode,source_manifest_sha256=src,return_code=rc,
 wall_s=elapsed,tree_rss_sample_peak_kib=peak,outer_child_peak_kib=child,two_cpu_limit=len(aff),math_threads=1,
 artifact_bytes_before_receipt=allocated,sampled_peak_bytes=max(high,allocated),limit_stop=stop,
 within_budget=bool(not stop and elapsed<=1800 and max(child,peak)<=2097152 and allocated+16384<=512<<20),
 python=platform.python_version(),numpy=metadata.version("numpy"),scipy=metadata.version("scipy"),
 gxx=version(["g++","-dumpfullversion"]),qt5core=version(["pkg-config","--modversion","Qt5Core"]),
 sqlite=version(["pkg-config","--modversion","sqlite3"]),jsoncpp=version(["pkg-config","--modversion","jsoncpp"]))
for tag,rel in (("reference","trial/independent.json"),("native","trial/native/summary.json"),
 ("native_log","native.log"),("reference_log","independent.log")):
 f=out/rel;record[tag+"_sha256"]=hashlib.sha256(f.read_bytes()).hexdigest() if f.is_file() else None
with (out/"outer.json").open("x") as f:
 json.dump(record,f,sort_keys=True,allow_nan=False,separators=(",",":"));f.write("\n")
print(f"process={rc} wall_s={elapsed:.3f} max_sampled_tree_kib={peak} artifact_bytes={allocated}",flush=True)
sys.exit(rc if rc>=0 and not stop and record["within_budget"] else 5)
PY

