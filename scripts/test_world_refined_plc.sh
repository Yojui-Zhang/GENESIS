#!/usr/bin/env bash
# WF3b-6b: isolated, geometry-only native meshing with source pins and external cost accounting.
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
unset PYTHONPATH
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
export VECLIB_MAXIMUM_THREADS=1 BLIS_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1 CUDA_VISIBLE_DEVICES=''
py="$PWD/.venv/bin/python"
manifest(){
 "$py" -B - <<'PY'
import hashlib,json,sys
from pathlib import Path
from importlib import metadata
paths=["docs/WF3B_6B_PROTOCOL.md","scripts/build_world_refinement_plc.py","scripts/check_world_refined_plc.py",
       "scripts/test_world_refined_plc.sh","tests/test_world_refinement_plc.py","tests/test_world_refined_plc.py"]
def H(p):
 with Path(p).open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
local={k:H(k) for k in paths}
if local[paths[0]]!="4ead1ba2012cc1cf1a0f2d2fcd754f02857bb0a612ebc26ddbac652adfc0393a":raise SystemExit("protocol mismatch")
pkg=metadata.distribution("libigl")
files=("igl/__init__.py","igl/copyleft/__init__.py","igl/copyleft/tetgen/__init__.py",
       "igl/copyleft/tetgen/pyigl_copyleft_tetgen.abi3.so","igl/copyleft/tetgen/pyigl_copyleft_tetgen.pyi")
libs={p:H(pkg.locate_file(p)) for p in files}
if pkg.version!="2.6.1" or libs[files[-2]]!="411c200898e72e54bfacd2d957fd4cfd5caa4206b6b43dfa82979911f6dbcce4" or \
        libs[files[-1]]!="bc1bff8268947df78a28a9d4d884fcba5f6efd6820d83e11435077277365d274":raise SystemExit("existing engine/stub mismatch")
dist={n:metadata.distribution(n) for n in ("numpy","scipy","libigl")}
record={n:H(d.locate_file(next(p for p in d.files if p.name=="RECORD" and ".dist-info" in str(p)))) for n,d in dist.items()}
print(json.dumps(dict(protocol_sha256=local[paths[0]],local_sources=local,installed_engine_and_wrappers=libs,
  package_record_sha256=record,package_versions={n:d.version for n,d in dist.items()},python=sys.version.split()[0]),
  allow_nan=False,sort_keys=True,separators=(",",":")))
PY
}
if [[ "$#" -gt 1 ]];then echo 'usage: bash scripts/test_world_refined_plc.sh [--source-manifest|--engineering]' >&2;exit 2;fi
case "$*" in
 --source-manifest) manifest;exit;;
 --engineering) mode=engineering;;
 '') mode=registered;;
 *) echo 'invalid mode' >&2;exit 2;;
esac
m=$(manifest); h=$(printf '%s\n' "$m"|sha256sum|cut -d' ' -f1)
if [[ -n "${WF6B_SOURCE_SHA256:-}" ]];then
 [[ "$WF6B_SOURCE_SHA256" == "$h" ]] || { echo 'source anchor mismatch, not starting' >&2;exit 2; }
elif [[ "$mode" == registered ]];then
 # Published checkout alone is sufficient only when these six sources are each tracked and unchanged.
 for f in docs/WF3B_6B_PROTOCOL.md scripts/{build_world_refinement_plc.py,check_world_refined_plc.py,test_world_refined_plc.sh} tests/{test_world_refinement_plc.py,test_world_refined_plc.py}; do
  git ls-files --error-unmatch -- "$f" >/dev/null 2>&1 && git diff --quiet HEAD -- "$f" || \
   { echo 'uncommitted formal entry requires a separately computed WF6B_SOURCE_SHA256' >&2;exit 2; }
 done
fi
mkdir -p workspace/wf; out=$(mktemp -d workspace/wf/refined-plc-XXXXXXXX)
printf '%s\n' "$out";printf '%s\n' "$m" > "$out/sources.json"
set +e
/usr/bin/time -f '%e %M %x' -o "$out/outer.time" "$py" -B - "$mode" "$out" "$h" <<'PY'
from pathlib import Path
import hashlib,json,os,resource,signal,subprocess,sys,time
mode,p,h=sys.argv[1:];p=Path(p).absolute();base=Path.cwd()
wall_cap=1800;rss_cap=2*1024**2;file_cap=512*1024**2
start=time.monotonic(); aff=sorted(os.sched_getaffinity(0))[:2]
if not aff:raise SystemExit("no legal CPUs")
os.sched_setaffinity(0,aff); resource.setrlimit(resource.RLIMIT_CORE,(0,0))
resource.setrlimit(resource.RLIMIT_FSIZE,(file_cap,file_cap))
def files():
 total=0
 for root,dirs,names in os.walk(p):
  for name in names:
   x=Path(root)/name
   try:
    if not x.is_symlink() and x.is_file():total+=x.stat().st_size
   except FileNotFoundError:pass
 return total
def rss(pid):
 try:
  for l in Path("/proc/%d/status"%pid).read_text().splitlines():
   if l.startswith("VmRSS:"):return int(l.split()[1])
 except (FileNotFoundError,ProcessLookupError):pass
 return 0
def tree(pid):
 todo=[pid];seen=set();total=0
 while todo:
  x=todo.pop()
  if x in seen:continue
  seen.add(x);total+=rss(x)
  try:
   for ch in Path("/proc/%d/task"%x).glob("*/children"):
    try:todo.extend(int(k) for k in ch.read_text().split())
    except (FileNotFoundError,ProcessLookupError):pass
  except (FileNotFoundError,ProcessLookupError):pass
 return total
def put(name,v):
 with (p/name).open("x") as f:print(json.dumps(v,sort_keys=True,separators=(",",":"),allow_nan=False),file=f)
def H(path):
 with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
stages={};peak=0;disk=0;stop=None
def run(tag,args):
 global peak,disk,stop
 if stop:stages[tag]={"status":"not_attempted","reason":stop};return False
 args=["/usr/bin/time","-f","%e %M %x","-o",str(p/(tag+".time")),sys.executable,"-B","-m"]+args
 t=time.monotonic();tp=0
 with (p/(tag+".log")).open("xb") as f:
  proc=subprocess.Popen(args,cwd=base,stdout=f,stderr=f,start_new_session=True)
  try:
   while proc.poll() is None:
    val=tree(proc.pid)+rss(os.getpid());tp=max(tp,val);peak=max(peak,val)
    disk=max(disk,files())
    if val>rss_cap:stop="tree_rss_over_2GiB"
    elif disk>file_cap:stop="artifact_bytes_over_512MiB"
    elif time.monotonic()-start>=wall_cap:stop="wall_over_30min"
    if stop:
     try:os.killpg(proc.pid,signal.SIGKILL)
     except ProcessLookupError:pass
     proc.wait();break
    time.sleep(.035)
  finally:
   if proc.poll() is None:
    try:os.killpg(proc.pid,signal.SIGKILL)
    except ProcessLookupError:pass
    proc.wait()
 end=time.monotonic(); times=p/(tag+".time"); last=times.read_text().splitlines()[-1].split() if times.is_file() and times.stat().st_size else []
 gt={"wall_s":float(last[0]),"max_rss_kib":int(last[1]),"status":int(last[2])} if len(last)==3 else None
 disk=max(disk,files())
 if disk>file_cap and stop is None:stop="artifact_bytes_over_512MiB"
 if end-start>wall_cap and stop is None:stop="wall_over_30min"
 if gt and gt["max_rss_kib"]>rss_cap and stop is None:stop="single_process_rss_over_2GiB"
 stages[tag]=dict(status="completed" if proc.returncode==0 and not stop else "failed",returncode=proc.returncode,
                  external_wall_s=end-t,external_gnu_time=gt,peak_sampled_tree_including_monitor_kib=tp,stop=stop,
                  log_sha256=H(p/(tag+".log")))
 return proc.returncode==0 and not stop
module="scripts.build_world_refinement_plc";arg=([ "--engineering" ] if mode=="engineering" else [])
ok=run("source",[module,"source",str(p/"source")]+arg)
if ok:
 anchor=H(p/"source"/"source.json")
 for arm in ("coarse","fine"):
  run(arm,[module,"mesh",str(p/"source"),str(p/arm),"--arm",arm,"--source-sha256",anchor])
 run("audit",["scripts.check_world_refined_plc",str(p)]+arg)
else:
 for tag in ("coarse","fine","audit"):stages[tag]={"status":"not_attempted","reason":"incomplete PLC source or budget stop"}
v=dict(schema="wf3b6b.isolated-outer.v1",mode=mode,manifest_sha256=h,cpus=len(aff),math_threads=1,gpu=False,
       stages=stages,wall_s=time.monotonic()-start,sampled_tree_peak_including_monitor_kib=peak,
       max_observed_artifact_bytes=max(disk,files()),stop=stop,max_per_arm_tets=150000,complete_report=(p/"report.json").is_file(),
       caps={"wall_s":wall_cap,"rss_kib":rss_cap,"disk_bytes":file_cap},all_formal_decisions_nonadaptive=True)
put("monitor.json",v)
print("isolated stages",mode,{k:x['status'] for k,x in stages.items()},flush=True)
PY
outer_rc=$?
set -e
post=$(manifest); post_h=$(printf '%s\n' "$post"|sha256sum|cut -d' ' -f1)
"$py" -B - "$out" "$h" "$post_h" "$outer_rc" <<'PY'
from pathlib import Path
import hashlib,json,sys
p=Path(sys.argv[1]);pre,post,rc=sys.argv[2:]
def H(f):return hashlib.sha256(f.read_bytes()).hexdigest()
mf=p/"monitor.json";report=p/"report.json";t=p/"outer.time"
g=t.read_text().splitlines()[-1].split() if t.is_file() and t.stat().st_size else []
m=json.loads(mf.read_bytes()) if mf.is_file() else {}
if m.get("manifest_sha256",pre)!=pre:raise SystemExit("unpaired research monitor")
sr=json.loads(report.read_bytes()) if report.is_file() else {}
raw=sum(x.stat().st_size for x in p.rglob("*") if x.is_file() and not x.is_symlink())
cost=dict(schema="wf3b6b.cost.v1",source_before_sha256=pre,source_after_sha256=post,source_unchanged=pre==post,
          actual_steps=m.get("stages"),monitor_sha256=H(mf) if mf.is_file() else None,raw_outer_time_sha256=H(t) if t.is_file() else None,
          monitor_exit_code=int(rc),gnu_total_wall_s=float(g[0]) if len(g)==3 else None,
          gnu_total_peak_rss_kib=int(g[1]) if len(g)==3 else None,tree_peak_sampled_kib=m.get('sampled_tree_peak_including_monitor_kib'),
          stop=m.get("stop"),cpus=m.get("cpus"),math_threads=m.get("math_threads"),cuda_used=False,
          artifacts_before_this_receipt_bytes=raw,report_sha256=H(report) if report.is_file() else None,
          scientific_outcome=sr.get("outcome","not_verified"),workstation="not attempted by registration")
cost["all_cost_and_integrity_caps_met"]=bool(pre==post and rc=="0" and m and m["stop"] is None and len(g)==3 and
 float(g[0])<=1800 and int(g[1])<=2*1024**2 and m["sampled_tree_peak_including_monitor_kib"]<=2*1024**2 and
 raw+16384<=512*1024**2)
with (p/"metrics.json").open("x") as f:print(json.dumps(cost,allow_nan=False,sort_keys=True,separators=(",",":")),file=f)
print("geometry:",cost["scientific_outcome"],"integrity/cost:",cost["all_cost_and_integrity_caps_met"],"folder:",p)
if not cost["all_cost_and_integrity_caps_met"] or not report.is_file():raise SystemExit(2)
PY
