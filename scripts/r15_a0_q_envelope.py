#!/usr/bin/env python3
"""Serial local Q envelope: only the fixed A0 Q selfcheck and immutable read-only score."""
import argparse
import hashlib
import json
import os
import re
import resource
import signal
import subprocess
import sys
import time
from pathlib import Path

LIMITS={"wall_s":600,"rss_bytes":1073741824,"new_bytes":67108864,"cpu":2}
def sha(p):
    h=hashlib.sha256()
    with p.open("rb") as fd:
        for b in iter(lambda:fd.read(131072),b""):
            h.update(b)
    return h.hexdigest()
def writex(p,x):
    with p.open("x",encoding="utf-8") as f:json.dump(x,f,sort_keys=True,allow_nan=False,separators=(",",":"));f.write("\n")
def size(p):
    records=[x.stat() for x in p.rglob("*") if x.is_file() and not x.is_symlink()]
    return sum(s.st_size for s in records),sum(s.st_blocks*512 for s in records)
def procinfo(pid):
    try:
        st=Path("/proc",str(pid),"status").read_text()
        rss=int(next(s.split()[1] for s in st.splitlines() if s.startswith("VmRSS:")))*1024
    except (OSError,StopIteration):rss=0
    try:children=[int(v) for v in Path("/proc",str(pid),"task",str(pid),"children").read_text().split()]
    except OSError:children=[]
    return rss,children
def tree(pid):
    seen=set(); todo=[pid];res=0
    while todo:
        p=todo.pop()
        if p in seen:continue
        seen.add(p);r,x=procinfo(p);res+=r;todo.extend(x)
    return len(seen),res
def child_limits():
    # Oracle has exactly one Python process; no native or model process is ever run.
    resource.setrlimit(resource.RLIMIT_AS,(768<<20,768<<20))
    resource.setrlimit(resource.RLIMIT_FSIZE,(64<<20,64<<20))
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
def main():
    a=argparse.ArgumentParser(description=__doc__)
    for k in ("cases","ledger","actual","out"):a.add_argument("--"+k,type=Path,required=True)
    a.add_argument("--actual-files-sha256",required=True);a.add_argument("--lease-id",required=True)
    z=a.parse_args();root=z.out
    if not re.fullmatch("[a-zA-Z][a-zA-Z0-9_-]{0,79}",z.lease_id) or not re.fullmatch("[0-9a-f]{64}",z.actual_files_sha256):
        raise ValueError("lease_or_pin")
    if root.exists() or root.is_symlink() or z.actual.resolve() in [root.resolve(),*root.resolve().parents]:raise ValueError("not_fresh_isolated_output")
    affinity=sorted(os.sched_getaffinity(0))
    if not (1<=len(affinity)<=2):raise ValueError("invoke_under_taskset_at_most_two_CPUs")
    root.mkdir(parents=False,mode=0o700); t0=time.monotonic(); rows=[]; peakRSS=peakB=peakAllocated=peakTree=0; rc=0;halt=None
    tool=Path(__file__).resolve().with_name("r15_a0_oracle.py")
    env={"PATH":"/usr/bin:/bin","LC_ALL":"C","TZ":"UTC","PYTHONDONTWRITEBYTECODE":"1","PYTHONNOUSERSITE":"1",
         "CUDA_VISIBLE_DEVICES":"","OPENBLAS_NUM_THREADS":"1","OMP_NUM_THREADS":"1","MKL_NUM_THREADS":"1"}
    for mode in ("selfcheck","score"):
        if rc:break
        cmd=[sys.executable,"-I","-S","-B",str(tool),mode,"--cases",str(z.cases.resolve()),"--ledger",str(z.ledger.resolve()),
            "--out",str((root/mode).resolve()),"--lease-id",z.lease_id]
        if mode=="score":cmd+=["--actual",str(z.actual.resolve()),"--actual-files-sha256",z.actual_files_sha256]
        start=time.monotonic();frames=0
        with (root/(mode+".stdout")).open("xb") as out,(root/(mode+".stderr")).open("xb") as err:
            p=subprocess.Popen(cmd,stdin=subprocess.DEVNULL,stdout=out,stderr=err,env=env,start_new_session=True,preexec_fn=child_limits)
            while True:
                n,r=tree(os.getpid());b,alloc=size(root);frames+=1
                peakRSS=max(peakRSS,r);peakB=max(peakB,b);peakAllocated=max(peakAllocated,alloc);peakTree=max(peakTree,n)
                elapsed=time.monotonic()-t0
                if n>2 or r>LIMITS["rss_bytes"] or max(b,alloc)>LIMITS["new_bytes"] or elapsed>LIMITS["wall_s"]:
                    halt="tree_or_budget";rc=2
                    try:os.killpg(p.pid,signal.SIGKILL)
                    except ProcessLookupError:pass
                x=p.poll()
                if x is not None:break
                time.sleep(.015)
            code=p.wait();rc=2 if rc or code else 0
        report=root/mode/"evidence.json"
        try:
            obs=json.loads(report.read_text())
            if obs["exit"]!=code or obs["mode"]!=mode or obs["solver_calls"]!=0 or obs["native_actor_calls_by_Q"]!=0 or obs["lease_id"]!=z.lease_id:
                rc=2;halt="child_receipt"
        except (ValueError,KeyError,OSError,TypeError):rc=2;halt="missing_child_receipt"
        rows.append({"mode":mode,"returncode":code,"wall_s":time.monotonic()-start,"sample_count":frames,
          "stdout_sha256":sha(root/(mode+".stdout")),"stderr_sha256":sha(root/(mode+".stderr")),
          "evidence_sha256":sha(report) if report.is_file() else None})
    own=resource.getrusage(resource.RUSAGE_SELF);child=resource.getrusage(resource.RUSAGE_CHILDREN)
    upper=(own.ru_maxrss+child.ru_maxrss)*1024
    # Per-process HWM upper bounds the sum; processes were serialized; also record actual sampled tree.
    elapsed=time.monotonic()-t0; finalB,finalA=size(root)
    if upper>LIMITS["rss_bytes"] or max(finalB,finalA)+16384>LIMITS["new_bytes"] or elapsed>LIMITS["wall_s"]:rc=2;halt="resource"
    evidence={"schema":"R15_A0_Q_OUTER_V1","scope":"public-A0-only","lease_id":z.lease_id,"exit":rc,"reason":halt,
      "limits":LIMITS,"affinity":affinity,"wall_s_before_final_receipt":elapsed,"child_cpu_s":child.ru_utime+child.ru_stime,
      "outer_cpu_s":own.ru_utime+own.ru_stime,"peak_tree_rss_sampled_bytes":peakRSS,"whole_tree_rss_upper_bound_bytes":upper,
      "peak_tree_count_including_monitor":peakTree,"peak_new_logical_sampled_bytes":max(peakB,finalB),
      "peak_new_allocated_sampled_bytes":max(peakAllocated,finalA),"terminal_new_bytes_before_final_receipt":finalB,
      "reserve_for_final_receipt_bytes":16384,"ran_stages":rows,"source_sha256":sha(tool),"monitor_sha256":sha(Path(__file__)),
      "original_authority_sha256":z.actual_files_sha256,"formal_calls":0,"A1":"NOT_RUN"}
    writex(root/"outer.json",evidence)
    print(json.dumps({"exit":rc,"stages":len(rows),"wall_s":elapsed,"final_logical_and_allocated_bytes":size(root)}))
    return rc
if __name__=="__main__":
    try:sys.exit(main())
    except (OSError,ValueError) as exc:print(str(exc),file=sys.stderr);sys.exit(2)
