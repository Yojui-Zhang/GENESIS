"""B41a only: build two matched checkers privately; no asset input or production writes.

Usage from the checkout: python -B -m scripts.build_b41_interval_axes NEWDIR
old-check and axes-check take the original genesis-check CLI. For the candidate set
GENESIS_B41_AXIS_TRACE to a fresh absolute file in a private directory.
"""
from __future__ import annotations
import argparse
import difflib
import hashlib
import json
import os
import platform
import resource
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
N=ROOT/"native/runtime"
PROTO=ROOT/"docs/G2_B41A_PROTOCOL.md"
PINNED={PROTO:"cbe839cadc9f511ba5b82f508ec54c41a0d28c60dba7687b9cc804c6d0dcaf78",
        N/"sheet_contact.cpp":"5a07f3525ea9dc84df8f18846bcdf361044132d5dc386767ace39d74dba76569",
        N/"contact_tree.hpp":"9d362f76c851f8ed7792bd593ad59e04566aa123a4be0d4833f3887c01892e5e"}
POLICY=N/"sheet_interval_axes.hpp"
ORIGINAL="                   separated(x0,y0,x1,y1,normal(y),gap+tolerance))return false;\n"
HOOK="                if(::b41a::extra(a,b,i,j,pair,t,half,unit,gap,tolerance,x,y,x0,y0,x1,y1))return false;\n"
FLAGS=["-std=c++17","-O2","-fno-fast-math","-ffp-contract=off","-frounding-math","-Wall","-Wextra"]
def require(v,why):
    if not v:raise ValueError(why)
def digest(p):
    with Path(p).open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def encode(obj):return (json.dumps(obj,sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False)+"\n").encode()
def new(p,data):
    with Path(p).open("xb") as f:f.write(data)
def overlay(src):
    require(src.count(ORIGINAL)==1,"expected exactly one pre-registered insertion point")
    patched=src.replace(ORIGINAL,ORIGINAL+HOOK,1)
    require(patched.count(HOOK)==1 and patched.replace(HOOK,"",1)==src,"overlay is not one reversible insertion")
    return patched
def build(output):
    start=time.monotonic()
    for p,h in PINNED.items():require(not p.is_symlink() and p.is_file() and digest(p)==h,"preregistered source mismatch: "+p.name)
    require(POLICY.is_file() and not POLICY.is_symlink(),"missing research header")
    argv=["g++","pkg-config"];cmds={n:shutil.which(n) for n in argv}
    require(all(cmds.values()),"requires existing g++ and pkg-config")
    out=Path(output).absolute()
    require(out.parent.is_dir(),"parent of new build directory must exist")
    out.mkdir(mode=0o700)
    (out/"compiler-tmp").mkdir(mode=0o700)
    env={k:v for k,v in os.environ.items() if k in ("PATH","LANG","LC_CTYPE","TZ")}
    env.update(TMPDIR=str(out/"compiler-tmp"),LC_ALL="C",OMP_NUM_THREADS="1")
    def query(args):return subprocess.check_output(args,cwd=ROOT,env=env,text=True,timeout=15).strip()
    compiler=cmds["g++"];pkg=cmds["pkg-config"]
    cflags=shlex.split(query([pkg,"--cflags","jsoncpp"]));libs=shlex.split(query([pkg,"--libs","jsoncpp"]))
    base=N/"sheet_contact.cpp";raw=base.read_text();changes=overlay(raw)
    copy=out/"sheet_contact.b41a.cpp";new(copy,changes.encode())
    diff="".join(difflib.unified_diff(raw.splitlines(keepends=True),changes.splitlines(keepends=True),
                                      fromfile="original/sheet_contact.cpp",tofile="opt-in/sheet_contact.cpp",n=3))
    new(out/"overlay.diff",diff.encode())
    locals_={};system={};commands=[]
    def portable(v):return str(v).replace(str(out),"$OUT").replace(str(ROOT),"$ROOT")
    def call(args,tag):
        commands.append({"stage":tag,"argv":[portable(a) for a in args]})
        with (out/(tag+".log")).open("xb") as log:
            subprocess.run(list(map(str,args)),cwd=ROOT,env=env,timeout=150,stdout=log,stderr=subprocess.STDOUT,check=True)
    def touch_source(target):
        p=Path(target);p=p if p.is_absolute() else ROOT/p;p=p.resolve()
        if p.is_relative_to(out): locals_["$OUT/"+str(p.relative_to(out))]=digest(p)
        elif p.is_relative_to(ROOT):locals_[str(p.relative_to(ROOT))]=digest(p)
        else:system[str(p)]=digest(p)
    def cc(src,tag,candidate=False):
        o=out/(tag+".o");dep=out/(tag+".d")
        args=[compiler,*FLAGS,"-I",str(N),*cflags,"-MD","-MF",str(dep)]
        if candidate:args+=["-include",str(POLICY)]
        call([*args,"-c",str(src),"-o",str(o)],tag)
        names=shlex.split(dep.read_text().replace("\\\n"," ").partition(":")[2]);require(bool(names),"empty compiler dependency closure")
        for p in names:touch_source(p)
        return o
    common=[cc(N/"check.cpp","check"),cc(N/"contact.cpp","contact")]
    bas=cc(base,"old-sheet");cand=cc(copy,"axes-sheet",True)
    for tag,obj in (("old-check",bas),("axes-check",cand)):
        call([compiler,*FLAGS,*common,obj,*libs,"-o",out/tag],"link-"+tag)
    for p,h in PINNED.items():require(digest(p)==h,"source changed during build")
    for p in (PROTO,Path(__file__),POLICY):touch_source(p)
    # Include the actual compiler and stdlib dependency closure without distributing any of them.
    for tool in (compiler,pkg):touch_source(tool)
    cc1=query([compiler,"-print-prog-name=cc1plus"])
    if Path(cc1).is_file():touch_source(cc1)
    out_data={"schema":"b41a.private-matched-build.v1","protocol_sha256":PINNED[PROTO],
              "stable_cli":"ASSET_DIR --sheet-from START.obj --sheet-self --clearance 1e-5 --max-tests 5000000",
              "candidate_trace_env":"GENESIS_B41_AXIS_TRACE","project_sources":locals_,
              "system_dependencies":system,"system_closure_sha256":hashlib.sha256(encode(system)).hexdigest(),
              "sources_sha256":hashlib.sha256(encode(locals_)).hexdigest(),"commands":commands,"common_compile_flags":FLAGS,
              "compiler":query([compiler,"--version"]).splitlines()[0],"target":query([compiler,"-dumpmachine"]),
              "jsoncpp_version":query([pkg,"--modversion","jsoncpp"]),"kernel":platform.release(),"machine":platform.machine(),
              "original_source_sha256":digest(base),"overlay_source_sha256":digest(copy),"overlay_diff_sha256":digest(out/"overlay.diff"),
              "one_insertion":True,"binaries":{name:digest(out/name) for name in ("old-check","axes-check")},
              "wall_s":time.monotonic()-start,"max_single_child_rss_kib":resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
              "python":sys.version.split()[0]}
    new(out/"build.json",encode(out_data));return out_data
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("newdir",type=Path)
    arg=p.parse_args();os.umask(0o077);d=build(arg.newdir)
    print(json.dumps({"schema":d["schema"],"binaries":d["binaries"],"build_sha256":digest(arg.newdir/"build.json")},sort_keys=True))
if __name__=="__main__":main()
