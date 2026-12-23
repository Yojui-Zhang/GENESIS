#!/usr/bin/env python3
"""Serial, no-child subprocess proof and replay for R16 native public controls."""
import errno
import json
import os
from pathlib import Path
import resource
import shlex
import subprocess
import sys
import tempfile
import time

DOC = Path(__file__).resolve().parent
ROOT = DOC.parents[2]
M = 1024 * 1024
START = time.monotonic()
MAXDISK = 0

def limits():
    if os.getuid() == 0 or os.geteuid() == 0:
        raise RuntimeError("unprivileged uid required for NPROC")
    state = Path("/proc/self/status").read_text().splitlines()
    if int(next(x.split()[1] for x in state if x.startswith("CapEff:")), 16):
        raise RuntimeError("unprivileged capabilities required")
    cpu = min(os.sched_getaffinity(0))
    os.sched_setaffinity(0, {cpu})
    # Each of the at-most-two processes has an independently hard 448 MiB ceiling.
    resource.setrlimit(resource.RLIMIT_AS, (448*M, 448*M))
    resource.setrlimit(resource.RLIMIT_FSIZE, (4*M, 4*M))
    return cpu

def child_limits():
    resource.setrlimit(resource.RLIMIT_NPROC, (0, 0))
    resource.setrlimit(resource.RLIMIT_CPU, (25, 25))

def direct(argv, tmp, data=b"", wanted=0):
    left = 45.0-(time.monotonic()-START)
    if left <= 0:
        raise TimeoutError("stage wall budget")
    p = subprocess.run([str(x) for x in argv], input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       cwd=str(ROOT), env={"TMPDIR": str(tmp), "PATH": "/usr/bin:/bin", "LC_ALL": "C"},
                       timeout=min(left, 27), preexec_fn=child_limits, check=False)
    if p.returncode != wanted:
        raise RuntimeError("{} exit {} expected {}: {}".format(Path(argv[0]).name, p.returncode,
                           wanted, p.stderr[:1500].decode("ascii","replace")))
    if max(len(p.stdout),len(p.stderr)) > 64*1024:
        raise RuntimeError("output cap")
    return p.stdout, p.stderr

def build(tmp, src):
    global MAXDISK
    # Even a compiler which silently forks invalidates the envelope; preflight a real fork denial.
    probe = """import errno,os,resource,sys
assert len(os.sched_getaffinity(0))==1 and resource.getrlimit(resource.RLIMIT_NPROC)==(0,0)
assert resource.getrlimit(resource.RLIMIT_AS)==(448*1024**2,)*2
try: pid=os.fork()
except OSError as e: sys.exit(0 if e.errno==errno.EAGAIN else 1)
if pid==0: os._exit(1)
os.waitpid(pid,0);sys.exit(1)
"""
    direct(["/usr/bin/python3","-I","-S","-c",probe],tmp)
    binary = tmp/"r16_test"
    _, plan = direct(["/usr/bin/clang++","-###","-std=c++17","-O1","-Wall","-Wextra","-Werror",
                      "-fno-lto",src,"-o",binary],tmp)
    cmds = [shlex.split(ln) for ln in plan.decode().splitlines() if ln.startswith(' "')]
    if (len(cmds)!=2 or cmds[0][1]!="-cc1" or
        Path(cmds[0][0]).resolve()!=Path("/usr/bin/clang").resolve() or
        Path(cmds[1][0]).resolve()!=Path("/usr/bin/ld").resolve()):
        raise RuntimeError("unexpected compiler stages; do not execute")
    for cmd in cmds:
        target = Path(cmd[cmd.index("-o")+1])
        if target.parent.resolve()!=tmp.resolve():
            raise RuntimeError("unexpected compiler output path")
        direct(cmd,tmp)
        MAXDISK=max(MAXDISK,sum(p.stat().st_blocks*512 for p in tmp.iterdir()))
    return binary

def anchors(binary,tmp,phase):
    data = (DOC/(phase+".txt")).read_bytes()
    expected = (DOC/(phase+".expected")).read_bytes()
    out,_=direct([binary],tmp,data)
    if out!=expected:
        raise AssertionError("record mismatch: actual "+repr(out))
    return out

def main():
    if sys.argv[1:] not in (["s0"],["s1"],["s1","--save-actual"]):
        raise SystemExit("usage: run_native.py s0|s1 [--save-actual]")
    phase=sys.argv[1]
    cpu=limits()
    with tempfile.TemporaryDirectory(prefix="genesis_r16n_") as tmpstr:
        tmp=Path(tmpstr)
        binary=build(tmp,ROOT/"tests"/"r16_native.cpp")
        out=anchors(binary,tmp,phase)
        other={}
        if phase=="s1":
            import s1_checks
            other=s1_checks.exercise(binary,tmp,direct)
            if "--save-actual" in sys.argv:
                with (DOC/"s1.actual").open("xb") as dest:
                    dest.write(out)
    print(json.dumps({"phase":phase,"rows":len(out.splitlines()),"actual":out.decode().splitlines(),
                     "checks":other,"cpu":cpu,"tree_as_hard_mib":896,"fork_probe":"EAGAIN",
                     "tree_peak_rss_upper_kib":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss+
                        resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
                     "max_build_allocated_bytes":MAXDISK,"wall_seconds":round(time.monotonic()-START,4)},
                     sort_keys=True,indent=2))
if __name__=="__main__":
    main()
