#!/usr/bin/env python3
"""Offline S2 receipt and cross-program replay. Fixed inputs; no peer receipt commands run."""
import hashlib, importlib.util, json, os, re, resource, shlex, subprocess, sys, tempfile, time
from pathlib import Path
START=time.monotonic()
ROOT=Path(__file__).resolve().parents[3]
VER=ROOT/"scripts/r16_review.py"
BASE="d6e7b59e67e9f8a1984792f391bbfd8f99fddef1"
N="fdcbf125eed12a11029c0cd9a1e5fec2096114f7"; NS="cace864b93fdb7b8dbd7a118e87fe79b7be972c9"
Q="2d16a8a76cfa3a2ac51c000e78f933ecd22cdb37"; QS="2f851c82885a8dc897cc17abe9b2a0fbbfd9604e"
I="74cb6f86c4a442bd28a2f61d3d34ddf7077db08f"
NF=("native/runtime/r16_clearance.hpp","tests/r16_native.cpp","docs/R16/N/run_native.py","docs/R16/N/s1_checks.py","docs/R16/N/s1.txt","docs/R16/N/s1.expected","docs/R16/N/s1.actual","docs/R16/N/s1.receipt.json")
QF=("docs/results_reuse/r6_live.json","scripts/r16_oracle.py","tests/test_r16_oracle.py","docs/R16/Q/PLAN.md","docs/R16/Q/r6.tsv","docs/R16/Q/cases.txt","docs/R16/Q/expected.txt","docs/R16/Q/oracle.tsv","docs/R16/Q/PROOF.md")
DIG=re.compile(r"^([a-f0-9]{64})  ([a-zA-Z0-9_./-]+)$",re.M)
M=2**20
def ck(ok,msg):
    if not ok: raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def prepare():
    ck(os.geteuid()!=0 and int(next(x.split()[1] for x in Path("/proc/self/status").read_text().splitlines() if x.startswith("CapEff:")),16)==0,"unprivileged only")
    os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
    resource.setrlimit(resource.RLIMIT_AS,(448*M,448*M))
    resource.setrlimit(resource.RLIMIT_FSIZE,(4*M,4*M))
def child():
    resource.setrlimit(resource.RLIMIT_NPROC,(0,0));resource.setrlimit(resource.RLIMIT_CPU,(20,20))
def call(argv,cwd,tmp,data=b"",wanted=0):
    left=60-(time.monotonic()-START);ck(left>0,"SHARED_WALL_LIMIT")
    z=subprocess.run([str(a) for a in argv],input=data,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=min(left,22),
        cwd=cwd,env={"TMPDIR":str(tmp),"PATH":"/usr/bin:/bin","LANG":"C","LC_ALL":"C","GIT_OPTIONAL_LOCKS":"0","GIT_TERMINAL_PROMPT":"0"},preexec_fn=child)
    ck(z.returncode==wanted,f"exit {argv[0]}: {z.returncode} vs {wanted}: {z.stderr[:160]!r}")
    ck(max(len(z.stderr),len(z.stdout))<=128*1024,"oversize_output")
    return z.stdout,z.stderr
def git(args,tmp):return call(["/usr/bin/git","--no-pager",*args],ROOT,tmp)[0]
def blob(ref,path,tmp):return git(["cat-file","blob",ref+":"+path],tmp)
def ancestors(earlier,later,tmp): git(["merge-base","--is-ancestor",earlier,later],tmp)
def checked(ref,seal,role,refname,allow,tmp):
    ancestors(BASE,ref,tmp);ancestors(ref,seal,tmp);ancestors(seal,refname,tmp)
    p="docs/R16/"+role+"/SEAL.md"
    first=git(["log","--diff-filter=A","--format=%H",refname,"--",p],tmp).decode().split()
    ck(first==[seal],role+"_not_first_unique_seal")
    s=blob(seal,p,tmp).decode();ck(ref in s,role+"_seal_missing_ref")
    entries=DIG.findall(s);ck(len(entries)==len(allow) and {k for d,k in entries}==set(allow),role+"_manifest")
    contents={}
    for d,k in entries:
        b=blob(ref,k,tmp);ck(sha(b)==d,role+":sha:"+k)
        # A SEAL commit may add the receipt, not silently replace any sealed artifact.
        ck(blob(seal,k,tmp)==b,role+":changed_at_seal:"+k)
        contents[k]=b
    return contents,{k:sha(b) for k,b in contents.items()}
def persist(files,root):
    for p,b in files.items():
        target=root/p;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(b)
def compile_direct(nroot,tmp):
    dest=tmp/"r16_native"; src=nroot/"tests/r16_native.cpp"
    _,cmds=call(["/usr/bin/clang++","-###","-std=c++17","-O1","-Wall","-Wextra","-Werror","-fno-lto",src,"-o",dest],nroot,tmp)
    ops=[shlex.split(s) for s in cmds.decode().splitlines() if s.startswith(' "')]
    ck(len(ops)==2 and ops[0][1]=="-cc1" and Path(ops[0][0]).resolve()==Path("/usr/bin/clang").resolve() and Path(ops[1][0]).resolve()==Path("/usr/bin/ld").resolve(),"compiler_stages")
    for op in ops:
        target=Path(op[op.index("-o")+1]);ck(target.parent.resolve()==tmp.resolve(),"output_outside_disposable")
        call(op,nroot,tmp)
    return dest
def alloc(p):
    return sum(v.lstat().st_blocks*512 for v in (p,*p.rglob("*")) if not v.is_symlink())
def run():
    prepare()
    ck(sha(VER.read_bytes())=="6527cb9c43674f73327163b6d820cb068f9a235ca0faced38d57cdcc698db6fe","I_changed")
    spec=importlib.util.spec_from_file_location("i_frozen_review",VER);v=importlib.util.module_from_spec(spec);spec.loader.exec_module(v)
    with tempfile.TemporaryDirectory(prefix="r16_i_cross_") as t:
        tmp=Path(t);nroot=tmp/"n";qroot=tmp/"q"; build=tmp/"build";build.mkdir()
        probe="import os,errno,resource; assert len(os.sched_getaffinity(0))==1 and resource.getrlimit(resource.RLIMIT_NPROC)==(0,0); exec(\"try:\\n os.fork()\\nexcept OSError as e:\\n assert e.errno==errno.EAGAIN\\nelse:\\n raise RuntimeError('unexpected fork')\")"
        call([sys.executable,"-I","-B","-S","-c",probe],tmp,build)
        nn,nh=checked(N,NS,"N","refs/remotes/origin/r16/native",NF,build)
        qq,qh=checked(Q,QS,"Q","refs/remotes/origin/r16/oracle",QF,build)
        # Native temp does not include Q answers, judges, bindings, R6 mesh or case filenames.
        persist({p:nn[p] for p in NF[:2]},nroot)
        persist(qq,qroot)
        c=qq["docs/R16/Q/cases.txt"];v.cases(c)
        exe=compile_direct(nroot,build)
        bout,_=call([exe],nroot,build,nn["docs/R16/N/s1.txt"])
        ck(bout==nn["docs/R16/N/s1.actual"]==nn["docs/R16/N/s1.expected"],"native_own_replay")
        native,_=call([exe],nroot,build,c)
        qp=qroot/"scripts/r16_oracle.py"
        py=[sys.executable,"-I","-S","-B"]
        expected,_=call([*py,qp,"expected"],qroot,build,c)
        exact,_=call([*py,qp,"oracle"],qroot,build,c)
        r6,_=call([*py,qp,"r6"],qroot,build)
        ck(expected==qq["docs/R16/Q/expected.txt"] and exact==qq["docs/R16/Q/oracle.tsv"] and r6==qq["docs/R16/Q/r6.tsv"],"Q_frozen_replay_mismatch")
        ck(native==expected,"cross_program_frozen_byte_mismatch")
        cost={"wall_s":160+time.monotonic()-START,"new_bytes":alloc(ROOT)+alloc(tmp)+4*M,"cpu":1,
              "tree_rss_bytes":(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss+resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss)*1024}
        m={"version":"R16","unit":"nm","case_sha256":sha(c),"n_sha256":sha(native),"q_sha256":sha(expected),"n_ref":N,"q_ref":Q,"cost":cost}
        result=v.review(m,(c,native,expected));ck(result["gate"]=="CONDITIONAL_ROW_MATCH","I_independent_disagrees")
        poss={}
        for row in exact.decode("ascii").splitlines()[1:]:
            key,low,high,status,basis=row.split("\t");ck(key not in poss,"oracle duplicate")
            poss[key]={status} if status in ("PASS","FAIL") else {"PASS","FAIL"} if status=="UNKNOWN" and basis=="both_extremal_profiles_feasible" else None
        stats=v.baselines(c,native,expected,poss,{}) # no per-case touch witness for Q's synthetic observations
        return {"base":BASE,"s1":{"N":N,"N_receipt":NS,"Q":Q,"Q_receipt":QS,"I":I},"hashed":{"N":nh,"Q":qh},
           "q_r6_fixed_rows_separate":len(r6.splitlines())-1,"n_own_rows":len(bout.splitlines()),"frozen_outputs_equal":True,
           "readback":result,"cases_cross":native.decode("ascii").splitlines(),"baselines":stats,"envelope":m,"elapsed_s":time.monotonic()-START,
           "max_disposable_allocated_bytes_upper":alloc(tmp),"resource_bound":"inspected serial supervisor + one no-fork child <= 896 MiB total hard AS, fixed single CPU"}
if __name__=="__main__":
    print(json.dumps(run(),sort_keys=True,indent=2))
